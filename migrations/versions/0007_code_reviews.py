"""Immutable advisory evidence."""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "code_reviews",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("clock_timestamp()"),
        ),
        sa.Column("job_id", sa.Uuid, nullable=False),
        sa.Column("revision_id", sa.Uuid, nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("proposal_id", sa.Uuid, sa.ForeignKey("patch_proposals.id"), nullable=False),
        sa.Column("content", sa.Text, nullable=False),
        sa.Column("checksum", sa.String(64), nullable=False),
        sa.ForeignKeyConstraint(
            ["job_id", "revision_id", "digest"],
            ["task_revisions.job_id", "task_revisions.id", "task_revisions.digest"],
        ),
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

    op.create_index("review_history", "code_reviews", ["proposal_id", "created_at"])
    op.execute("""CREATE FUNCTION check_review_binding() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF NOT EXISTS (SELECT FROM patch_proposals p JOIN task_revisions r ON r.id=p.revision_id
         JOIN task_approval_states a ON a.revision_id=r.id
         WHERE p.id=NEW.proposal_id AND p.job_id=NEW.job_id AND p.revision_id=NEW.revision_id
       AND p.digest=NEW.digest AND p.proposal_digest=NEW.content::jsonb#>>'{facts,proposal_digest}'
         AND a.state IN ('pending','approved')
       AND NOT EXISTS (SELECT FROM task_revisions n WHERE n.job_id=p.job_id AND n.number>r.number))
      THEN RAISE EXCEPTION 'invalid review binding' USING ERRCODE='23514'; END IF;
      RETURN NEW;
    END $$""")
    op.execute("""CREATE TRIGGER review_binding BEFORE INSERT ON code_reviews
        FOR EACH ROW EXECUTE FUNCTION check_review_binding()""")
    op.execute("""CREATE TRIGGER immutable_review BEFORE UPDATE OR DELETE OR TRUNCATE
        ON code_reviews FOR EACH STATEMENT EXECUTE FUNCTION reject_task_mutation()""")


def downgrade() -> None:
    raise RuntimeError("Preserve immutable review evidence")
