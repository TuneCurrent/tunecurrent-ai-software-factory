from alembic import op

from factory.models.publications import publications

revision = "0014"
down_revision = "0013"


def upgrade() -> None:
    publications.create(op.get_bind())


def downgrade() -> None:
    raise RuntimeError("Preserve publication decisions")
