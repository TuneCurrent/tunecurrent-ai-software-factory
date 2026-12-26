from datetime import datetime
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from factory.models.jobs import Base


class Execution(Base):
    __tablename__ = "bounded_jobs"
    proposal: Mapped[UUID] = mapped_column(sa.ForeignKey("patch_proposals.id"))
    variant: Mapped[str]
    binding: Mapped[str]
    phase: Mapped[str]
    permit_id: Mapped[UUID | None] = mapped_column(unique=True)
    reserved_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    permit: Mapped[str | None]
    evidence: Mapped[str | None]
    checksum: Mapped[str | None]
    __table_args__ = (
        sa.CheckConstraint(
            "variant in ('original','patched') AND length(binding)=64", name="job_target"
        ),
        sa.CheckConstraint(
            """phase in ('pending','preparing','running','cancelling','done','uncertain')
      AND (permit_id IS NULL) = (permit IS NULL)
      AND (permit_id IS NULL) = (reserved_at IS NULL)
      AND (permit IS NULL OR (
           permit::jsonb->>'authorization'=permit_id::text AND
           permit::jsonb->>'job'=id::text AND permit::jsonb->>'binding'=binding
      ) IS TRUE)
      AND (evidence IS NULL OR (
           evidence::jsonb->>'job'=id::text AND evidence::jsonb->>'binding'=binding
           AND (evidence::jsonb->>'authorization') IS NOT DISTINCT FROM permit_id::text
           AND (evidence::jsonb#>>'{result,status}'='cleanup_uncertain')=(phase='uncertain')
           AND (permit_id IS NOT NULL OR evidence::jsonb#>>'{result,status}'='cancelled')
      ) IS TRUE)
      AND (phase <> 'pending' OR permit_id IS NULL)
      AND (phase NOT IN ('preparing','running','cancelling') OR permit_id IS NOT NULL)
      AND (phase IN ('done','uncertain')) = (evidence IS NOT NULL)
      AND (checksum IS NULL) = (evidence IS NULL)
      AND octet_length(permit)<=4096 AND octet_length(evidence)<=8192
      AND checksum=encode(sha256(convert_to(evidence,'UTF8')),'hex')""",
            name="job_shape",
        ),
        sa.Index(
            "one_active_execution",
            sa.text("(1)"),
            unique=True,
            postgresql_where=sa.text("phase NOT IN ('pending','done')"),
        ),
    )
