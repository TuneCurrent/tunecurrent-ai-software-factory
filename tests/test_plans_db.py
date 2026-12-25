"""Migration and planner races use only isolated, temporary PostgreSQL databases."""

import asyncio
import json
import os
from uuid import uuid4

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
from factory.models.plans import Proposal
from factory.planning.models import Binding
from factory.planning.service import propose, review
from factory.planning.validate import PlanError
from factory.tasks import Tasks
from scripts.plan import synthetic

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


@pytest.mark.parametrize("case", ["saved", "stale", "race", "invalid"])
def test_planner(case: str) -> None:
    async def run() -> None:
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
        finally:
            await admin.dispose()
        engine = engine_for(cfg.model_copy(update={"postgres_db": name}))
        try:
            await exercise(engine, case)
        finally:
            await engine.dispose()

    asyncio.run(run())
