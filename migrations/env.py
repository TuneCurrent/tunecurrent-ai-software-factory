import asyncio

from alembic import context
from sqlalchemy import Connection

from factory.config.settings import Settings
from factory.database import engine_for
from factory.models import (  # noqa: F401
    artifacts,
    dispatch,  # noqa: F401
    events,
    github,
    operations,
    patches,
    plans,
    publications,
    releases,
    reliability,
    reviews,
    sources,
    tasks,
    test_jobs,
    workflows,
)
from factory.models.jobs import Base


def migrate(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


async def online() -> None:
    engine = engine_for(Settings())
    try:
        async with engine.connect() as connection:
            await connection.run_sync(migrate)
    finally:
        await engine.dispose()


if "connection" in context.config.attributes:
    migrate(context.config.attributes["connection"])
else:
    asyncio.run(online())
