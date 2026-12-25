from uuid import UUID

import sqlalchemy as sa
from pgvector.sqlalchemy import VECTOR  # type: ignore[import-untyped]
from sqlalchemy.orm import Mapped, mapped_column

from factory.models.jobs import Base


class SourceRevision(Base):
    __tablename__ = "source_revisions"
    repository: Mapped[str] = mapped_column(sa.String(140))
    revision: Mapped[str] = mapped_column(sa.String(40))
    model: Mapped[str] = mapped_column(sa.String(100))
    dimension: Mapped[int]
    __table_args__ = (
        sa.UniqueConstraint("repository", "revision"),
        sa.CheckConstraint("dimension = 384 AND length(model)>0", name="embedding_space"),
        sa.CheckConstraint("revision ~ '^[0-9a-f]{40}$'", name="commit_sha"),
        sa.CheckConstraint(
            "repository ~ '^[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}$'",
            name="owner_name",
        ),
    )


class SourceChunk(Base):
    __tablename__ = "source_chunks"
    source_id: Mapped[UUID] = mapped_column(sa.ForeignKey("source_revisions.id"))
    path: Mapped[str] = mapped_column(sa.String(512))
    ordinal: Mapped[int]
    start_line: Mapped[int]
    end_line: Mapped[int]
    content_hash: Mapped[str] = mapped_column(sa.String(64))
    content: Mapped[str] = mapped_column(sa.String(4096))
    embedding: Mapped[list[float]] = mapped_column(VECTOR(384))
    __table_args__ = (
        sa.UniqueConstraint("source_id", "path", "ordinal"),
        sa.CheckConstraint(
            "ordinal BETWEEN 0 AND 255 AND start_line>=1 AND end_line>=start_line",
            name="chunk_range",
        ),
        sa.CheckConstraint(
            "content_hash ~ '^[0-9a-f]{64}$' AND length(content)>0", name="chunk_content"
        ),
        sa.CheckConstraint(
            "path ~ '^[A-Za-z0-9_][A-Za-z0-9_.-]*(/[A-Za-z0-9_][A-Za-z0-9_.-]*)*$'",
            name="relative_path",
        ),
        sa.CheckConstraint("vector_norm(embedding)>0", name="nonzero"),
    )
