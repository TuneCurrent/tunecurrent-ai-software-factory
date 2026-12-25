"""Only the dedicated tmpfs service is eligible. Each case migrates a new schema."""

import asyncio
import os
from collections.abc import Awaitable, Callable
from uuid import UUID, uuid4

import httpx
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from factory.api.main import app
from factory.config.settings import Settings
from factory.database import engine_for
from factory.jobs import Jobs
from factory.models.jobs import Event, Run, State

pytestmark = pytest.mark.skipif(os.getenv("FACTORY_INTEGRATION") != "1", reason="Run make db-test")
type Case = Callable[[httpx.AsyncClient, AsyncEngine], Awaitable[None]]


def migrate(connection: Connection) -> None:
    cfg = Config("alembic.ini")
    cfg.attributes["connection"] = connection
    command.upgrade(cfg, "0001")  # Keep the original Day 6 schema fixture.


async def create(client: httpx.AsyncClient) -> str:
    response = await client.post(
        "/api/jobs", json={"title": "Fixture", "description": "Check lifecycle"}
    )
    assert response.status_code == 201 and response.json()["status"] == "queued"
    return str(response.json()["id"])


async def listing(client: httpx.AsyncClient, engine: AsyncEngine) -> None:
    first = await create(client)
    second = await create(client)
    await engine.dispose()
    assert (await client.get(f"/api/jobs/{first}")).json()["id"] == first
    for offset, expected in enumerate([second, first]):
        page = await client.get(f"/api/jobs?limit=1&offset={offset}")
        assert [j["id"] for j in page.json()] == [expected]
    assert (await client.get(f"/api/jobs/{uuid4()}")).status_code == 404
    assert (
        await client.post(f"/api/runs/{uuid4()}/transitions", json={"status": "running"})
    ).status_code == 404


async def history(client: httpx.AsyncClient, engine: AsyncEngine) -> None:
    path = "/api/jobs/" + await create(client)
    for number, final in enumerate(["failed", "cancelled", "completed"], 1):
        attempt = await client.post(path + "/runs")
        assert attempt.status_code == 201 and attempt.json()["attempt_number"] == number
        target = "/api/runs/" + attempt.json()["id"] + "/transitions"
        assert (await client.post(target, json={"status": "completed"})).status_code == 409
        if final != "cancelled":
            started = await client.post(target, json={"status": "running"})
            assert started.json()["started_at"]
        payload = {"status": final}
        if final == "failed":
            payload["error_code"] = "TEST_FAILED"
        assert (await client.post(target, json=payload)).json()["finished_at"]
        assert (await client.get(path)).json()["status"] == final
    assert (await client.post(path + "/runs")).status_code == 409
    runs = (await client.get(path + "/runs")).json()
    assert [r["status"] for r in runs] == ["failed", "cancelled", "completed"]
    assert runs[0]["error_code"] == "TEST_FAILED"
    events = (await client.get(path + "/events")).json()
    assert [e["new_status"] for e in events] == [
        "queued",
        "queued",
        "running",
        "failed",
        "queued",
        "cancelled",
        "queued",
        "running",
        "completed",
    ]
    assert events[3]["run_id"] == runs[0]["id"] and events[3]["previous_status"] == "running"


async def conflict(client: httpx.AsyncClient, engine: AsyncEngine) -> None:
    path = "/api/jobs/" + await create(client)
    results = await asyncio.gather(client.post(path + "/runs"), client.post(path + "/runs"))
    assert sorted(r.status_code for r in results) == [201, 409]
    run = next(r.json() for r in results if r.status_code == 201)
    url = "/api/runs/" + run["id"] + "/transitions"
    await client.post(url, json={"status": "running"})
    outcomes = await asyncio.gather(
        *(client.post(url, json={"status": s}) for s in ("completed", "failed"))
    )
    assert sorted(r.status_code for r in outcomes) == [200, 409]
    winner = next(r.json()["status"] for r in outcomes if r.status_code == 200)
    events = (await client.get(path + "/events")).json()
    assert len(events) == 4 and events[-1]["new_status"] == winner
    assert (await client.get(path)).json()["status"] == winner


async def constraints(client: httpx.AsyncClient, engine: AsyncEngine) -> None:
    job_id = UUID(await create(client))
    await client.post(f"/api/jobs/{job_id}/runs")
    for parent, number in [(job_id, 1), (job_id, 0), (uuid4(), 2)]:
        with pytest.raises(IntegrityError):
            async with AsyncSession(engine) as db, db.begin():
                db.add(Run(job_id=parent, attempt_number=number, status=State.failed))


async def rollback(client: httpx.AsyncClient, engine: AsyncEngine) -> None:
    path = "/api/jobs/" + await create(client)
    run = (await client.post(path + "/runs")).json()
    with pytest.raises(IntegrityError):
        async with AsyncSession(engine) as db, db.begin():
            await Jobs(db).transition(UUID(run["id"]), State.running)
            db.add(Event(job_id=uuid4(), event_type="transitioned"))
    assert (await client.get(path)).json()["status"] == "queued"
    assert (await client.get(path + "/runs")).json()[0]["started_at"] is None
    async with AsyncSession(engine) as db:
        assert await db.scalar(select(func.count()).select_from(Event)) == 2


async def cancellation(client: httpx.AsyncClient, engine: AsyncEngine) -> None:
    path = "/api/jobs/" + await create(client)
    run = (await client.post(path + "/runs")).json()
    written = asyncio.Event()

    async def worker() -> None:
        async with AsyncSession(engine) as db, db.begin():
            await Jobs(db).transition(UUID(run["id"]), State.running)
            written.set()
            await asyncio.Event().wait()

    task = asyncio.create_task(worker())
    await asyncio.wait_for(written.wait(), timeout=5)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert len((await client.get(path + "/events")).json()) == 2
    url = "/api/runs/" + run["id"] + "/transitions"
    assert (await client.post(url, json={"status": "running"})).status_code == 200


@pytest.mark.parametrize("case", [listing, history, conflict, constraints, rollback, cancellation])
def test_postgres(case: Case, monkeypatch: pytest.MonkeyPatch) -> None:
    async def run() -> None:
        password = Settings().test_password
        assert password
        cfg = Settings(
            postgres_host="127.0.0.1",
            postgres_port=55437,
            postgres_db="factory_test",
            postgres_user="factory",
            postgres_password=password,
        )
        schema = "test_" + uuid4().hex
        engine = engine_for(cfg, schema=schema)
        monkeypatch.setattr(app.state, "engine", engine, raising=False)
        try:
            async with engine.begin() as conn:
                assert await conn.scalar(text("SELECT current_database()")) == "factory_test"
                await conn.execute(text(f"CREATE SCHEMA {schema}"))
                await conn.run_sync(migrate)
                assert await conn.scalar(text("SELECT version_num FROM alembic_version")) == "0001"
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://localhost"
            ) as client:
                await case(client, engine)
        finally:
            await engine.dispose()

    asyncio.run(run())
