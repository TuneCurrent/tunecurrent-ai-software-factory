from datetime import datetime
from typing import Annotated, Self
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy.ext.asyncio import AsyncSession

from factory.database import session
from factory.jobs import Jobs
from factory.models.jobs import EventType, State

router = APIRouter(prefix="/api", tags=["Local jobs"])
DB = Annotated[AsyncSession, Depends(session, scope="function")]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=100000)]


class CreateJob(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=200, pattern=r"^[^\x00]+$")
    description: str = Field(min_length=1, max_length=4000, pattern=r"^[^\x00]+$")
    repository: str | None = Field(
        default=None, min_length=1, max_length=255, pattern=r"^[\w.-]+/[\w.-]+$"
    )


class Transition(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: State
    error_code: str | None = Field(default=None, pattern=r"^[A-Z][A-Z0-9_]{0,47}$")

    @model_validator(mode="after")
    def only_failed(self) -> Self:
        if self.error_code and self.status != State.failed:
            raise ValueError("Only failed runs accept error codes")
        return self


class Record(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    created_at: datetime


class JobView(Record):
    title: str
    description: str
    repository: str | None
    status: State
    updated_at: datetime


class RunView(Record):
    job_id: UUID
    attempt_number: int
    status: State
    updated_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    error_code: str | None


class EventView(Record):
    job_id: UUID
    run_id: UUID | None
    event_type: EventType
    previous_status: State | None
    new_status: State | None


@router.post("/jobs", status_code=201)
async def create(body: CreateJob, db: DB) -> JobView:
    return JobView.model_validate(
        await Jobs(db).create(body.title, body.description, body.repository)
    )


@router.get("/jobs")
async def jobs(db: DB, limit: Limit = 25, offset: Offset = 0) -> list[JobView]:
    return [JobView.model_validate(row) for row in await Jobs(db).list_jobs(limit, offset)]


@router.get("/jobs/{job_id}")
async def job(job_id: UUID, db: DB) -> JobView:
    return JobView.model_validate(await Jobs(db).get(job_id))


@router.post("/jobs/{job_id}/runs", status_code=201)
async def create_run(job_id: UUID, db: DB) -> RunView:
    return RunView.model_validate(await Jobs(db).create_run(job_id))


@router.get("/jobs/{job_id}/runs")
async def runs(job_id: UUID, db: DB, limit: Limit = 25, offset: Offset = 0) -> list[RunView]:
    return [RunView.model_validate(row) for row in await Jobs(db).runs(job_id, limit, offset)]


@router.get("/jobs/{job_id}/events")
async def events(job_id: UUID, db: DB, limit: Limit = 25, offset: Offset = 0) -> list[EventView]:
    return [EventView.model_validate(row) for row in await Jobs(db).events(job_id, limit, offset)]


@router.post("/runs/{run_id}/transitions")
async def transition(run_id: UUID, body: Transition, db: DB) -> RunView:
    return RunView.model_validate(await Jobs(db).transition(run_id, body.status, body.error_code))
