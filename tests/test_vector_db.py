"""Only the isolated PostgreSQL test service. Temporary databases vanish on stop."""

import asyncio
import os
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from factory.config.settings import Settings
from factory.database import engine_for
from factory.jobs import Jobs
from factory.models.jobs import State
from factory.models.sources import SourceChunk
from factory.retrieval.embedding import MODEL, Embedding
from factory.retrieval.source import Revision, chunk
from factory.retrieval.store import index, search
from scripts.retrieval_demo import vector

pytestmark = pytest.mark.skipif(os.getenv("FACTORY_INTEGRATION") != "1", reason="Run make db-test")


def migrate(conn: Connection, version: str) -> None:
    cfg = Config("alembic.ini")
    cfg.attributes["connection"] = conn
    command.upgrade(cfg, version)
    if version == "head":
        command.check(cfg)


async def exercise(db: AsyncSession) -> None:
    a = Revision("sample/alpha", "a" * 40)
    b = Revision("sample/beta", a.sha)
    old = Revision(a.repository, "b" * 40)
    x = vector(1, 0)
    y = vector(0, 1)
    first, second = chunk("readme.md", b"first\nsecond", size=6, overlap=0)
    batch = [(first, y), (second, vector(1, 1))]
    await index(db, a, batch)
    await index(db, a, batch)
    for other in (b, old):
        await index(db, other, [(chunk(first.path, b"other")[0], x)])
    async with db.begin():
        assert await db.scalar(select(func.count()).select_from(SourceChunk)) == 4
        matches = await search(db, a, x)
        assert [m.text for m in matches] == ["second", "first\n"]
        assert matches[0].distance == pytest.approx(1 - 2**-0.5)
        assert matches[1].distance == 1
        hit = matches[0]
        assert (hit.source, hit.path, hit.start, hit.end, hit.digest) == (
            a,
            second.path,
            2,
            2,
            second.digest,
        )
        assert await search(db, a, x, 1) == [hit]
        for other in (b, old):
            assert (await search(db, other, x))[0].text == "other"
        with pytest.raises(ValueError):
            await search(db, a, Embedding(MODEL, x.values))
        with pytest.raises(ValueError):
            await search(db, a, x, 21)
    with pytest.raises(ValueError):
        await index(
            db, a, [(chunk("extra.md", b"extra")[0], x), (first, Embedding(MODEL, x.values))]
        )
    with pytest.raises(ValueError):
        await index(db, a, [(chunk(first.path, b"changed")[0], x)])
    async with db.begin():
        assert await db.scalar(select(func.count()).select_from(SourceChunk)) == 4
    for sql in (
        "UPDATE source_chunks SET start_line=0",
        "UPDATE source_revisions SET dimension=1",
        "UPDATE source_chunks SET path='../escape.md'",
        "UPDATE source_chunks SET embedding=array_fill(0::real,ARRAY[384])::vector",
    ):
        with pytest.raises(IntegrityError):
            async with db.begin():
                await db.execute(text(sql))


@pytest.mark.parametrize("upgrade", [False, True])
def test_storage(upgrade: bool) -> None:
    async def run() -> None:
        password = Settings().test_password
        assert password
        settings = Settings(
            postgres_host="127.0.0.1",
            postgres_port=55437,
            postgres_user="factory",
            postgres_db="factory_test",
            postgres_password=password,
        )
        admin = engine_for(settings)
        name = "test_" + uuid4().hex
        try:
            async with admin.connect() as conn:
                await conn.execution_options(isolation_level="AUTOCOMMIT")
                assert await conn.scalar(text("SELECT current_database()")) == "factory_test"
                await conn.execute(text(f"CREATE DATABASE {name}"))
        finally:
            await admin.dispose()
        engine = engine_for(settings.model_copy(update={"postgres_db": name}))
        try:
            if upgrade:
                async with engine.begin() as conn:
                    await conn.run_sync(migrate, "0001")
                async with AsyncSession(engine, expire_on_commit=False) as db, db.begin():
                    service = Jobs(db)
                    job = await service.create("Preserve", "Fixture", None)
                    attempt = await service.create_run(job.id)
                    await service.transition(attempt.id, State.running)
            async with engine.begin() as conn:
                await conn.run_sync(migrate, "head")
                assert await conn.scalar(text("SELECT version_num FROM alembic_version")) == "0012"
                assert (
                    await conn.scalar(
                        text("SELECT extversion FROM pg_extension WHERE extname='vector'")
                    )
                    == "0.8.2"
                )
            async with AsyncSession(engine) as db:
                if upgrade:
                    async with db.begin():
                        assert (await Jobs(db).get(job.id)).status == State.running
                        assert (await Jobs(db).runs(job.id, 10, 0))[0].id == attempt.id
                        assert len(await Jobs(db).events(job.id, 10, 0)) == 3
                await exercise(db)
        finally:
            await engine.dispose()

    asyncio.run(run())
