"""Single-workflow ownership. Lock job/task before ownership when both are needed."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from factory.workflows.state import Input

ACTIVE = """('created','running','waiting_for_plan_review','waiting_for_patch_review',
'waiting_for_test_evidence')"""
VALID = """workflow=:w AND owner=:o AND epoch=:e AND expires>clock_timestamp()"""


class Lost(Exception):
    pass


async def create(db: AsyncSession, t: Input) -> None:
    if (
        t.mode != "reuse"
        or t.selected_review
        or str(t.workflow_id) == "040bc9cc-e7e0-413c-bde9-a7e791aa0499"
    ):
        raise ValueError("unsupported workflow")
    await db.execute(text("SELECT pg_advisory_xact_lock(170001)"))
    if (
        await db.scalar(text(f"SELECT count(*) FROM workflow_instances WHERE status in {ACTIVE}"))
        >= 16
    ):
        raise Lost
    await db.execute(
        text("""INSERT INTO workflow_instances
 (id,job_id,revision_id,digest,task,version,status,updated)
 VALUES (:w,:job,:r,:d,:task,'pricing-v1','created',clock_timestamp())"""),
        dict(
            w=t.workflow_id,
            job=t.job_id,
            r=t.revision.id,
            d=t.revision.digest,
            task=t.model_dump_json(),
        ),
    )


@dataclass(frozen=True)
class Lease:
    w: UUID
    o: UUID
    e: int

    @property
    def params(self) -> dict[str, Any]:
        return dict(w=self.w, o=self.o, e=self.e)

    async def guard(self, db: AsyncSession) -> None:
        if not await db.scalar(
            text(f"SELECT 1 FROM workflow_ownership WHERE {VALID} FOR UPDATE"), self.params
        ):
            raise Lost

    async def event(self, db: AsyncSession, kind: str, ref: UUID | None = None) -> None:
        await self.guard(db)
        if not await db.scalar(
            text("""INSERT INTO workflow_events(id,workflow,epoch,kind,reference)
   SELECT :id,:w,:e,:kind,:ref WHERE
   (SELECT count(*) FROM workflow_events WHERE workflow=:w)<128 RETURNING id"""),
            dict(**self.params, id=uuid4(), kind=kind, ref=ref),
        ):
            raise Lost

    async def update(self, s: async_sessionmaker[AsyncSession], release: bool = False) -> None:
        values = (
            "owner=NULL,expires=clock_timestamp()"
            if release
            else "heartbeat=clock_timestamp(),expires=clock_timestamp()+interval '30 seconds'"
        )
        async with s.begin() as db:
            if not await db.scalar(
                text(f"UPDATE workflow_ownership SET {values} WHERE {VALID} RETURNING epoch"),
                self.params,
            ):
                raise Lost


async def acquire(db: AsyncSession, w: UUID) -> Lease:
    await db.execute(
        text("SELECT epoch FROM workflow_ownership WHERE workflow=:w FOR UPDATE"), dict(w=w)
    )
    if not await db.scalar(
        text(f"""SELECT 1 FROM workflow_instances WHERE id=:w
  AND version='pricing-v1' AND status in {ACTIVE} FOR UPDATE"""),
        dict(w=w),
    ):
        raise Lost
    o = uuid4()
    old = await db.scalar(text("SELECT owner FROM workflow_ownership WHERE workflow=:w"), dict(w=w))
    e = await db.scalar(
        text("""INSERT INTO workflow_ownership
 (id,workflow,owner,epoch,expires,heartbeat,acquired)
 VALUES (:id,:w,:o,1,clock_timestamp()+interval '30 seconds',clock_timestamp(),clock_timestamp())
 ON CONFLICT (workflow) DO UPDATE SET owner=:o,epoch=workflow_ownership.epoch+1,
 expires=clock_timestamp()+interval '30 seconds',heartbeat=clock_timestamp(),
 acquired=clock_timestamp() WHERE workflow_ownership.expires<=clock_timestamp()
 RETURNING epoch"""),
        dict(id=uuid4(), w=w, o=o),
    )
    if not e:
        raise Lost
    lease = Lease(w, o, e)
    if old:
        await lease.event(db, "expired")
    await lease.event(db, "created" if e == 1 else "transfer", o)
    return lease


@asynccontextmanager
async def owned(
    s: async_sessionmaker[AsyncSession], t: Input, new: bool = False
) -> AsyncIterator[Lease]:
    async with s.begin() as db:
        if new:
            await create(db, t)
        lease = await acquire(db, t.workflow_id)

    async def pulse() -> None:
        while True:
            await asyncio.sleep(5)
            await lease.update(s)

    try:
        async with asyncio.TaskGroup() as group:
            beat = group.create_task(pulse())
            try:
                yield lease
            finally:
                beat.cancel()
    finally:
        await lease.update(s, True)
