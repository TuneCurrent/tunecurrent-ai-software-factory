"""task_approvals

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-25 13:11:05.197237

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""

    op.create_table(
        "task_revisions",
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("canonical", sa.Text(), nullable=False),
        sa.Column("digest", sa.String(length=64), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "digest = encode(sha256(convert_to(canonical, 'UTF8')), 'hex')", name="canonical_hash"
        ),
        sa.CheckConstraint(
            "octet_length(canonical) <= 65536 "
            "AND (canonical::jsonb ->> 'job_id') IS NOT DISTINCT FROM job_id::text",
            name="bound_job",
        ),
        sa.CheckConstraint("number > 0", name="positive_revision"),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["jobs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("job_id", "digest"),
        sa.UniqueConstraint("job_id", "id", "digest"),
        sa.UniqueConstraint("job_id", "number"),
    )
    op.create_table(
        "task_approval_states",
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("revision_id", sa.Uuid(), nullable=False),
        sa.Column("digest", sa.String(length=64), nullable=False),
        sa.Column(
            "state",
            sa.Enum(
                "pending",
                "approved",
                "rejected",
                "revoked",
                "superseded",
                name="approval",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["job_id", "revision_id", "digest"],
            ["task_revisions.job_id", "task_revisions.id", "task_revisions.digest"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("revision_id"),
    )
    op.create_index(
        "one_open_task",
        "task_approval_states",
        ["job_id"],
        unique=True,
        postgresql_where=sa.text("state IN ('pending','approved')"),
    )
    op.create_table(
        "task_decisions",
        sa.Column("sequence", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("actor_label", sa.String(length=48), nullable=True),
        sa.Column("verified_principal", sa.Uuid(), nullable=True),
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("revision_id", sa.Uuid(), nullable=False),
        sa.Column("digest", sa.String(length=64), nullable=False),
        sa.Column(
            "state",
            sa.Enum(
                "pending",
                "approved",
                "rejected",
                "revoked",
                "superseded",
                name="approval",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(state IN ('pending','superseded') AND actor_label IS NULL) OR "
            "(state IN ('approved','rejected','revoked') AND actor_label IS NOT NULL "
            "AND actor_label ~ '^[A-Za-z][A-Za-z0-9_.-]{0,47}$')",
            name="decision_actor",
        ),
        sa.CheckConstraint("verified_principal IS NULL", name="no_verified_actor"),
        sa.ForeignKeyConstraint(
            ["job_id", "revision_id", "digest"],
            ["task_revisions.job_id", "task_revisions.id", "task_revisions.digest"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("revision_id", "state"),
        sa.UniqueConstraint("sequence"),
    )
    op.create_index("job_decisions", "task_decisions", ["job_id", "sequence"], unique=False)

    op.execute("""
        CREATE FUNCTION reject_task_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'Immutable task record' USING ERRCODE = '23514';
        END;
        $$
    """)
    for table in ("task_revisions", "task_decisions"):
        op.execute(
            f"CREATE TRIGGER immutable_history BEFORE UPDATE OR DELETE OR TRUNCATE "
            f"ON {table} FOR EACH STATEMENT EXECUTE FUNCTION reject_task_mutation()"
        )


def downgrade() -> None:
    """Downgrade schema."""

    op.drop_index("job_decisions", table_name="task_decisions")
    op.drop_table("task_decisions")
    op.drop_index(
        "one_open_task",
        table_name="task_approval_states",
        postgresql_where=sa.text("state IN ('pending','approved')"),
    )
    op.drop_table("task_approval_states")
    op.drop_table("task_revisions")
    op.execute("DROP FUNCTION reject_task_mutation()")
