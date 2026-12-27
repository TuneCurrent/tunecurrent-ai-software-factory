"""Database observations, never proof of liveness."""

import asyncio
from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from factory.models.reviews import CodeReview
from factory.patching.models import Metrics
from factory.planning.models import Strict
from factory.reviewing.evidence import Integrity
from factory.reviewing.service import inspect
from factory.workers.broker import QUEUE, connection
from factory.workers.dispatch import Message
from factory.workers.reliability import Failure
from factory.workflows.read import detail


class Worker(Strict):
    id: UUID
    heartbeat: datetime
    observed: bool
    workflow: UUID | None


class Dispatch(Strict):
    event: UUID
    operation: UUID
    message: UUID
    phase: Literal[
        "pending",
        "publishing",
        "published",
        "retry",
        "done",
        "failed",
        "exhausted",
        "investigate",
        "cancelled",
    ]
    attempts: int
    eligible: datetime
    published: datetime | None
    failure: Failure | None


class Observation(Strict):
    worker: UUID
    event: UUID
    created: datetime
    epoch: int | None
    outcome: Literal["received", "done", "busy", "duplicate", "investigate", "interrupted"]


class Monitor(Strict):
    workers: tuple[Worker, ...]
    events: tuple[Dispatch, ...]
    deliveries: tuple[Observation, ...]
    pending: int
    backlog: int
    active: int
    completed: int
    retries: int
    investigations: int
    broker: int | None
    reservation: UUID | None
    inference: Literal["active", "ambiguous", "idle"]
    cancellation: Literal["cancelled", "investigate"] | None
    metrics: Metrics | None


def depth() -> int | None:
    try:
        with connection(False) as client:
            return int(client.llen(QUEUE))
    except Exception:
        return None


async def monitor(db: AsyncSession, w: UUID) -> Monitor:
    d = await detail(db, w)
    workers = (
        await db.execute(
            text("""SELECT f.id,f.heartbeat,
   f.stopped IS NULL AND f.heartbeat>clock_timestamp()-interval '15 seconds' AS observed,
   (SELECT o.workflow FROM workflow_ownership o JOIN workflow_deliveries x ON
     x.workflow=o.workflow AND x.epoch=o.epoch WHERE x.worker=f.id AND o.owner IS NOT NULL
     AND o.expires>clock_timestamp() LIMIT 1) AS workflow
   FROM factory_workers f ORDER BY heartbeat DESC LIMIT 8""")
        )
    ).mappings()
    rows = (
        await db.execute(
            text("""SELECT o.*,
 (SELECT category FROM workflow_failures WHERE event=o.id ORDER BY attempt DESC LIMIT 1) category
 FROM workflow_outbox o WHERE workflow=:w ORDER BY created DESC LIMIT 16"""),
            dict(w=w),
        )
    ).all()
    events = []
    for row in rows:
        m = Message.model_validate_json(row.body)
        if m.workflow != w or m.event != row.id or m.id != row.message:
            raise Integrity
        events.append(
            Dispatch(
                event=m.event,
                operation=m.operation,
                message=m.id,
                phase=row.phase,
                attempts=row.attempts,
                eligible=row.eligible,
                published=row.published,
                failure=Failure(row.category or row.failure)
                if row.category or row.failure
                else None,
            )
        )
    observations = (
        await db.execute(
            text("""SELECT worker,event,created,epoch,outcome FROM
 workflow_deliveries WHERE workflow=:w ORDER BY created DESC LIMIT 64"""),
            dict(w=w),
        )
    ).mappings()
    counts = (
        await db.execute(
            text("""SELECT
 count(*) FILTER(WHERE phase IN ('pending','publishing','published','retry')) pending,
 count(*) FILTER(WHERE phase IN ('pending','publishing','retry')) backlog,
 count(*) FILTER(WHERE phase='retry') retries,
 count(*) FILTER(WHERE phase IN ('failed','exhausted','investigate')) investigations,
 (SELECT count(*) FROM workflow_deliveries x JOIN workflow_ownership o ON
 x.workflow=o.workflow AND x.epoch=o.epoch WHERE x.outcome='received' AND o.owner IS NOT NULL
 AND o.expires>clock_timestamp()) active,
 (SELECT count(*) FROM workflow_deliveries WHERE outcome='done') completed FROM workflow_outbox""")
        )
    ).one()
    slot = (
        await db.execute(text("SELECT id,phase FROM factory_inference WHERE phase!='done' LIMIT 1"))
    ).first()
    metrics = None
    if d.artifact:
        review = await db.get(CodeReview, d.artifact)
        if (
            not review
            or not d.task.selected_patch
            or review.proposal_id != d.task.selected_patch.id
        ):
            raise Integrity
        metrics = (await inspect(db, review))[0].metrics
    return Monitor(
        workers=tuple(Worker.model_validate(dict(r)) for r in workers),
        events=tuple(events),
        deliveries=tuple(Observation.model_validate(dict(x)) for x in observations),
        pending=counts.pending,
        backlog=counts.backlog,
        retries=counts.retries,
        investigations=counts.investigations,
        active=counts.active,
        completed=counts.completed,
        broker=await asyncio.to_thread(depth),
        reservation=slot.id if slot else None,
        inference=slot.phase if slot else "idle",
        metrics=metrics,
        cancellation=await db.scalar(
            text("SELECT phase FROM workflow_cancellations WHERE workflow=:w"), dict(w=w)
        ),
    )
