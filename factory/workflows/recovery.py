"""All live generation is confined to one explicitly requested pricing review."""

import os
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from factory.reviewing import service
from factory.reviewing.evidence import Integrity
from factory.workflows.graph import Uncertain
from factory.workflows.nodes import Factory
from factory.workflows.state import Decision, Ref, Result, Stage, State, gate
from factory.workflows.store import Lease


class Durable:
    def __init__(
        self, adapter: Factory, lease: Lease, *, generate: bool = False, crash: bool = False
    ):
        self.a = adapter
        self.lease = lease
        self.generate = generate
        self.crash = crash

    async def check(self, s: State) -> None:
        if s.task.workflow_id != self.lease.w or s.task.mode != "reuse" or s.task.selected_review:
            raise Integrity
        await self.a.check(s)
        async with self.a.sessions.begin() as db:
            await self.lease.guard(db)

    async def evidence(self, s: State, d: Decision) -> State | None:
        return await self.a.evidence(s, d)

    async def perform(self, s: State, name: Stage) -> tuple[State, Result]:
        if name not in ("resolve_plan", "resolve_patch", "resolve_review"):
            return await self.a.perform(s, name)
        uid = s.operation(name)
        binding = gate(s, name).binding
        args = dict(**self.lease.params, id=uid, stage=name, b=binding, attempt=uuid4())
        async with self.a.sessions.begin() as db:
            await self.lease.guard(db)
            await db.execute(
                text("""INSERT INTO workflow_operations
    (id,workflow,stage,binding,phase,epoch,attempt)
    VALUES (:id,:w,:stage,:b,'reserved',:e,:attempt) ON CONFLICT DO NOTHING"""),
                args,
            )
            row = (
                await db.execute(
                    text("""SELECT phase,artifact,checksum FROM workflow_operations
    WHERE id=:id AND workflow=:w AND stage=:stage AND binding=:b"""),
                    args,
                )
            ).one()
            if row.phase in ("dispatched", "ambiguous"):
                raise Uncertain
            if name == "resolve_review" and row.phase == "reserved":
                if (
                    not self.generate
                    or not s.patch
                    or not s.original
                    or not s.patched
                    or not s.evidence_digest
                ):
                    raise Uncertain
                await db.execute(
                    text("""UPDATE workflow_operations SET phase='dispatched',epoch=:e
     WHERE id=:id AND phase='reserved'"""),
                    args,
                )

        async def complete(db: AsyncSession, ref: Ref | None) -> None:
            await self.lease.guard(db)
            if not await db.scalar(
                text("""UPDATE workflow_operations SET phase='completed',
    artifact=:artifact,checksum=:checksum,completed=clock_timestamp(),epoch=:e
    WHERE id=:id AND workflow=:w AND binding=:b AND phase=:phase RETURNING id"""),
                dict(
                    **args,
                    artifact=ref.id if ref else None,
                    checksum=ref.digest if ref else binding,
                    phase="dispatched" if name == "resolve_review" else "reserved",
                ),
            ):
                raise Integrity
            await self.lease.event(db, name, uid)

        async def commit(db: AsyncSession, r: service.Record) -> None:
            if r.id != uid or r.evidence_digest != s.evidence_digest:
                raise Integrity
            await complete(db, Ref(id=r.id, digest=r.digest()))

        if name == "resolve_review":
            if not s.patch:
                raise Integrity
            if row.phase == "reserved":
                await service.generate(
                    self.a.sessions, self.a.client, s.patch.id, uid, self.a.limit, commit=commit
                )
                if self.crash and (
                    (
                        not self.a.client.injected_transport
                        and str(s.patch.id) == "85d666e3-a782-472d-abda-01ce01331830"
                    )
                    or (
                        self.a.client.injected_transport
                        and self.a.client.coordinator
                        and self.a.client.coordinator.postgres_port == 55437
                    )
                ):
                    os._exit(87)
            elif row.artifact != uid:
                raise Integrity
            # Final mode cannot call inference even when an expected artifact disappeared.
            async with self.a.sessions.begin() as db:
                checksum = await db.scalar(
                    text("SELECT checksum FROM workflow_operations WHERE id=:id"), args
                )
            updated, _ = await self.a.resolve_review(
                s.change(review=Ref(id=uid, digest=checksum)), True
            )
            result: Result = "generated" if row.phase == "reserved" else "reused"
        else:
            updated, result = await self.a.perform(s, name)
        ref = {
            "resolve_plan": updated.plan,
            "resolve_patch": updated.patch,
            "resolve_review": updated.review,
        }[name]
        async with self.a.sessions.begin() as db:
            if row.phase == "completed":
                if (row.artifact, row.checksum) != (
                    (ref.id, ref.digest) if ref else (None, binding)
                ):
                    raise Integrity
                await self.lease.event(db, "reconciled", uid)
            elif name != "resolve_review":
                await complete(db, ref)
        return updated, result
