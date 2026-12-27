"""Resume only signed, exact decisions. A checkpoint and an artifact commit separately."""

import hmac
import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from langgraph.types import Command
from langsmith import tracing_context
from sqlalchemy import text

from factory.reviewing.evidence import Integrity
from factory.workflows.checkpoint import Saver, validate, verify
from factory.workflows.graph import channel, compile_graph
from factory.workflows.operator import CommandRecord
from factory.workflows.recovery import Durable
from factory.workflows.state import GATES, STAGES, Gate, Input, State, gate


def snapshot(view: Any, t: Input) -> tuple[State, Gate | None, str | None]:
    s = validate(view.values["payload"])
    if s.task != t or len(view.next) > 1:
        raise Integrity
    if view.next and view.next[0] != STAGES[len(s.history)]:
        raise Integrity
    if view.interrupts:
        (item,) = view.interrupts
        g = Gate.model_validate_json(json.dumps(item.value))
        if view.next != (g.stage,) or g.stage not in GATES or g != gate(s, g.stage):
            raise Integrity
        return s, g, item.id
    return s, None, None


async def run(
    adapter: Durable,
    saver: Saver,
    t: Input,
    key: bytes,
    *,
    new: bool = False,
    cmd: CommandRecord | None = None,
) -> State:
    with tracing_context(enabled=False, parent=False):
        return await drive(adapter, saver, t, key, new, cmd)


async def drive(
    a: Durable, saver: Saver, t: Input, key: bytes, new: bool, cmd: CommandRecord | None
) -> State:
    lease = a.lease
    sessions = a.a.sessions
    graph = compile_graph(a, saver)
    cfg = {"configurable": {"thread_id": str(lease.w)}, "recursion_limit": 16}
    async with sessions.begin() as db:
        await lease.guard(db)
        await verify(db, lease.w)
        raw = await db.scalar(text("SELECT task FROM workflow_instances WHERE id=:w"), lease.params)
        if Input.model_validate_json(raw) != t:
            raise Integrity
        pending = (
            await db.execute(
                text("""SELECT * FROM workflow_commands WHERE workflow=:w
   AND phase IN ('accepted','applying')"""),
                lease.params,
            )
        ).one_or_none()
        if not new:
            await lease.event(db, "recovery")
        if pending:
            prior = CommandRecord.model_validate_json(pending.decision)
            if not hmac.compare_digest(prior.sign(key), pending.signature) or (
                cmd and cmd != prior
            ):
                raise Integrity
            cmd = prior
    view = await graph.aget_state(cfg)
    value: Any = None
    advance = True
    if not view.values:
        if view.config["configurable"].get("checkpoint_id") or cmd:
            raise Integrity
        now = datetime.now(UTC)
        s = State(task=t, created=now, updated=now)
        await a.check(s)
        await a.a.resolve_patch(s)
        value = channel(s)
    else:
        s, g, iid = snapshot(view, t)
        await reconcile_history(a, s, key)
        await a.check(s)
        if not s.patch:
            await a.a.resolve_patch(s)
        if s.review:
            await a.a.resolve_review(s, True)
        cp = UUID(view.config["configurable"]["checkpoint_id"])
        advance = bool(view.next and not g)
        if cmd:
            d = cmd.decision
            already = any(h.interrupt_id == d.interrupt_id for h in s.history)
            if not (already and pending):
                valid = (
                    cmd.checkpoint == cp and d.gate == g and d.interrupt_id == iid and g is not None
                )
                if not pending:
                    async with sessions.begin() as db:
                        await lease.guard(db)
                        accepted = await db.scalar(
                            text("""INSERT INTO workflow_commands
       (id,workflow,checkpoint,decision,signature,phase)
       VALUES (:id,:w,:cp,:decision,:sig,:phase) ON CONFLICT DO NOTHING RETURNING id"""),
                            dict(
                                id=cmd.id,
                                w=lease.w,
                                cp=cmd.checkpoint,
                                decision=cmd.model_dump_json(),
                                sig=cmd.sign(key),
                                phase="accepted" if valid else "rejected",
                            ),
                        )
                        await lease.event(
                            db, "accepted" if accepted and valid else "rejected", cmd.id
                        )
                    if not accepted:
                        raise Integrity
                if not valid:
                    raise Integrity
                async with sessions.begin() as db:
                    await lease.guard(db)
                    if not await db.scalar(
                        text("""UPDATE workflow_commands SET phase='applying'
      WHERE workflow=:w AND id=:id AND phase IN ('accepted','applying') RETURNING id"""),
                        dict(w=lease.w, id=cmd.id),
                    ):
                        raise Integrity
                value = Command(resume={iid: d.model_dump_json()})
                advance = True
    if advance:
        await graph.ainvoke(value, config=cfg, durability="sync")
    view = await graph.aget_state(cfg)
    s, g, iid = snapshot(view, t)
    await reconcile_history(a, s, key)
    cp = UUID(view.config["configurable"]["checkpoint_id"])
    if g:
        s = s.change(stage=g.stage, status=GATES[g.stage])
    elif view.next or s.status == "running":
        raise Integrity
    async with sessions.begin() as db:
        await lease.guard(db)
        await verify(db, lease.w)
        if cmd:
            applied = any(h.interrupt_id == cmd.decision.interrupt_id for h in s.history)
            if not await db.scalar(
                text("""UPDATE workflow_commands SET phase=:phase,
    consumed=clock_timestamp() WHERE id=:id AND workflow=:w AND phase='applying'
    RETURNING id"""),
                dict(id=cmd.id, w=lease.w, phase="applied" if applied else "investigation"),
            ):
                raise Integrity
            await lease.event(db, "applied" if applied else "investigation", cmd.id)
        if await db.scalar(
            text("""UPDATE workflow_operations SET phase='ambiguous',
    failure='uncertain_inference' WHERE workflow=:w AND phase='dispatched' RETURNING id"""),
            lease.params,
        ):
            s = s.change(status="waiting_for_operator_investigation", error="stage_error")
        summary = json.dumps(
            dict(
                state=s.model_dump(mode="json"),
                gate=g.model_dump(mode="json") if g else None,
                interrupt=iid,
                checkpoint=str(cp),
            )
        )
        await db.execute(
            text("""UPDATE workflow_instances SET summary=:summary,status=:status,
    updated=clock_timestamp() WHERE id=:w"""),
            dict(w=lease.w, summary=summary, status=s.status),
        )
        await lease.event(db, "interrupt" if g else s.status, cp)
    return s


async def reconcile_history(a: Durable, s: State, key: bytes) -> None:
    """A resumed checkpoint cannot stand in for a signed decision or a stage receipt."""
    async with a.a.sessions.begin() as db:
        await a.lease.guard(db)
        receipts = (
            await db.execute(
                text("""SELECT id,stage,artifact,checksum,phase,binding
          FROM workflow_operations WHERE workflow=:w"""),
                a.lease.params,
            )
        ).all()
        by_stage = {r.stage: r for r in receipts}
        commands = (
            await db.execute(
                text("""SELECT id,decision,signature,checkpoint
          FROM workflow_commands WHERE workflow=:w AND phase IN ('applying','applied')"""),
                a.lease.params,
            )
        ).all()
        signed = {}
        for row in commands:
            c = CommandRecord.model_validate_json(row.decision)
            d = c.decision
            if (
                c.id != row.id
                or c.checkpoint != row.checkpoint
                or d.gate.workflow != s.task.workflow_id
                or d.gate.revision != s.task.revision
                or not hmac.compare_digest(c.sign(key), row.signature)
            ):
                raise Integrity
            signed[d.interrupt_id] = d
        references = {"resolve_plan": s.plan, "resolve_patch": s.patch, "resolve_review": s.review}
        for step in s.history:
            if step.result == "stopped":
                continue
            if step.stage in GATES:
                answer = signed.get(step.interrupt_id or "")
                if (
                    not answer
                    or answer.gate.stage != step.stage
                    or answer.gate.artifact != gate(s, step.stage).artifact
                ):
                    raise Integrity
                if step.result == "supplied" and (
                    not s.original
                    or not s.patched
                    or (s.original.id, s.patched.id) != (answer.original, answer.patched)
                ):
                    raise Integrity
            if step.stage in references:
                op = by_stage.get(step.stage)
                ref = references[step.stage]
                if (
                    not op
                    or op.id != step.operation
                    or op.phase != "completed"
                    or op.artifact != (ref.id if ref else None)
                    or op.checksum != (ref.digest if ref else op.binding)
                ):
                    raise Integrity
