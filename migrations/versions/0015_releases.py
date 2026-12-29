from alembic import op

from factory.models.releases import approvals, events, operations, probes

revision = "0015"
down_revision = "0014"


def upgrade() -> None:
    for table in (approvals, events, operations, probes):
        table.create(op.get_bind())


def downgrade() -> None:
    raise RuntimeError("Preserve release decisions")
