"""implementation_plans

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-25 13:22:46.256900

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""

    op.create_table(
        "implementation_plans",
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("revision_id", sa.Uuid(), nullable=False),
        sa.Column("digest", sa.String(length=64), nullable=False),
        sa.Column("base_sha", sa.String(length=40), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("review_status", sa.String(length=24), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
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
        sa.CheckConstraint(
            "octet_length(content) BETWEEN 1 AND 24576 AND base_sha ~ '^[0-9a-f]{40}$'",
            name="plan_bounds",
        ),
        sa.CheckConstraint(
            "review_status IN ('proposed','accepted_for_review','rejected')", name="plan_review"
        ),
        sa.ForeignKeyConstraint(
            ["job_id", "revision_id", "digest"],
            ["task_revisions.job_id", "task_revisions.id", "task_revisions.digest"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "plans_by_revision",
        "implementation_plans",
        ["job_id", "revision_id", "created_at"],
        unique=False,
    )

    op.execute("""
        CREATE FUNCTION check_plan_task() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF NOT EXISTS (
            SELECT FROM task_revisions t
            WHERE t.id = NEW.revision_id AND t.job_id = NEW.job_id AND t.digest = NEW.digest
              AND t.number::text = NEW.content::jsonb ->> 'revision_number'
              AND t.canonical::jsonb ->> 'repository' = NEW.content::jsonb ->> 'repository'
              AND t.canonical::jsonb ->> 'base_sha' = NEW.base_sha
          ) THEN
            RAISE EXCEPTION 'Plan binding mismatch' USING ERRCODE = '23514';
          END IF;
          RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER verify_plan BEFORE INSERT ON implementation_plans
        FOR EACH ROW EXECUTE FUNCTION check_plan_task()
    """)
    op.execute("""
        CREATE TRIGGER immutable_plan BEFORE DELETE OR TRUNCATE OR UPDATE OF
        id, job_id, revision_id, digest, base_sha, content, created_at ON implementation_plans
        FOR EACH STATEMENT EXECUTE FUNCTION reject_task_mutation()
    """)


def downgrade() -> None:
    """Downgrade schema."""

    op.drop_index("plans_by_revision", table_name="implementation_plans")
    op.drop_table("implementation_plans")
    op.execute("DROP FUNCTION check_plan_task()")
