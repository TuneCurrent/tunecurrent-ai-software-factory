"""Bounded read model shared by CLI and private HTTP routes."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from factory.jobs import MissingRecord
from factory.models.reviews import CodeReview
from factory.patching.models import PatchError
from factory.patching.service import current
from factory.planning.models import Strict
from factory.reviewing.evidence import Integrity, aggregate
from factory.reviewing.service import inspect
from factory.workflows.checkpoint import validate, verify
from factory.workflows.nodes import key
from factory.workflows.state import GATES, Gate, Input, State, Status, gate


class Summary(Strict):
    state: State
    gate: Gate | None
    interrupt: str | None = Field(pattern="^[a-f0-9]{32}$")
    checkpoint: UUID


class Event(Strict):
    kind: str = Field(
        pattern="^(created|expired|transfer|recovery|accepted|applied|rejected|investigation|interrupt|resolve_plan|resolve_patch|resolve_review|reconciled|completed_review_only|cancelled|waiting_for_operator_investigation|failed|stale)$"
    )
    epoch: int
    reference: UUID | None
    created: datetime


class Detail(Strict):
    task: Input
    status: Status
    lease: Literal["active", "expired", "released"]
    epoch: int
    heartbeat: datetime
    expires: datetime
    latest: UUID | None
    previous: UUID | None
    summary: Summary | None
    timeline: tuple[Event, ...]
    operation: UUID | None
    phase: Literal["reserved", "dispatched", "completed", "ambiguous"] | None
    artifact: UUID | None
    recovery_required: bool
    stale: bool
    results: tuple[tuple[str, tuple[int, ...] | None], ...]


async def detail(db: AsyncSession, w: UUID) -> Detail:
    row = (
        await db.execute(
            text("""SELECT task,status,summary,epoch,heartbeat,expires,
 CASE WHEN owner IS NULL THEN 'released' WHEN expires<=clock_timestamp() THEN 'expired'
 ELSE 'active' END lease FROM workflow_instances i JOIN workflow_ownership o
 ON o.workflow=i.id WHERE i.id=:w"""),
            dict(w=w),
        )
    ).one_or_none()
    if not row:
        raise MissingRecord
    await verify(db, w)
    t = Input.model_validate_json(row.task)
    if t.workflow_id != w:
        raise Integrity
    cp = (
        await db.execute(
            text("""SELECT checkpoint_id,parent_checkpoint_id FROM
 factory_graph_v1.checkpoints WHERE thread_id=:k AND checkpoint_ns=''
 ORDER BY checkpoint_id DESC LIMIT 1"""),
            dict(k=str(w)),
        )
    ).first()
    latest = UUID(cp[0]) if cp else None
    summary = Summary.model_validate_json(row.summary) if row.summary else None
    stale = False
    results: tuple[tuple[str, tuple[int, ...] | None], ...] = ()
    if summary:
        s = validate(summary.state.model_dump_json())
        if s.task != t or s.status != row.status:
            raise Integrity
        if summary.gate:
            if not summary.interrupt or not s.history or GATES[s.stage] != s.status:
                raise Integrity
            before = s.change(status="running", stage=s.history[-1].stage)
            if gate(before, s.stage) != summary.gate:
                raise Integrity
        try:
            spec = await current(db, key(s))
            stale = spec.repository != t.repository or spec.base_sha != t.base_sha
        except PatchError:
            stale = True
        if s.patch:
            f, p, status = await aggregate(db, s.patch.id)
            if p.digest() != s.patch.digest or p.key() != key(s):
                raise Integrity
            stale = stale or status != "current"
            if s.evidence_digest:
                if f.digest() != s.evidence_digest:
                    raise Integrity
                results = tuple((c.variant, c.counts) for c in f.controls)
        if s.review:
            review = await db.get(CodeReview, s.review.id)
            if not review:
                raise Integrity
            record, status = await inspect(db, review)
            if record.digest() != s.review.digest or record.evidence_digest != s.evidence_digest:
                raise Integrity
            stale = stale or status != "current"
    events = (
        await db.execute(
            text("""SELECT kind,epoch,reference,created FROM workflow_events
 WHERE workflow=:w ORDER BY created,id LIMIT 128"""),
            dict(w=w),
        )
    ).mappings()
    op = (
        await db.execute(
            text("""SELECT id,phase,artifact FROM workflow_operations
 WHERE workflow=:w AND stage='resolve_review'"""),
            dict(w=w),
        )
    ).first()
    return Detail(
        task=t,
        status=row.status,
        lease=row.lease,
        epoch=row.epoch,
        heartbeat=row.heartbeat,
        expires=row.expires,
        latest=latest,
        previous=UUID(cp[1]) if cp and cp[1] else None,
        summary=summary,
        timeline=tuple(Event.model_validate(dict(x)) for x in events),
        operation=op.id if op else None,
        phase=op.phase if op else None,
        artifact=op.artifact if op else None,
        recovery_required=row.status != "cancelled"
        and row.lease != "active"
        and (
            not summary
            or summary.checkpoint != latest
            or row.lease == "expired"
            or row.status == "waiting_for_operator_investigation"
        ),
        stale=stale,
        results=results,
    )


async def listing(db: AsyncSession, limit: int = 10, offset: int = 0) -> list[UUID]:
    return list(
        await db.scalars(
            text("""SELECT id FROM workflow_instances ORDER BY created DESC,id
 LIMIT :limit OFFSET :offset"""),
            dict(limit=limit, offset=offset),
        )
    )
