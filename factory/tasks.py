"""Caller owns the transaction. All writes serialize on the existing job row."""

from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from factory.contracts import Approval, Decision, Specification, Submission
from factory.jobs import InvalidTransition, Jobs, MissingRecord
from factory.models.tasks import ApprovalState, Audit, TaskRevision


class RevisionConflict(InvalidTransition):
    pass


class DecisionConflict(InvalidTransition):
    pass


def checked_spec(row: TaskRevision) -> Specification:
    try:
        spec = Specification.model_validate_json(row.canonical)
    except ValidationError:
        raise RevisionConflict from None
    if (
        spec.job_id != row.job_id
        or spec.canonical() != row.canonical
        or spec.digest() != row.digest
    ):
        raise RevisionConflict
    return spec


class Tasks:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def revisions(
        self, job_id: UUID, limit: int, offset: int, number: int | None = None
    ) -> list[tuple[TaskRevision, ApprovalState]]:
        await Jobs(self.db).get(job_id)
        stmt = (
            select(TaskRevision, ApprovalState)
            .join(ApprovalState)
            .where(TaskRevision.job_id == job_id)
        )
        if number is not None:
            stmt = stmt.where(TaskRevision.number == number)
        rows = await self.db.execute(
            stmt.order_by(TaskRevision.number.desc())
            .limit(limit)
            .offset(offset)
            .execution_options(populate_existing=True)
        )
        return [(r, a) for r, a in rows]

    async def history(self, job_id: UUID, limit: int, offset: int) -> list[Audit]:
        await Jobs(self.db).get(job_id)
        return list(
            await self.db.scalars(
                select(Audit)
                .where(Audit.job_id == job_id)
                .order_by(Audit.sequence)
                .limit(limit)
                .offset(offset)
            )
        )

    async def _record(
        self, state: ApprovalState, value: Approval, actor: str | None = None
    ) -> Audit:
        state.state = value
        entry = Audit(
            job_id=state.job_id,
            revision_id=state.revision_id,
            digest=state.digest,
            state=value,
            actor_label=actor,
        )
        self.db.add(entry)
        await self.db.flush()
        return entry

    async def submit(self, job_id: UUID, body: Submission) -> tuple[TaskRevision, ApprovalState]:
        job = await Jobs(self.db).get(job_id, lock=True)
        spec = body.specification
        if spec.job_id != job_id or (job.repository and job.repository != spec.repository):
            raise RevisionConflict
        current = await self.revisions(job_id, 1, 0)
        if body.expected_revision != (current[0][0].number if current else 0):
            raise RevisionConflict
        digest = spec.digest()
        if await self.db.scalar(
            select(TaskRevision.id).where(
                TaskRevision.job_id == job_id, TaskRevision.digest == digest
            )
        ):
            raise RevisionConflict
        if current:
            previous, state = current[0]
            if checked_spec(previous).repository != spec.repository:
                raise RevisionConflict
            if state.state in {Approval.pending, Approval.approved}:
                await self._record(state, Approval.superseded)
        revision = TaskRevision(
            job_id=job_id,
            number=body.expected_revision + 1,
            canonical=spec.canonical(),
            digest=digest,
        )
        self.db.add(revision)
        await self.db.flush()
        pending = ApprovalState(job_id=job_id, revision_id=revision.id, digest=digest)
        self.db.add(pending)
        await self._record(pending, Approval.pending)
        return revision, pending

    async def decide(self, job_id: UUID, body: Decision) -> Audit:
        await Jobs(self.db).get(job_id, lock=True)
        current = await self.revisions(job_id, 1, 0)
        if not current:
            raise MissingRecord
        revision, state = current[0]
        if (revision.id, revision.number, revision.digest) != (
            body.revision_id,
            body.expected_revision,
            body.digest,
        ):
            raise RevisionConflict
        checked_spec(revision)
        expected = Approval.approved if body.decision == "revoked" else Approval.pending
        if state.state != expected:
            raise DecisionConflict
        return await self._record(state, Approval(body.decision), body.actor_label)
