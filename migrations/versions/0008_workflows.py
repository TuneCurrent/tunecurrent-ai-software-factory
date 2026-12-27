"""Install the pinned 3.3.0 layout in one transaction on new empty tables."""

from alembic import op
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from factory.models.workflows import TABLES

revision = "0008"
down_revision = "0007"


def upgrade() -> None:
    conn = op.get_bind()
    for table in TABLES:
        table.create(conn)
    op.execute("CREATE SCHEMA factory_graph_v1")
    op.execute("SET LOCAL search_path = factory_graph_v1")
    if len(AsyncPostgresSaver.MIGRATIONS) != 10:
        raise RuntimeError("Unsupported checkpoint layout")
    for i, sql in enumerate(AsyncPostgresSaver.MIGRATIONS):
        conn.exec_driver_sql(sql.replace("INDEX CONCURRENTLY", "INDEX"))
        conn.exec_driver_sql(f"INSERT INTO checkpoint_migrations VALUES ({i})")
    op.execute("SET LOCAL search_path = public")


def downgrade() -> None:
    raise RuntimeError("Preserve durable workflow records")
