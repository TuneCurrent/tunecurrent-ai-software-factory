import asyncio
import os
from collections.abc import Awaitable, Callable
from uuid import UUID, uuid4

import httpx
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from factory.api.main import app
from factory.config.settings import Settings
from factory.contracts import Decision, Submission
from factory.database import engine_for
from factory.jobs import Jobs
from factory.retrieval.source import Revision, chunk
from factory.retrieval.store import index, search
from factory.tasks import Tasks
from scripts.retrieval_demo import vector

pytestmark = pytest.mark.skipif(os.getenv("FACTORY_INTEGRATION") != "1", reason="Run make db-test")
type Case = Callable[[httpx.AsyncClient, AsyncEngine, str], Awaitable[None]]


def migrate(conn: Connection, version: str) -> None:
    cfg = Config("alembic.ini")
    cfg.attributes["connection"] = conn
    command.upgrade(cfg, version)
    if version == "head":
        command.check(cfg)


def submission(job: str, n: int = 0, title: str = "Review") -> dict[str, object]:
    return {
        "expected_revision": n,
        "specification": dict(
            job_id=job,
            objective=title,
            acceptance_criteria=["Verify"],
            repository="example/api",
            base_sha="a" * 40,
            paths=["app.py"],
            operations=["read_code"],
            verification=["lint"],
            resources=dict(duration_seconds=120, memory_mib=256, output_bytes=1000, file_changes=0),
        ),
    }


def vote(revision: httpx.Response, decision: str = "approved") -> dict[str, object]:
    data = revision.json()
    return dict(
        expected_revision=data["number"],
        revision_id=data["id"],
        digest=data["digest"],
        actor_label="ExampleReviewer",
        decision=decision,
    )


async def lifecycle(client: httpx.AsyncClient, engine: AsyncEngine, job: str) -> None:
    revisions = f"/api/jobs/{job}/task-revisions"
    approvals = f"/api/jobs/{job}/approvals"
    first = await client.post(revisions, json=submission(job))
    assert first.status_code == 201 and first.json()["state"] == "pending"
    assert (await client.get(revisions + "/1")).json() == first.json()
    assert (await client.post(revisions, json=submission(job, 1))).status_code == 409
    decision = await client.post(approvals, json=vote(first))
    assert decision.status_code == 201 and decision.json()["verified_principal"] is None
    assert decision.json()["execution_not_authorized"]
    assert (await client.post(approvals, json=vote(first))).status_code == 409
    second = await client.post(revisions, json=submission(job, 1, "Updated"))
    assert second.status_code == 201
    assert (await client.post(approvals, json=vote(first))).status_code == 409
    assert (await client.get(revisions + "/1")).json()["state"] == "superseded"
    assert (await client.get(revisions + "?limit=1")).json() == [second.json()]
    assert (await client.post(approvals, json=vote(second, "rejected"))).status_code == 201
    assert (await client.post(approvals, json=vote(second))).status_code == 409
    third = await client.post(revisions, json=submission(job, 2, "Third"))
    assert (await client.post(approvals, json=vote(third))).status_code == 201
    assert (await client.post(approvals, json=vote(third, "revoked"))).status_code == 201
    assert (await client.post(approvals, json=vote(third))).status_code == 409
    await engine.dispose()
    history = (await client.get(approvals)).json()
    assert [r["state"] for r in history] == [
        "pending",
        "approved",
        "superseded",
        "pending",
        "rejected",
        "pending",
        "approved",
        "revoked",
    ]
    assert history[1]["actor_label"] == "ExampleReviewer"
    assert (await client.get(f"/api/jobs/{job}")).json()["status"] == "queued"


async def concurrent(client: httpx.AsyncClient, engine: AsyncEngine, job: str) -> None:
    path = f"/api/jobs/{job}/task-revisions"
    approvals = f"/api/jobs/{job}/approvals"
    for n in range(2):
        results = await asyncio.gather(
            *(client.post(path, json=submission(job, n, f"Edit {n} {i}")) for i in range(2))
        )
        assert sorted(r.status_code for r in results) == [201, 409]
        revision = next(r for r in results if r.status_code == 201)
        assert revision.json()["number"] == n + 1
    outcomes = await asyncio.gather(
        *(client.post(approvals, json=vote(revision, d)) for d in ("approved", "rejected"))
    )
    assert sorted(r.status_code for r in outcomes) == [201, 409]
    assert len((await client.get(approvals)).json()) == 4


async def isolation(client: httpx.AsyncClient, engine: AsyncEngine, job: str) -> None:
    other = (
        await client.post("/api/jobs", json={"title": "Other", "description": "Example"})
    ).json()["id"]
    path = f"/api/jobs/{job}/task-revisions"
    approvals = f"/api/jobs/{job}/approvals"
    assert (await client.post(path, json=submission(other))).status_code == 409
    assert (await client.post(path, content=b"x" * 65537)).status_code == 413
    assert (await client.post(path, json={"token": "private"})).json() == {
        "detail": "Invalid task request"
    }
    assert (await client.get(path + "/1")).status_code == 404
    assert (await client.get(f"/api/jobs/{uuid4()}/approvals")).status_code == 404
    first = await client.post(path, json=submission(job))
    second = await client.post(f"/api/jobs/{other}/task-revisions", json=submission(other))
    for patch in (
        vote(second),
        {"digest": "0" * 64},
        {"revision_id": second.json()["id"]},
        {"expected_revision": 2},
    ):
        assert (await client.post(approvals, json={**vote(first), **patch})).status_code == 409
    assert len((await client.get(approvals)).json()) == 1


async def immutable(client: httpx.AsyncClient, engine: AsyncEngine, job: str) -> None:
    path = f"/api/jobs/{job}/task-revisions"
    approvals = f"/api/jobs/{job}/approvals"
    first = await client.post(path, json=submission(job))
    for sql in (
        "UPDATE task_revisions SET canonical='{}'",
        "DELETE FROM task_decisions",
        "UPDATE task_decisions SET actor_label='fake'",
        "DELETE FROM task_revisions",
    ):
        with pytest.raises(IntegrityError):
            async with engine.begin() as conn:
                await conn.execute(text(sql))
    with pytest.raises(RuntimeError, match="abort"):
        async with AsyncSession(engine) as db, db.begin():
            await Tasks(db).decide(UUID(job), Decision.model_validate(vote(first)))
            await Tasks(db).submit(UUID(job), Submission.model_validate(submission(job, 1, "Next")))
            raise RuntimeError("abort")
    assert (await client.get(path)).json() == [first.json()]
    assert len((await client.get(approvals)).json()) == 1


@pytest.mark.parametrize("case", [lifecycle, concurrent, isolation, immutable])
def test_tasks(case: Case, monkeypatch: pytest.MonkeyPatch) -> None:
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
        admin = engine_for(cfg)
        name = "task_" + uuid4().hex
        try:
            async with admin.connect() as conn:
                await conn.execution_options(isolation_level="AUTOCOMMIT")
                assert await conn.scalar(text("SELECT current_database()")) == "factory_test"
                await conn.execute(text(f"CREATE DATABASE {name}"))
        finally:
            await admin.dispose()
        engine = engine_for(cfg.model_copy(update={"postgres_db": name}))
        monkeypatch.setattr(app.state, "engine", engine, raising=False)
        try:
            async with engine.begin() as conn:
                await conn.run_sync(migrate, "0002")
            source = Revision("example/api", "a" * 40)
            async with AsyncSession(engine, expire_on_commit=False) as db:
                async with db.begin():
                    job = await Jobs(db).create("Fixture", "History", "example/api")
                    attempt = await Jobs(db).create_run(job.id)
                await index(db, source, [(chunk("app.py", b"sample")[0], vector(1, 0))])
            async with engine.begin() as conn:
                await conn.run_sync(migrate, "head")
                assert await conn.scalar(text("SELECT version_num FROM alembic_version")) == "0003"
            async with AsyncSession(engine) as db:
                assert (await Jobs(db).runs(job.id, 10, 0))[0].id == attempt.id
                assert len(await Jobs(db).events(job.id, 10, 0)) == 2
                assert (await search(db, source, vector(1, 0)))[0].text == "sample"
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://localhost"
            ) as client:
                await case(client, engine, str(job.id))
        finally:
            await engine.dispose()

    asyncio.run(run())
