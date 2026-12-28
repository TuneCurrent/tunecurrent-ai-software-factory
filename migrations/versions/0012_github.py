from alembic import op

from factory.models.github import github

revision = "0012"
down_revision = "0011"


def upgrade() -> None:
    for t in (github,):
        t.create(op.get_bind())


def downgrade() -> None:
    raise RuntimeError("Preserve evidence")
