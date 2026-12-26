"""Migration and planner races use only isolated, temporary PostgreSQL databases."""

import asyncio
import json
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path
from uuid import UUID, uuid4

import httpx
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from factory.config.settings import Settings
from factory.contracts import Decision, Submission
from factory.database import engine_for
from factory.jobs import Jobs
from factory.llm.client import OllamaClient
from factory.models.jobs import Job
from factory.models.plans import Proposal
from factory.planning.models import Binding
from factory.planning.service import propose, review
from factory.planning.validate import PlanError
from factory.repositories.workspace import TaskKey
from factory.sandbox.inputs import verified_input
from factory.sandbox.models import Policy
from factory.tasks import Tasks
from scripts.plan import synthetic
from scripts.repository_demo import fixture

pytestmark = pytest.mark.skipif(os.getenv("FACTORY_INTEGRATION") != "1", reason="Run make db-test")


def migrate(conn: Connection, version: str) -> None:
    cfg = Config("alembic.ini")
    cfg.attributes["connection"] = conn
    command.upgrade(cfg, version)
    if version == "head":
        command.check(cfg)


async def exercise(engine: AsyncEngine, case: str) -> None:
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as conn:
        await conn.run_sync(migrate, "0003")
    async with sessions.begin() as db:
        job = await Jobs(db).create("Synthetic", "Planner test", "example/parser")
        spec = synthetic()[1].model_copy(update={"job_id": job.id})
        revision, _ = await Tasks(db).submit(
            job.id, Submission(expected_revision=0, specification=spec)
        )
        key = Binding(
            plan_id=uuid4(),
            job_id=job.id,
            revision_id=revision.id,
            revision_number=1,
            task_digest=spec.digest(),
        )
        await Tasks(db).decide(
            job.id,
            Decision(
                expected_revision=1,
                revision_id=revision.id,
                digest=key.task_digest,
                actor_label="Fixture",
                decision="approved",
            ),
        )
        audit = [r.id for r in await Tasks(db).history(job.id, 10, 0)]
    async with engine.begin() as conn:
        await conn.run_sync(migrate, "head")

    async def supersede() -> None:
        async with sessions.begin() as db:
            await Tasks(db).submit(
                job.id,
                Submission(
                    expected_revision=1,
                    specification=spec.model_copy(update={"objective": "Updated"}),
                ),
            )

    calls = 0

    async def reply(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if case == "race":
            await supersede()
        raw = json.dumps(
            dict(
                summary="Assess existing behavior",
                assumptions=["Fixed base revision"],
                risks=["Regression"],
                requires_human_review=True,
                steps=[
                    dict(
                        id="S1",
                        operation="read_code",
                        intent="trace behavior",
                        paths=["parser.py"],
                        depends_on=[],
                        criteria=[1],
                        verification=["manual_review"],
                        sources=[],
                    )
                ],
            )
        )
        return httpx.Response(
            200,
            json=dict(
                model="qwen4:latest",
                done=True,
                done_reason="stop",
                response="{}" if case == "invalid" else raw,
            ),
        )

    async with OllamaClient(Settings(), transport=httpx.MockTransport(reply)) as client:
        if case == "stale":
            await supersede()
        if case == "saved":
            for patch in (
                {"revision_id": uuid4()},
                {"task_digest": "0" * 64},
                {"revision_number": 2},
            ):
                with pytest.raises(PlanError):
                    await propose(sessions, client, key.model_copy(update=patch), 256)
            assert calls == 0
            plan = await propose(sessions, client, key, 256)
            with pytest.raises(PlanError, match="Duplicate"):
                await propose(sessions, client, key, 256)
            assert calls == 1
            await engine.dispose()
            async with sessions.begin() as db:
                record = await review(db, key.plan_id)
                assert record.plan == plan and record.status == "proposed"
                assert plan.origin == "injected_transport" and plan.execution_not_authorized
                assert [r.id for r in await Tasks(db).history(job.id, 10, 0)] == audit
            for sql in (
                "UPDATE implementation_plans SET content='{}'",
                "DELETE FROM implementation_plans",
            ):
                with pytest.raises(IntegrityError):
                    async with engine.begin() as conn:
                        await conn.execute(text(sql))
            await supersede()
            async with sessions.begin() as db:
                assert (await review(db, key.plan_id)).status == "superseded"
        else:
            with pytest.raises(PlanError):
                await propose(sessions, client, key, 256)
            assert calls == (0 if case == "stale" else 1)
            async with sessions.begin() as db:
                assert await db.scalar(select(func.count()).select_from(Proposal)) == 0
                assert [r.id for r in await Tasks(db).history(job.id, 2, 0)] == audit


@asynccontextmanager
async def isolated_engine() -> AsyncIterator[AsyncEngine]:
    password = Settings().test_password
    assert password
    cfg = Settings(
        postgres_host="127.0.0.1",
        postgres_port=55437,
        postgres_user="factory",
        postgres_db="factory_test",
        postgres_password=password,
    )
    admin = engine_for(cfg)
    name = "plan_" + uuid4().hex
    try:
        async with admin.connect() as conn:
            await conn.execution_options(isolation_level="AUTOCOMMIT")
            assert await conn.scalar(text("SELECT current_database()")) == "factory_test"
            await conn.execute(text(f"CREATE DATABASE {name}"))
            engine = engine_for(cfg.model_copy(update={"postgres_db": name}))
            try:
                yield engine
            finally:
                await engine.dispose()
                # Drop only this invocation's UUID-named database on the same test connection.
                await conn.execute(text(f"DROP DATABASE {name}"))
    finally:
        await admin.dispose()


@pytest.mark.parametrize("case", ["saved", "stale", "race", "invalid"])
def test_planner(case: str) -> None:
    async def run() -> None:
        async with isolated_engine() as engine:
            await exercise(engine, case)

    asyncio.run(run())


def test_snapshot_current_revision(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    manager, _, template, grant = fixture(tmp_path.resolve())

    async def run() -> None:
        async with isolated_engine() as engine:
            async with engine.begin() as conn:
                await conn.run_sync(migrate, "head")
            sessions = async_sessionmaker(engine, expire_on_commit=False)
            async with sessions.begin() as db:
                job = await Jobs(db).create("Synthetic snapshot", "Read only", grant.repository)
                spec = template.model_copy(update={"job_id": job.id})
                row, state = await Tasks(db).submit(
                    job.id, Submission(expected_revision=0, specification=spec)
                )
                key = TaskKey(job.id, row.id, row.number, row.digest)
                history = [r.id for r in await Tasks(db).history(job.id, 10, 0)]
            paths = grant.paths[:2]
            async with manager.checkout(sessions, key, paths) as snap:
                assert snap.manifest.task == key and snap.manifest.execution_not_authorized
                assert snap.read(paths[0]) == b"historical\n"
                limit = Policy(memory_mib=96, output_bytes=1024)
                assert await verified_input(sessions, snap, key, limit)
                with pytest.raises(ValueError):
                    await verified_input(sessions, snap, replace(key, number=2), limit)
            async with sessions() as db:
                assert [r.id for r in await Tasks(db).history(job.id, 10, 0)] == history
            for bad in (
                replace(key, digest="0" * 64),
                replace(key, revision_id=uuid4()),
                replace(key, number=2),
            ):
                with pytest.raises(ValueError):
                    async with manager.checkout(sessions, bad, paths):
                        pytest.fail()
            original = Jobs.get

            async def race(self: Jobs, job_id: UUID, *, lock: bool = False) -> Job:
                if lock and list(manager.root.iterdir()):
                    monkeypatch.setattr(Jobs, "get", original)
                    async with sessions.begin() as other:
                        await Tasks(other).submit(
                            job.id,
                            Submission(
                                expected_revision=1,
                                specification=spec.model_copy(update={"objective": "New task"}),
                            ),
                        )
                return await original(self, job_id, lock=lock)

            monkeypatch.setattr(Jobs, "get", race)
            for _attempt in range(2):
                with pytest.raises(ValueError, match="Stale"):
                    async with manager.checkout(sessions, key, paths):
                        pytest.fail()
                assert not list(manager.root.iterdir())
            with manager._materialize(key, spec, paths) as old:
                with pytest.raises(ValueError, match="Stale"):
                    await verified_input(sessions, old, key, limit)

    asyncio.run(run())


@pytest.mark.parametrize("case", ["job", "revision", "number", "digest", "revoked", "race"])
def test_handoff_boundary(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str) -> None:
    manager, _, template, grant = fixture(tmp_path.resolve())

    async def run() -> None:
        async with isolated_engine() as engine:
            async with engine.begin() as conn:
                await conn.run_sync(migrate, "head")
            sessions = async_sessionmaker(engine, expire_on_commit=False)
            async with sessions.begin() as db:
                job = await Jobs(db).create("Synthetic", "Handoff", grant.repository)
                other = await Jobs(db).create("Other", "No revision", grant.repository)
                spec = template.model_copy(update={"job_id": job.id})
                row, _ = await Tasks(db).submit(
                    job.id, Submission(expected_revision=0, specification=spec)
                )
                key = TaskKey(job.id, row.id, row.number, row.digest)
                approval = Decision(
                    expected_revision=1,
                    revision_id=row.id,
                    digest=row.digest,
                    actor_label="Fixture",
                    decision="approved",
                )
                await Tasks(db).decide(job.id, approval)
            p = Policy(memory_mib=96, output_bytes=1024)
            async with manager.checkout(sessions, key, grant.paths[:2]) as snap:
                assert await verified_input(sessions, snap, key, p)
                assert snap.manifest.execution_not_authorized
                bad = {
                    "job": replace(key, job_id=other.id),
                    "revision": replace(key, revision_id=uuid4()),
                    "number": replace(key, number=2),
                    "digest": replace(key, digest="e" * 64),
                }.get(case, key)
                if case == "revoked":
                    async with sessions.begin() as writer:
                        await Tasks(writer).decide(
                            job.id, approval.model_copy(update={"decision": "revoked"})
                        )
                if case == "race":
                    original = Jobs.get

                    async def race(self: Jobs, job_id: UUID, *, lock: bool = False) -> Job:
                        assert lock
                        monkeypatch.setattr(Jobs, "get", original)
                        async with sessions.begin() as writer:
                            new = spec.model_copy(update={"objective": "Changed during handoff"})
                            await Tasks(writer).submit(
                                job.id, Submission(expected_revision=1, specification=new)
                            )
                        return await original(self, job_id, lock=lock)

                    monkeypatch.setattr(Jobs, "get", race)
                with pytest.raises(ValueError, match="Stale"):
                    await verified_input(sessions, snap, bad, p)

    asyncio.run(run())
