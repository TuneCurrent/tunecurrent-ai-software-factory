from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class State(StrEnum):
    queued = "queued"
    running = "running"
    completed = "completed"
    failed = "failed"
    cancelled = "cancelled"


class EventType(StrEnum):
    job_created = "job_created"
    run_created = "run_created"
    transitioned = "transitioned"


class Base(DeclarativeBase):
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.clock_timestamp()
    )


class Current(Base):
    __abstract__ = True
    status: Mapped[State] = mapped_column(sa.Enum(State, native_enum=False, create_constraint=True))
    updated_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        server_default=sa.func.clock_timestamp(),
        onupdate=sa.func.clock_timestamp(),
    )


class Job(Current):
    __tablename__ = "jobs"
    title: Mapped[str] = mapped_column(sa.String(200))
    description: Mapped[str] = mapped_column(sa.Text)
    repository: Mapped[str | None] = mapped_column(sa.String(255))
    __table_args__ = (
        sa.Index("jobs_order", "created_at", "id"),
        sa.CheckConstraint(
            "length(trim(title)) > 0 AND length(trim(description)) > 0 "
            "AND length(description) <= 4000",
            name="job_content",
        ),
    )


class Run(Current):
    __tablename__ = "job_runs"
    job_id: Mapped[UUID] = mapped_column(sa.ForeignKey("jobs.id"))
    attempt_number: Mapped[int]
    started_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(sa.String(48))
    __table_args__ = (
        sa.UniqueConstraint("job_id", "attempt_number"),
        sa.UniqueConstraint("job_id", "id"),
        sa.CheckConstraint("attempt_number > 0", name="positive_attempt"),
        sa.CheckConstraint(
            "error_code IS NULL OR (status='failed' AND error_code ~ '^[A-Z][A-Z0-9_]{0,47}$')",
            name="safe_code",
        ),
        sa.Index(
            "one_active_run",
            "job_id",
            unique=True,
            postgresql_where=sa.text("status IN ('queued','running')"),
        ),
    )


class Event(Base):
    __tablename__ = "job_events"
    job_id: Mapped[UUID] = mapped_column(sa.ForeignKey("jobs.id"))
    run_id: Mapped[UUID | None]
    event_type: Mapped[EventType] = mapped_column(
        sa.Enum(EventType, native_enum=False, create_constraint=True)
    )
    previous_status: Mapped[State | None] = mapped_column(
        sa.Enum(State, name="previous_state", native_enum=False, create_constraint=True)
    )
    new_status: Mapped[State | None] = mapped_column(
        sa.Enum(State, name="new_state", native_enum=False, create_constraint=True)
    )
    __table_args__ = (
        sa.ForeignKeyConstraint(["job_id", "run_id"], ["job_runs.job_id", "job_runs.id"]),
        sa.Index("events_order", "job_id", "created_at", "id"),
    )
