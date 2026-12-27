import argparse
import asyncio
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from factory.config.settings import Settings
from factory.database import engine_for
from factory.llm.client import OllamaClient
from factory.patching.synthetic import fixture
from factory.workflows.checkpoint import Saver, pool
from factory.workflows.graph import Registry
from factory.workflows.nodes import Factory
from factory.workflows.operator import CommandRecord, authenticate
from factory.workflows.read import detail, listing
from factory.workflows.recovery import Durable
from factory.workflows.runner import run as advance
from factory.workflows.state import Decision, Input, Ref, Result, Stage, State
from factory.workflows.store import owned


def pricing() -> Input:
    return Input(
        workflow_id=uuid4(),
        job_id=UUID("5f1cafd6-99c3-4f59-8a72-094d0cd6bb4b"),
        revision=Ref(
            id=UUID("7290aef7-c357-4419-aea3-360f244c707c"),
            digest="869bd29e405779e329af7446d392626352aee3aabdbc6518226beb5e75b97f1d",
        ),
        number=1,
        repository="example/pricing",
        base_sha="c8632403bf6a1f9fd0d5f466a601f356b3f6c2a9",
        mode="reuse",
        selected_patch=Ref(
            id=UUID("85d666e3-a782-472d-abda-01ce01331830"),
            digest="5fbfeaf4277c144a9c158ee0fae4b194d0ea3c44a0559d7cf54f0858f2654f70",
        ),
    )


class Demo:
    """Synthetic stage responses only. No clients, database, grants or dispatch."""

    async def check(self, s: State) -> None:
        pass

    async def perform(self, s: State, name: Stage) -> tuple[State, Result]:
        ref = Ref(id=s.operation(name), digest="d" * 64)
        if name == "resolve_plan":
            return s.change(plan=ref), "generated"
        if name == "resolve_patch":
            return s.change(patch=ref, snapshot=s.operation(name)), "generated"
        if name == "resolve_review":
            return s.change(review=ref, assessment="insufficient_evidence"), "generated"
        return s, "verified"

    async def evidence(self, s: State, decision: Decision) -> State | None:
        if not decision.original or not decision.patched:
            return None
        return s.change(
            original=Ref(id=decision.original, digest="1" * 64),
            patched=Ref(id=decision.patched, digest="2" * 64),
            evidence_digest="3" * 64,
        )


async def interactive(reg: Registry, t: Input) -> State:
    key = str(t.workflow_id)
    s = await reg.start(t)
    while True:
        print(s.model_dump_json(), flush=True)
        _, g, iid = reg.entries[key]
        if not g or not iid:
            return s
        print("Interrupt", iid, g.stage, "execution denied", flush=True)
        try:
            prompt = (
                "supply ORIGINAL_UUID PATCHED_UUID"
                if g.stage == "await_test_evidence"
                else "continue"
            )
            args = input(f"Enter {prompt} or stop: ").split()
        except EOFError:
            return s
        if args == ["stop"]:
            d = Decision(gate=g, interrupt_id=iid, action="stop")
        elif args == ["continue"] and g.stage != "await_test_evidence":
            d = Decision(gate=g, interrupt_id=iid, action="continue")
        elif len(args) == 3 and args[0] == "supply" and g.stage == "await_test_evidence":
            try:
                d = Decision(
                    gate=g,
                    interrupt_id=iid,
                    action="supply",
                    original=UUID(args[1]),
                    patched=UUID(args[2]),
                )
            except ValueError:
                continue
        else:
            continue
        s = await reg.resume(d)


async def run(args: argparse.Namespace) -> None:
    t = pricing()
    if args.mode == "demo":
        print("SIMULATION ONLY. EOF ends this process and discards paused state.")
        t = Input.model_validate({**t.model_dump(), "mode": "fresh", "selected_patch": None})
        await interactive(Registry(Demo()), t)
        return
    if args.mode == "init":
        authenticate(True)
        return
    cfg = Settings()
    engine = engine_for(cfg)
    sessions = async_sessionmaker(engine)
    try:
        new = args.mode == "start"
        cmd = None
        if not new:
            async with sessions.begin() as db:
                if args.mode == "list":
                    print(json.dumps([str(x) for x in await listing(db)]))
                    return
                item = await detail(db, UUID(args.workflow))
            t = item.task
            if args.mode in ("inspect", "ownership"):
                print(item.model_dump_json())
                return
            async with sessions.begin() as db:
                if await db.scalar(
                    text("SELECT 1 FROM workflow_outbox WHERE workflow=:w LIMIT 1"),
                    dict(w=t.workflow_id),
                ):
                    raise SystemExit("Use distributed controls for this workflow")
            if t != pricing().model_copy(update={"workflow_id": t.workflow_id}):
                raise ValueError
            if args.mode in ("resume", "cancel"):
                v = item.summary
                if (
                    not v
                    or not v.gate
                    or not v.interrupt
                    or v.checkpoint != args.checkpoint
                    or v.interrupt != args.interrupt
                    or v.gate.binding != args.digest
                    or args.gate != v.gate.stage
                ):
                    raise ValueError
                evidence = args.supply
                d = Decision(
                    gate=v.gate,
                    interrupt_id=v.interrupt,
                    action="stop"
                    if args.mode == "cancel"
                    else "supply"
                    if evidence
                    else "continue",
                    original=evidence[0] if evidence else None,
                    patched=evidence[1] if evidence else None,
                )
                cmd = CommandRecord(id=args.command, checkpoint=v.checkpoint, decision=d)
        if args.crash_after_review and not (args.mode == "resume" and args.supply):
            raise ValueError
        if str(cfg.ollama_url).rstrip("/") != "http://127.0.0.1:11434":
            raise ValueError
        key = authenticate()
        with TemporaryDirectory() as tmp:
            async with (
                OllamaClient(cfg) as client,
                pool(engine.url) as pg,
                owned(sessions, t, new) as lease,
            ):
                print(
                    json.dumps(dict(pid=os.getpid(), workflow=str(t.workflow_id), epoch=lease.e)),
                    flush=True,
                )
                factory = Factory(
                    sessions, fixture(Path(tmp).resolve()), client, cfg.ollama_max_output_tokens
                )
                a = Durable(
                    factory,
                    lease,
                    generate=bool(cmd and cmd.decision.action == "supply"),
                    crash=args.crash_after_review,
                )
                await advance(a, Saver(pg, lease), t, key, new=new, cmd=cmd)
        async with sessions.begin() as db:
            print((await detail(db, t.workflow_id)).model_dump_json())
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "mode",
        choices=[
            "demo",
            "init",
            "start",
            "list",
            "ownership",
            "inspect",
            "resume",
            "cancel",
            "recover",
        ],
    )
    parser.add_argument("workflow", nargs="?")
    parser.add_argument("--command", type=UUID)
    parser.add_argument("--checkpoint", type=UUID)
    parser.add_argument("--gate")
    parser.add_argument("--digest")
    parser.add_argument("--interrupt")
    parser.add_argument("--supply", type=UUID, nargs=2)
    parser.add_argument("--crash-after-review", action="store_true")
    try:
        asyncio.run(run(parser.parse_args()))
    except Exception:
        raise SystemExit("Workflow unavailable. Inspect before recovery.") from None
