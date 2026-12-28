"""Real maintenance transport with isolated PostgreSQL and no external credentials."""

import asyncio
import os
import sys
from unittest.mock import patch
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine
from test_events import raw, sign
from test_plans_db import isolated_engine, migrate

from factory.config.settings import Settings
from factory.integrations.events import ingest, parse
from factory.integrations.github import REPO, Failure
from factory.workers.broker import app_for, connection
from scripts import events


def settings(name: str) -> Settings:
    assert name.startswith("plan_")
    return Settings(
        postgres_port=55437, postgres_db=name, postgres_password=Settings().test_password
    )


def worker(name: str, mode: str) -> None:
    cfg = settings(name)
    app = app_for(True)

    async def check(e: AsyncEngine) -> dict[str, int]:
        assert e.url.database == name
        if mode == "crash":
            os._exit(73)
        if mode == "revoked":
            raise Failure("authentication")
        return {"repo_id": 1}

    with (
        patch.object(events, "check", check),
        patch.object(events, "Settings", return_value=cfg),
        patch.object(events, "app_for", return_value=app),
    ):
        sys.argv = ["events", "worker"]
        events.main()


@pytest.mark.skipif(os.getenv("FACTORY_INTEGRATION") != "1", reason="disposable services")
@pytest.mark.parametrize("mode", ["loss", "crash", "revoked", "late_success", "late_failure"])
def test_recovery(mode: str) -> None:
    async def run() -> None:
        async with isolated_engine() as e:
            name = str(e.url.database)
            async with e.begin() as db:
                await db.run_sync(migrate, "head")
                await db.execute(
                    text("""insert into github_connection
    (id,repository,repo_id,account,actor,status,verified,sha,method)
    values(:i,:r,1,'sample',1,'connected',now(),'fixture','fine_grained_pat')"""),
                    dict(i=uuid4(), r=REPO),
                )
            data = parse(raw, sign(raw), b"x" * 32, "issues", "")
            assert data
            event = UUID((await ingest(e, uuid4(), data))["event"])
            app = app_for(True)
            broker = connection(True)
            assert broker.llen("factory.maintenance") == 0

            async def publish() -> None:
                with patch.object(events, "Settings", return_value=settings(name)):
                    await events.run(app)

            async def consume(scenario: str) -> None:
                proc = await asyncio.create_subprocess_exec(
                    sys.executable,
                    "-m",
                    "test_event_recovery",
                    name,
                    scenario,
                    env=dict(os.environ, PYTHONPATH=".:tests"),
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL,
                )
                try:
                    async with asyncio.timeout(25):
                        if scenario == "crash":
                            assert await proc.wait() == 73
                            return
                        while True:
                            assert proc.returncode is None
                            async with e.connect() as db:
                                if await db.scalar(text("select phase from github_outbox")) == (
                                    "done" if scenario == "ok" else "unavailable"
                                ):
                                    break
                            await asyncio.sleep(0.1)
                finally:
                    if proc.returncode is None:
                        proc.terminate()
                        try:
                            await asyncio.wait_for(proc.wait(), 6)
                        except TimeoutError:
                            proc.kill()
                            await proc.wait()

            await publish()
            if mode in ("loss", "late_success", "late_failure"):
                msg = broker.lindex("factory.maintenance", 0)
                assert msg and str(event).encode() in msg
                assert broker.lrem("factory.maintenance", 1, msg) == 1
            else:
                await consume(mode)

            async def reclaim() -> None:
                async with e.begin() as db:
                    assert await db.scalar(text("select count(*) from github_candidates")) == 0
                    await db.execute(text("update github_outbox set due=now()-interval '1 second'"))
                await publish()

            if mode.startswith("late"):

                async def delayed(engine: AsyncEngine) -> dict[str, int]:
                    await reclaim()
                    if mode == "late_failure":
                        raise Failure("authentication")
                    return {"repo_id": 1}

                with patch.object(events, "check", delayed):
                    await events.process(e, event, 1)
                async with e.connect() as db:
                    assert await db.scalar(text("select phase from github_outbox")) == "published"
            else:
                await reclaim()
            with patch.object(
                events, "check", side_effect=AssertionError("stale attempt")
            ) as stale:
                await events.process(e, event, 1)
                stale.assert_not_called()
            await consume("ok")
            await publish()
            async with e.connect() as db:
                assert await db.scalar(text("select attempt from github_outbox")) == 2
                assert (
                    await db.execute(text("select status from github_candidates"))
                ).scalar_one() == "pending_review"
            app.close()
            broker.close()

    asyncio.run(run())


if __name__ == "__main__":
    worker(sys.argv[1], sys.argv[2])
