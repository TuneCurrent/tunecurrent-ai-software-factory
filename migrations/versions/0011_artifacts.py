from alembic import op

from factory.models.artifacts import exports, objects, refs

revision = "0011"
down_revision = "0010"


def upgrade() -> None:
    for table in (exports, objects, refs):
        table.create(op.get_bind())


def downgrade() -> None:
    raise RuntimeError("Preserve evidence")
