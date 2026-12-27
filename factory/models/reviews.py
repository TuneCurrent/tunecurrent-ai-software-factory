from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from factory.models.jobs import Base
from factory.models.tasks import binding


class CodeReview(Base):
    __tablename__ = "code_reviews"
    job_id: Mapped[UUID]
    revision_id: Mapped[UUID]
    digest: Mapped[str] = mapped_column(sa.String(64))
    proposal_id: Mapped[UUID] = mapped_column(sa.ForeignKey("patch_proposals.id"))
    content: Mapped[str] = mapped_column(sa.Text)
    checksum: Mapped[str] = mapped_column(sa.String(64))
    __table_args__ = (
        binding(),
        sa.Index("review_history", "proposal_id", "created_at"),
        sa.CheckConstraint(
            """octet_length(content) BETWEEN 1 AND 65536
    AND checksum=encode(sha256(convert_to(content,'UTF8')),'hex')
    AND (content::jsonb->>'id'=id::text
    AND content::jsonb#>>'{facts,proposal_id}'=proposal_id::text
    AND content::jsonb#>>'{facts,revision}'=revision_id::text
    AND content::jsonb#>>'{facts,task_digest}'=digest
    AND content::jsonb @> '{"requires_human_review": true,"execution_not_authorized": true,
    "merge_not_authorized": true,"deployment_not_authorized": true}'::jsonb) IS TRUE""",
            name="review_integrity",
        ),
    )
