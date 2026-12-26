from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from factory.models.jobs import Base
from factory.models.tasks import binding


class PatchRow(Base):
    __tablename__ = "patch_proposals"
    job_id: Mapped[UUID]
    revision_id: Mapped[UUID]
    digest: Mapped[str] = mapped_column(sa.String(64))
    base_sha: Mapped[str] = mapped_column(sa.String(40))
    content: Mapped[str] = mapped_column(sa.Text)
    proposal_digest: Mapped[str] = mapped_column(sa.String(64))
    __table_args__ = (
        binding(),
        sa.Index("patches_by_revision", "job_id", "revision_id", "created_at"),
        sa.CheckConstraint(
            "octet_length(content) BETWEEN 1 AND 98304 AND "
            "proposal_digest = encode(sha256(convert_to(content,'UTF8')),'hex')",
            name="patch_integrity",
        ),
        sa.CheckConstraint(
            """(
            content::jsonb ->> 'proposal_id' = id::text AND
            content::jsonb ->> 'job_id' = job_id::text AND
            content::jsonb ->> 'revision_id' = revision_id::text AND
            content::jsonb ->> 'task_digest' = digest AND
            content::jsonb ->> 'base_sha' = base_sha AND
            content::jsonb ->> 'review_status' = 'proposed' AND
            content::jsonb ->> 'origin' IN ('mock','ollama') AND
            content::jsonb ->> 'model' = 'qwen4:latest' AND
            content::jsonb -> 'execution_not_authorized' = 'true'::jsonb AND
            content::jsonb -> 'requires_human_review' = 'true'::jsonb AND
            jsonb_array_length(content::jsonb -> 'files') BETWEEN 1 AND 4 AND
            octet_length(content::jsonb ->> 'diff') BETWEEN 1 AND 32768
        ) IS TRUE""",
            name="patch_binding",
        ),
    )
