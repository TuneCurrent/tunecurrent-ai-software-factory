"""patch_proposals

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-26 13:25:49.553757

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "patch_proposals",
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("revision_id", sa.Uuid(), nullable=False),
        sa.Column("digest", sa.String(length=64), nullable=False),
        sa.Column("base_sha", sa.String(length=40), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("proposal_digest", sa.String(length=64), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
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
        sa.CheckConstraint(
            "octet_length(content) BETWEEN 1 AND 98304 AND "
            "proposal_digest = encode(sha256(convert_to(content,'UTF8')),'hex')",
            name="patch_integrity",
        ),
        sa.ForeignKeyConstraint(
            ["job_id", "revision_id", "digest"],
            ["task_revisions.job_id", "task_revisions.id", "task_revisions.digest"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "patches_by_revision",
        "patch_proposals",
        ["job_id", "revision_id", "created_at"],
        unique=False,
    )
    op.execute("""
        CREATE FUNCTION check_patch_task() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF NOT EXISTS (
            SELECT FROM task_revisions t JOIN task_approval_states a ON a.revision_id=t.id
            WHERE t.id=NEW.revision_id AND t.job_id=NEW.job_id AND t.digest=NEW.digest
              AND t.number::text=NEW.content::jsonb ->> 'revision_number'
              AND t.canonical::jsonb ->> 'repository'=NEW.content::jsonb ->> 'repository'
              AND t.canonical::jsonb ->> 'base_sha'=NEW.base_sha
              AND t.canonical::jsonb -> 'operations' ? 'propose_patch'
              AND t.canonical::jsonb -> 'operations' ? 'read_code'
              AND a.state IN ('pending','approved')
              AND NOT EXISTS (SELECT FROM task_revisions n
                              WHERE n.job_id=t.job_id AND n.number>t.number)
          ) THEN
            RAISE EXCEPTION 'Patch binding mismatch' USING ERRCODE = '23514';
          END IF;
          RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER verify_patch BEFORE INSERT ON patch_proposals
        FOR EACH ROW EXECUTE FUNCTION check_patch_task()
    """)
    op.execute("""
        CREATE TRIGGER immutable_patch BEFORE UPDATE OR DELETE OR TRUNCATE ON patch_proposals
        FOR EACH STATEMENT EXECUTE FUNCTION reject_task_mutation()
    """)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("patches_by_revision", table_name="patch_proposals")
    op.drop_table("patch_proposals")
    op.execute("DROP FUNCTION check_patch_task()")
