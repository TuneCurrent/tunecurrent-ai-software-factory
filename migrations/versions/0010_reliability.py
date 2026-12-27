"""Retain cancellations and publication failure evidence."""

from alembic import op

from factory.models.reliability import cancel, failures

revision = "0010"
down_revision = "0009"


def upgrade() -> None:
    for table in (cancel, failures):
        table.create(op.get_bind())


def downgrade() -> None:
    raise RuntimeError("Preserve reliability evidence")
