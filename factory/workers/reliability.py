"""One retry owner for publication. Never retry external inference."""

from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from factory.reviewing.evidence import Integrity
from factory.workflows.read import Summary
from factory.workflows.store import ACTIVE, Lease, Lost


class Failure(StrEnum):
    BROKER = "broker"
    INVALID = "invalid"
    AUTH = "authorization"
    AMBIGUOUS = "ambiguous"
    INVESTIGATE = "investigation"
    EXHAUSTED = "exhausted"


def backoff(attempt: int, created: datetime, now: datetime, jitter: float) -> float | None:
    if not 0 <= jitter <= 1 or attempt < 1:
        raise ValueError
    if attempt >= 3:
        return None
    delay = min(30, 2 ** (attempt - 1) + jitter)
    return delay if 0 <= (now - created).total_seconds() <= 120 - delay else None


async def failure(db: AsyncSession, event: UUID, code: Failure) -> None:
    await db.execute(
        text("""INSERT INTO workflow_failures
 (id,workflow,event,category,attempt,updated)
 SELECT :id,workflow,id,:code,attempts,clock_timestamp() FROM workflow_outbox
 WHERE id=:event AND attempts>0 ON CONFLICT(event,attempt) DO UPDATE
 SET category=:code,updated=clock_timestamp()"""),
        dict(id=uuid4(), event=event, code=code.value),
    )


async def cancel(db: AsyncSession, w: UUID, command: UUID) -> str:
    """Authenticated operator preemption. Ownership first, instance second."""
    row = (
        await db.execute(
            text("""SELECT epoch FROM workflow_ownership WHERE workflow=:w
    FOR UPDATE"""),
            dict(w=w),
        )
    ).one()
    prior = (
        await db.execute(
            text("SELECT id,phase FROM workflow_cancellations WHERE workflow=:w"), dict(w=w)
        )
    ).first()
    if prior:
        if prior.id != command:
            raise Integrity
        return str(prior.phase)
    instance = (
        await db.execute(
            text(f"""SELECT summary FROM workflow_instances WHERE id=:w
   AND status IN {ACTIVE} FOR UPDATE"""),
            dict(w=w),
        )
    ).one_or_none()
    if not instance:
        raise Lost
    lease = Lease(w, uuid4(), row.epoch + 1)
    await db.execute(
        text("""UPDATE workflow_ownership SET epoch=:e,owner=:o,
   expires=clock_timestamp()+interval '30 seconds',heartbeat=clock_timestamp(),
   acquired=clock_timestamp() WHERE workflow=:w"""),
        lease.params,
    )
    await lease.guard(db)
    ambiguous = await db.scalar(
        text("""UPDATE workflow_operations SET phase='ambiguous',
  failure='cancelled_in_flight' WHERE workflow=:w AND phase='dispatched' RETURNING id"""),
        dict(w=w),
    )
    phase = "investigate" if ambiguous else "cancelled"
    summary = None
    if instance.summary:
        v = Summary.model_validate_json(instance.summary)
        summary = Summary(
            state=v.state.change(status="cancelled", error="operator_stopped"),
            checkpoint=v.checkpoint,
            gate=None,
            interrupt=None,
        ).model_dump_json()
    await db.execute(
        text("""INSERT INTO workflow_cancellations(id,workflow,phase)
  VALUES (:id,:w,:phase)"""),
        dict(id=command, w=w, phase=phase),
    )
    await db.execute(
        text("""UPDATE workflow_instances SET status='cancelled',summary=:summary,
  updated=clock_timestamp() WHERE id=:w"""),
        dict(w=w, summary=summary),
    )
    await db.execute(
        text("""UPDATE workflow_outbox SET phase='cancelled' WHERE workflow=:w
  AND phase IN ('pending','publishing','published','retry')"""),
        dict(w=w),
    )
    await db.execute(
        text("""UPDATE workflow_commands SET phase='investigation' WHERE workflow=:w
  AND phase IN ('accepted','applying')"""),
        dict(w=w),
    )
    await lease.event(db, "cancelled", command)
    await db.execute(
        text("""UPDATE workflow_ownership SET owner=NULL,expires=clock_timestamp()
   WHERE workflow=:w AND owner=:o AND epoch=:e"""),
        lease.params,
    )
    return phase


async def redeliver(db: AsyncSession, event: UUID) -> None:
    """Explicit reconciliation after broker loss or a process crash. No new logical command."""
    w = await db.scalar(text("SELECT workflow FROM workflow_outbox WHERE id=:id"), dict(id=event))
    if not w:
        raise Integrity
    active = await db.scalar(
        text("""SELECT owner IS NOT NULL AND expires>clock_timestamp()
  FROM workflow_ownership WHERE workflow=:w FOR UPDATE"""),
        dict(w=w),
    )
    if active:
        raise Lost
    if await db.scalar(
        text("""SELECT 1 FROM workflow_operations WHERE workflow=:w
  AND phase IN ('dispatched','ambiguous')"""),
        dict(w=w),
    ):
        raise Integrity
    if not await db.scalar(
        text("""UPDATE workflow_outbox SET phase='pending',
   eligible=clock_timestamp() WHERE id=:id AND phase='published' AND attempts<3
   RETURNING id"""),
        dict(id=event),
    ):
        raise Integrity
