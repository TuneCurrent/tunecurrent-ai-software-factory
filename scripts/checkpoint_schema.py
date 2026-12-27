"""Read-only verification of the isolated 3.3.0 layout outside Alembic's public scope."""

import asyncio

from sqlalchemy import text

from factory.config.settings import Settings
from factory.database import engine_for

KEY = "thread_id checkpoint_ns checkpoint_id "
EXPECTED = {
    "checkpoint_migrations": "v",
    "checkpoints": KEY + "parent_checkpoint_id type checkpoint metadata",
    "checkpoint_blobs": "thread_id checkpoint_ns channel version type blob",
    "checkpoint_writes": KEY + "task_id idx channel type blob task_path",
}


async def check() -> None:
    engine = engine_for(Settings())
    try:
        async with engine.connect() as conn:
            rows = await conn.execute(
                text("""SELECT table_name,string_agg(column_name,' ' ORDER BY ordinal_position)
     FROM information_schema.columns WHERE table_schema='factory_graph_v1' GROUP BY table_name""")
            )
            if dict(rows.tuples().all()) != EXPECTED:
                raise ValueError
            versions = await conn.scalars(
                text("SELECT v FROM factory_graph_v1.checkpoint_migrations ORDER BY v")
            )
            if list(versions) != list(range(10)):
                raise ValueError
    finally:
        await engine.dispose()
    print("Checkpoint tables and migration versions verified")


if __name__ == "__main__":
    try:
        asyncio.run(check())
    except Exception:
        raise SystemExit("Checkpoint schema unavailable or incompatible") from None
