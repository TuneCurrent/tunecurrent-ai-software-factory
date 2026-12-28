import asyncio
import os
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker
from test_events import raw, sign
from test_plans_db import isolated_engine, migrate

from factory.integrations.events import ingest, parse
from factory.integrations.github import REPO
from factory.integrations.storage import Conflict
from scripts.artifacts import export

pytestmark = pytest.mark.skipif(os.getenv("FACTORY_INTEGRATION") != "1", reason="isolated postgres")


def test_race() -> None:
    async def run() -> None:
        async with isolated_engine() as e:
            async with e.begin() as db:
                await db.run_sync(migrate, "head")
                await db.execute(
                    text("""insert into github_connection
    (id,repository,repo_id,account,actor,status,verified,sha,method)
    values(:i,:r,1,'sample',1,'connected',now(),'fixture','fine_grained_pat')"""),
                    dict(i=uuid4(), r=REPO),
                )
            d = uuid4()
            data = parse(raw, sign(raw), b"x" * 32, "issues", "")
            assert data
            results = await asyncio.gather(*(ingest(e, k, data) for k in [d, d, uuid4()]))
            assert len({r["event"] for r in results}) == 1
            with pytest.raises(HTTPException) as exc:
                await ingest(e, d, dict(data, digest="changed"))
            assert exc.value.status_code == 409
            async with e.connect() as conn:
                assert await conn.scalar(text("select count(*) from github_outbox")) == 1
                assert await conn.scalar(text("select count(*) from github_candidates")) == 0
                assert await conn.scalar(text("select duplicates from github_inbox")) == 2

    asyncio.run(run())


@pytest.mark.parametrize("mode", ["cancel", "stale", "timeout"])
def test_fence(mode: str, monkeypatch: pytest.MonkeyPatch) -> None:
    async def run() -> None:
        async with isolated_engine() as e:
            async with e.begin() as db:
                await db.run_sync(migrate, "head")
            s = async_sessionmaker(e)
            op = uuid4()
            c = Mock()
            if mode == "timeout":
                c.put_object.side_effect = TimeoutError
            else:
                import threading

                from scripts import artifacts

                def race() -> None:
                    from factory.config.settings import Settings
                    from factory.database import engine_for

                    async def separate() -> None:
                        cfg = Settings()
                        other = engine_for(
                            Settings(
                                postgres_port=55437,
                                postgres_db=str(e.url.database),
                                postgres_password=cfg.test_password,
                            )
                        )
                        try:
                            async with other.begin() as db:
                                query = "phase='cancelled'" if mode == "cancel" else "epoch=epoch+1"
                                await db.execute(text("update artifact_exports set " + query))
                        finally:
                            await other.dispose()

                    asyncio.run(separate())

                def put(**kwargs: object) -> None:
                    t = threading.Thread(target=race)
                    t.start()
                    t.join()

                c.put_object.side_effect = put
                monkeypatch.setattr(artifacts, "verify", lambda *_: True)
            with pytest.raises(Conflict):
                await export(s, c, op, True)
            async with e.connect() as conn:
                assert await conn.scalar(text("select count(*) from artifact_references")) == 0
                assert (
                    await conn.scalar(text("select phase from artifact_exports"))
                    == {"cancel": "cancelled", "stale": "uploading", "timeout": "retry"}[mode]
                )

    asyncio.run(run())
