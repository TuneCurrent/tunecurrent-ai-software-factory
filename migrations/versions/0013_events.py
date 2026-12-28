from alembic import op

from factory.models.events import candidates, deliveries, inbox, outbox

revision = "0013"
down_revision = "0012"


def upgrade() -> None:
    for t in (
        inbox,
        deliveries,
        outbox,
        candidates,
    ):
        t.create(op.get_bind())


def downgrade() -> None:
    raise RuntimeError("Preserve evidence")
