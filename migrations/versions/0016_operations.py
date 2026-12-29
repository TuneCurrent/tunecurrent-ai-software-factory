from alembic import op

from factory.models.operations import alerts, reports

revision = "0016"
down_revision = "0015"


def upgrade() -> None:
    for t in (alerts, reports):
        t.create(op.get_bind())


def downgrade() -> None:
    raise RuntimeError("Preserve incident and measurement history")
