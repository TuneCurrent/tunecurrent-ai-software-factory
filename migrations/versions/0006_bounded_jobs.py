"""Reserve one operator permit and seal terminal evidence."""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "bounded_jobs",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("clock_timestamp()"),
        ),
        sa.Column("proposal", sa.Uuid, sa.ForeignKey("patch_proposals.id"), nullable=False),
        sa.Column("variant", sa.String, nullable=False),
        sa.Column("binding", sa.String, nullable=False),
        sa.Column("phase", sa.String, nullable=False),
        sa.Column("permit_id", sa.Uuid, unique=True),
        sa.Column("reserved_at", sa.DateTime(timezone=True)),
        sa.Column("permit", sa.String),
        sa.Column("evidence", sa.String),
        sa.Column("checksum", sa.String),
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
    )
    op.execute("""CREATE UNIQUE INDEX one_active_execution ON bounded_jobs ((1))
        WHERE phase NOT IN ('pending','done')""")
    op.execute("""CREATE FUNCTION guard_bounded() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF TG_OP='INSERT' AND NEW.phase='pending' THEN RETURN NEW; END IF;
      IF TG_OP='UPDATE' AND
        (OLD.id,OLD.created_at,OLD.proposal,OLD.variant,OLD.binding)
        IS NOT DISTINCT FROM (NEW.id,NEW.created_at,NEW.proposal,NEW.variant,NEW.binding)
        AND ((OLD.phase='pending' AND (NEW.phase='preparing' OR
              (NEW.phase='done' AND NEW.permit_id IS NULL)))
          OR ((OLD.permit_id,OLD.permit,OLD.reserved_at) IS NOT DISTINCT FROM
               (NEW.permit_id,NEW.permit,NEW.reserved_at)
            AND ((OLD.phase='preparing' AND NEW.phase IN ('running','cancelling'))
              OR (OLD.phase='running' AND NEW.phase='cancelling')
              OR (OLD.phase IN ('running','preparing','cancelling')
                  AND NEW.phase IN ('done','uncertain'))))) THEN RETURN NEW;
      END IF;
      RAISE EXCEPTION 'invalid bounded job transition' USING ERRCODE='23514';
    END $$""")
    op.execute("""CREATE TRIGGER bounded_guard BEFORE INSERT OR UPDATE OR DELETE
        ON bounded_jobs FOR EACH ROW EXECUTE FUNCTION guard_bounded()""")
    op.execute("""CREATE TRIGGER bounded_clear BEFORE TRUNCATE ON bounded_jobs
        FOR EACH STATEMENT EXECUTE FUNCTION guard_bounded()""")


def downgrade() -> None:
    raise RuntimeError("Preserve execution evidence")
