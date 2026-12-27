"""Durable dispatch and global inference admission."""

from alembic import op

from factory.models.dispatch import TABLES

revision = "0009"
down_revision = "0008"


def upgrade() -> None:
    for table in TABLES:
        table.create(op.get_bind())


def downgrade() -> None:
    raise RuntimeError("Preserve delivery evidence")
