from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from factory.models.jobs import Base
from factory.models.tasks import binding


class Proposal(Base):
    __tablename__ = "implementation_plans"
    job_id: Mapped[UUID]
    revision_id: Mapped[UUID]
    digest: Mapped[str] = mapped_column(sa.String(64))
    base_sha: Mapped[str] = mapped_column(sa.String(40))
    content: Mapped[str] = mapped_column(sa.Text)
    review_status: Mapped[str] = mapped_column(sa.String(24))
    __table_args__ = (
        binding(),
        sa.Index("plans_by_revision", "job_id", "revision_id", "created_at"),
        sa.CheckConstraint(
            "review_status IN ('proposed','accepted_for_review','rejected')", name="plan_review"
        ),
        sa.CheckConstraint(
            "octet_length(content) BETWEEN 1 AND 24576 AND base_sha ~ '^[0-9a-f]{40}$'",
            name="plan_bounds",
        ),
        sa.CheckConstraint(
            """(
          content::jsonb ->> 'plan_id' = id::text AND
          content::jsonb ->> 'job_id' = job_id::text AND
          content::jsonb ->> 'revision_id' = revision_id::text AND
          content::jsonb ->> 'task_digest' = digest AND
          content::jsonb ->> 'base_sha' = base_sha AND
          content::jsonb -> 'execution_not_authorized' = 'true'::jsonb AND
          content::jsonb #> '{proposal,requires_human_review}' = 'true'::jsonb
        ) IS TRUE""",
            name="plan_binding",
        ),
    )
