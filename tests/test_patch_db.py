"""Disposable PostgreSQL only. Never send source to an inference server."""

import asyncio
import json
import os
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker
from test_plans_db import isolated_engine, migrate

from factory.config.settings import Settings
from factory.contracts import Submission
from factory.llm.client import OllamaClient, OllamaTimeout
from factory.models.patches import PatchRow
from factory.patching.models import PatchError
from factory.patching.service import Trace, _insert, decode, generate, review
from factory.patching.synthetic import FILE, ORIGINAL, fixture, specification
from factory.tasks import Tasks
from scripts.patch import display, mock, new_task

pytestmark = pytest.mark.skipif(os.getenv("FACTORY_INTEGRATION") != "1", reason="make db-test")


@pytest.mark.parametrize(
    "case",
    [
        "fresh",
        "upgrade",
        "immutable",
        "conflict",
        "race",
        "stale",
        "invalid",
        "timeout",
        "cancel",
        "concurrent",
        "rollback",
        "tamper",
        "foreign",
        "truncated",
    ],
)
def test_patch_db(tmp_path: Path, case: str) -> None:
    manager = fixture(tmp_path.resolve())
    grant = manager.policy.grants[0]

    async def run() -> None:
        async with isolated_engine() as engine:
            sessions = async_sessionmaker(engine, expire_on_commit=False)
            async with engine.begin() as conn:
                await conn.run_sync(migrate, "0004" if case == "upgrade" else "head")
            key = await new_task(sessions, manager)
            spec = specification(key.job_id, grant)
            if case == "upgrade":
                sql = text(
                    "SELECT md5(string_agg(to_jsonb(t)::text,',' ORDER BY id)) "
                    "FROM task_decisions t"
                )
                async with engine.begin() as conn:
                    before = await conn.scalar(sql)
                    await conn.run_sync(migrate, "head")
                    assert before and before == await conn.scalar(sql)

            async def supersede() -> None:
                async with sessions.begin() as writer:
                    replaced = spec.model_copy(update={"objective": "Changed revision"})
                    await Tasks(writer).submit(
                        key.job_id, Submission(expected_revision=1, specification=replaced)
                    )

            if case == "stale":
                await supersede()
            calls = 0

            async def reply(request: httpx.Request) -> httpx.Response:
                nonlocal calls
                calls += 1
                assert request.url.path == "/api/generate"
                payload = json.loads(request.content)
                assert payload["format"]["$defs"]["Edit"]["properties"]["path"]["enum"] == [FILE]
                if case == "race":
                    await supersede()
                if case == "timeout":
                    raise httpx.ReadTimeout("private")
                if case == "cancel":
                    raise asyncio.CancelledError
                if case in ("truncated", "invalid"):
                    body = mock(request).json()
                    body.update(response="{}", eval_count=13, eval_duration=1000000000)
                    if case == "truncated":
                        body["done_reason"] = "length"
                    return httpx.Response(200, json=body)
                return mock(request)

            uid = uuid4()
            trace = Trace()
            async with OllamaClient(Settings(), transport=httpx.MockTransport(reply)) as client:

                async def submit() -> object:
                    return await generate(
                        sessions, manager, key, uid, client, 256, Trace(), synthetic=True
                    )

                if case in ("race", "stale", "invalid", "truncated", "timeout", "cancel"):
                    expected = {"cancel": asyncio.CancelledError, "timeout": OllamaTimeout}.get(
                        case, PatchError
                    )
                    with pytest.raises(expected):
                        await generate(
                            sessions, manager, key, uid, client, 256, trace, synthetic=True
                        )
                    assert not trace.persisted and calls == int(case != "stale")
                    if case in ("invalid", "truncated"):
                        assert trace.metrics and trace.metrics.tokens_per_second == 13
                    async with sessions() as db:
                        assert await db.scalar(select(func.count()).select_from(PatchRow)) == 0
                    assert not list(manager.root.iterdir())
                    return
                if case == "concurrent":
                    results = await asyncio.gather(submit(), submit(), return_exceptions=True)
                    assert sum(isinstance(r, PatchError) for r in results) == 1
                    async with sessions() as db:
                        assert await db.scalar(select(func.count()).select_from(PatchRow)) == 1
                    return
                saved = await generate(
                    sessions, manager, key, uid, client, 256, trace, synthetic=True
                )
                assert trace.persisted and saved.origin == "mock" and saved.execution_not_authorized
                assert calls == 1
            assert (grant.source / FILE).read_bytes() == ORIGINAL and not list(
                manager.root.iterdir()
            )
            assert await review(sessions, manager, uid) == (saved, True)
            if case == "immutable":
                for stmt in (
                    "UPDATE patch_proposals SET content='{}'",
                    "DELETE FROM patch_proposals",
                    "TRUNCATE patch_proposals, bounded_jobs, code_reviews",
                ):
                    with pytest.raises(IntegrityError):
                        async with engine.begin() as conn:
                            await conn.execute(text(stmt))
            if case == "conflict":
                async with sessions.begin() as db:
                    await _insert(db, saved)
                with pytest.raises(PatchError, match="conflict"):
                    async with sessions.begin() as db:
                        await _insert(db, saved.model_copy(update={"snapshot_id": uuid4()}))
            if case == "foreign":
                with pytest.raises(IntegrityError):
                    async with sessions.begin() as db:
                        await _insert(
                            db,
                            saved.model_copy(
                                update={"proposal_id": uuid4(), "revision_id": uuid4()}
                            ),
                        )
            if case == "rollback":
                fresh = uuid4()
                with pytest.raises(RuntimeError):
                    async with sessions.begin() as db:
                        await _insert(db, saved.model_copy(update={"proposal_id": fresh}))
                        raise RuntimeError
                async with sessions() as db:
                    assert await db.get(PatchRow, fresh) is None
            if case == "tamper":
                async with sessions() as db:
                    record = await db.get(PatchRow, uid)
                    assert record
                    record.content = record.content.replace("price", "tampered")
                    with pytest.raises(PatchError, match="integrity"):
                        decode(record)
            if case == "fresh":
                await supersede()
                assert await review(sessions, manager, uid) == (saved, False)
                assert json.loads(display(saved, False, False))["task_status"] == "stale"

    asyncio.run(run())
