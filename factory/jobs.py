"""Operations require a caller-owned transaction. Always lock the job first."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from factory.models.jobs import Event, EventType, Job, Run, State


class MissingRecord(Exception):
    pass


class InvalidTransition(Exception):
    pass


def validate_transition(current: State, target: State) -> None:
    allowed = {
        State.queued: {State.running, State.cancelled},
        State.running: {State.completed, State.failed, State.cancelled},
    }
    if target not in allowed.get(current, set()):
        raise InvalidTransition


class Jobs:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get(self, job_id: UUID, *, lock: bool = False) -> Job:
        job = await self.db.get(Job, job_id, with_for_update=lock, populate_existing=lock)
        if job is None:
            raise MissingRecord
        return job

    async def create(self, title: str, description: str, repository: str | None) -> Job:
        job = Job(title=title, description=description, repository=repository, status=State.queued)
        self.db.add(job)
        await self.db.flush()
        self.db.add(Event(job_id=job.id, event_type=EventType.job_created, new_status=job.status))
        return job

    async def list_jobs(self, limit: int, offset: int) -> list[Job]:
        query = select(Job).order_by(Job.created_at.desc(), Job.id.desc())
        return list(await self.db.scalars(query.limit(limit).offset(offset)))

    async def runs(self, job_id: UUID, limit: int, offset: int) -> list[Run]:
        await self.get(job_id)
        query = select(Run).where(Run.job_id == job_id).order_by(Run.attempt_number)
        return list(await self.db.scalars(query.limit(limit).offset(offset)))

    async def events(self, job_id: UUID, limit: int, offset: int) -> list[Event]:
        await self.get(job_id)
        query = select(Event).where(Event.job_id == job_id).order_by(Event.created_at, Event.id)
        return list(await self.db.scalars(query.limit(limit).offset(offset)))

    async def create_run(self, job_id: UUID) -> Run:
        job = await self.get(job_id, lock=True)
        last = await self.db.scalar(
            select(func.max(Run.attempt_number)).where(Run.job_id == job_id)
        )
        if last and job.status not in {State.failed, State.cancelled}:
            raise InvalidTransition
        previous = job.status
        job.status = State.queued
        job.updated_at = datetime.now(UTC)
        run = Run(job_id=job.id, status=State.queued, attempt_number=(last or 0) + 1)
        self.db.add(run)
        await self.db.flush()
        self.db.add(
            Event(
                job_id=job.id,
                run_id=run.id,
                event_type=EventType.run_created,
                previous_status=previous,
                new_status=run.status,
            )
        )
        return run

    async def transition(self, run_id: UUID, target: State, error_code: str | None = None) -> Run:
        job_id = await self.db.scalar(select(Run.job_id).where(Run.id == run_id))
        if job_id is None:
            raise MissingRecord
        job = await self.get(job_id, lock=True)
        run = await self.db.get(Run, run_id, with_for_update=True, populate_existing=True)
        if run is None:
            raise MissingRecord
        previous = run.status
        validate_transition(previous, target)
        now = datetime.now(UTC)
        if target == State.running:
            run.started_at = now
        else:
            run.finished_at = now
        run.status = job.status = target
        run.updated_at = job.updated_at = now
        run.error_code = error_code
        self.db.add(
            Event(
                job_id=job.id,
                run_id=run.id,
                event_type=EventType.transitioned,
                previous_status=previous,
                new_status=target,
            )
        )
        await self.db.flush()
        return run
