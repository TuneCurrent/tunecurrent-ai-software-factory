"""source_vectors

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-25 13:02:18.190980

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import VECTOR  # type: ignore[import-untyped]

# revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public VERSION '0.8.2'")
    if (
        op.get_bind().scalar(sa.text("SELECT extversion FROM pg_extension WHERE extname='vector'"))
        != "0.8.2"
    ):
        raise RuntimeError("Expected pgvector 0.8.2")
    op.create_table(
        "source_revisions",
        sa.Column("repository", sa.String(length=140), nullable=False),
        sa.Column("revision", sa.String(length=40), nullable=False),
        sa.Column("model", sa.String(length=100), nullable=False),
        sa.Column("dimension", sa.Integer(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "repository ~ '^[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}$'",
            name="owner_name",
        ),
        sa.CheckConstraint("revision ~ '^[0-9a-f]{40}$'", name="commit_sha"),
        sa.CheckConstraint("dimension = 384 AND length(model)>0", name="embedding_space"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("repository", "revision"),
    )
    op.create_table(
        "source_chunks",
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("path", sa.String(length=512), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("start_line", sa.Integer(), nullable=False),
        sa.Column("end_line", sa.Integer(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("content", sa.String(length=4096), nullable=False),
        sa.Column("embedding", VECTOR(dim=384), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "content_hash ~ '^[0-9a-f]{64}$' AND length(content)>0", name="chunk_content"
        ),
        sa.CheckConstraint(
            "path ~ '^[A-Za-z0-9_][A-Za-z0-9_.-]*(/[A-Za-z0-9_][A-Za-z0-9_.-]*)*$'",
            name="relative_path",
        ),
        sa.CheckConstraint(
            "ordinal BETWEEN 0 AND 255 AND start_line>=1 AND end_line>=start_line",
            name="chunk_range",
        ),
        sa.CheckConstraint("vector_norm(embedding)>0", name="nonzero"),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["source_revisions.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_id", "path", "ordinal"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("source_chunks")
    op.drop_table("source_revisions")
