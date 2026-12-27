"""A message identifies an intent. Only its signed database row can authorize work."""

import hmac
import random
from typing import Any, Literal
from uuid import UUID, uuid4, uuid5

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from factory.contracts import Digest
from factory.patching.service import Sessions
from factory.planning.models import Strict
from factory.reviewing.evidence import Integrity
from factory.workers.broker import QUEUE
from factory.workers.reliability import Failure, backoff, failure
from factory.workflows.operator import CommandRecord
from factory.workflows.read import detail
from factory.workflows.state import Input
from factory.workflows.store import acquire, create


class Busy(Exception):
    pass


class Message(Strict):
    version: Literal["dispatch-v1"] = "dispatch-v1"
    id: UUID
    event: UUID
    workflow: UUID
    operation: UUID
    revision: UUID
    digest: Digest
    command: UUID | None
    checkpoint: UUID | None

    def sign(self, key: bytes) -> str:
        return hmac.digest(key, self.model_dump_json().encode(), "sha256").hex()


async def submit(
    db: AsyncSession, t: Input, key: bytes, cmd: CommandRecord | None = None
) -> Message:
    w = t.workflow_id
    event = uuid5(w, "dispatch/" + (str(cmd.id) if cmd else "start"))
    await db.execute(text("SELECT pg_advisory_xact_lock(180002)"))
    prior = (
        await db.execute(
            text("SELECT body,signature FROM workflow_outbox WHERE id=:id"), dict(id=event)
        )
    ).first()
    if prior:
        old = Message.model_validate_json(prior.body)
        task = await db.scalar(text("SELECT task FROM workflow_instances WHERE id=:w"), dict(w=w))
        if old.sign(key) != prior.signature or task != t.model_dump_json():
            raise Integrity
        if cmd and await db.scalar(
            text("SELECT signature FROM workflow_commands WHERE id=:id"), dict(id=cmd.id)
        ) != cmd.sign(key):
            raise Integrity
        return old
    if (
        await db.scalar(
            text("""SELECT count(*) FROM workflow_outbox
  WHERE phase IN ('pending','publishing','published','retry')""")
        )
        >= 64
    ):
        raise Busy
    if not cmd:
        await create(db, t)
    lease = await acquire(db, w)
    if cmd:
        item = await detail(db, w)
        v = item.summary
        if (
            item.task != t
            or item.stale
            or not v
            or v.gate != cmd.decision.gate
            or v.interrupt != cmd.decision.interrupt_id
            or v.checkpoint != cmd.checkpoint
            or item.latest != cmd.checkpoint
        ):
            raise Integrity
        await db.execute(
            text("""INSERT INTO workflow_commands(id,workflow,checkpoint,decision,signature,phase)
    VALUES (:id,:w,:cp,:body,:sig,'accepted')"""),
            dict(id=cmd.id, w=w, cp=cmd.checkpoint, body=cmd.model_dump_json(), sig=cmd.sign(key)),
        )
        await lease.event(db, "accepted", cmd.id)
    msg = Message(
        id=uuid4(),
        event=event,
        workflow=w,
        operation=uuid5(event, "advance"),
        revision=t.revision.id,
        digest=t.revision.digest,
        command=cmd.id if cmd else None,
        checkpoint=cmd.checkpoint if cmd else None,
    )
    await db.execute(
        text("""INSERT INTO workflow_outbox
  (id,workflow,message,body,signature,phase,attempts,eligible)
  VALUES (:id,:w,:m,:body,:sig,'pending',0,clock_timestamp())"""),
        dict(id=event, w=w, m=msg.id, body=msg.model_dump_json(), sig=msg.sign(key)),
    )
    await lease.guard(db)
    await db.execute(
        text("""UPDATE workflow_ownership SET owner=NULL,expires=clock_timestamp()
   WHERE workflow=:w AND owner=:o AND epoch=:e"""),
        lease.params,
    )
    return msg


async def publish(s: Sessions, app: Any, key: bytes) -> bool:
    claim = uuid4()
    async with s.begin() as db:
        expired = await db.scalars(
            text("""UPDATE workflow_outbox SET phase='exhausted',
          failure='exhausted' WHERE phase IN ('publishing','retry') AND eligible<=clock_timestamp()
          AND (attempts>=3 OR created<clock_timestamp()-interval '120 seconds') RETURNING id""")
        )
        for event in expired:
            await failure(db, event, Failure.EXHAUSTED)
    async with s.begin() as db:
        row = (
            await db.execute(
                text("""WITH pick AS (SELECT id FROM workflow_outbox
   WHERE phase IN ('pending','publishing','retry') AND attempts<3
   AND eligible<=clock_timestamp() ORDER BY created FOR UPDATE SKIP LOCKED LIMIT 1)
   UPDATE workflow_outbox SET phase='publishing',claim=:claim,attempts=attempts+1,
   eligible=clock_timestamp()+interval '20 seconds' WHERE id IN (SELECT id FROM pick)
   RETURNING body,signature,id,attempts,created,clock_timestamp() AS stamp"""),
                dict(claim=claim),
            )
        ).first()
    if not row:
        return False
    try:
        msg = Message.model_validate_json(row.body)
        if msg.event != row.id or not hmac.compare_digest(msg.sign(key), row.signature):
            raise Integrity
        async with s.begin() as db:
            item = await detail(db, msg.workflow)
            if (
                item.stale
                or item.status == "cancelled"
                or item.phase in ("dispatched", "ambiguous")
            ):
                raise Integrity
    except (ValueError, Integrity):
        async with s.begin() as db:
            if await db.scalar(
                text("""UPDATE workflow_outbox SET phase='failed',failure='invalid'
              WHERE id=:id AND claim=:claim AND phase='publishing' RETURNING id"""),
                dict(id=row.id, claim=claim),
            ):
                await failure(db, row.id, Failure.INVALID)
        return True
    delay = backoff(row.attempts, row.created, row.stamp, random.random())
    try:
        app.send_task(
            "factory.advance",
            args=[row.body],
            task_id=str(msg.id),
            queue=QUEUE,
            serializer="json",
            retry=False,
            ignore_result=True,
        )
        phase = "published"
    except Exception:
        phase = "retry" if delay is not None else "exhausted"
    async with s.begin() as db:
        await db.execute(
            text("""UPDATE workflow_outbox SET phase=:phase,
   published=CASE WHEN :phase='published' THEN clock_timestamp() ELSE published END,
   failure=CASE WHEN :phase='published' THEN NULL ELSE 'broker' END,
   eligible=clock_timestamp()+:delay * interval '1 second'
   WHERE id=:id AND claim=:claim AND phase='publishing'"""),
            dict(phase=phase, id=msg.event, claim=claim, delay=delay or 0.0),
        )
        if phase != "published":
            await failure(db, msg.event, Failure.BROKER if phase == "retry" else Failure.EXHAUSTED)
    return True
