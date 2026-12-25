from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from factory.contracts import Approval
from factory.models.jobs import Base


class TaskRevision(Base):
    __tablename__ = "task_revisions"
    job_id: Mapped[UUID] = mapped_column(sa.ForeignKey("jobs.id"))
    number: Mapped[int]
    canonical: Mapped[str] = mapped_column(sa.Text)
    digest: Mapped[str] = mapped_column(sa.String(64))
    __table_args__ = (
        sa.UniqueConstraint("job_id", "number"),
        sa.UniqueConstraint("job_id", "digest"),
        sa.UniqueConstraint("job_id", "id", "digest"),
        sa.CheckConstraint("number > 0", name="positive_revision"),
        sa.CheckConstraint(
            "digest = encode(sha256(convert_to(canonical, 'UTF8')), 'hex')", name="canonical_hash"
        ),
        sa.CheckConstraint(
            "octet_length(canonical) <= 65536 AND "
            "(canonical::jsonb ->> 'job_id') IS NOT DISTINCT FROM job_id::text",
            name="bound_job",
        ),
    )


class Binding(Base):
    __abstract__ = True
    job_id: Mapped[UUID]
    revision_id: Mapped[UUID]
    digest: Mapped[str] = mapped_column(sa.String(64))
    state: Mapped[Approval] = mapped_column(
        sa.Enum(Approval, native_enum=False, create_constraint=True)
    )


def binding() -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["job_id", "revision_id", "digest"],
        ["task_revisions.job_id", "task_revisions.id", "task_revisions.digest"],
    )


class ApprovalState(Binding):
    __tablename__ = "task_approval_states"
    __table_args__ = (
        binding(),
        sa.UniqueConstraint("revision_id"),
        sa.Index(
            "one_open_task",
            "job_id",
            unique=True,
            postgresql_where=sa.text("state IN ('pending','approved')"),
        ),
    )


class Audit(Binding):
    __tablename__ = "task_decisions"
    sequence: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(), unique=True)
    actor_label: Mapped[str | None] = mapped_column(sa.String(48))
    verified_principal: Mapped[UUID | None]
    __table_args__ = (
        binding(),
        sa.UniqueConstraint("revision_id", "state"),
        sa.Index("job_decisions", "job_id", "sequence"),
        sa.CheckConstraint("verified_principal IS NULL", name="no_verified_actor"),
        sa.CheckConstraint(
            "(state IN ('pending','superseded') AND actor_label IS NULL) OR "
            "(state IN ('approved','rejected','revoked') AND actor_label IS NOT NULL "
            "AND actor_label ~ '^[A-Za-z][A-Za-z0-9_.-]{0,47}$')",
            name="decision_actor",
        ),
    )
