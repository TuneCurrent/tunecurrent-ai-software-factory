"""Review persistence and API contracts use isolated PostgreSQL and injected HTTP."""

import asyncio
import os
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker
from test_plans_db import isolated_engine, migrate

from factory.api.main import app
from factory.config.settings import Settings
from factory.contracts import Submission
from factory.llm.client import OllamaClient, OllamaTimeout
from factory.models.reviews import CodeReview
from factory.patching.service import Trace
from factory.patching.service import generate as patch
from factory.patching.synthetic import fixture, specification
from factory.reviewing.evidence import Integrity
from factory.reviewing.service import decode, generate, inspect, save
from factory.tasks import Tasks
from scripts.patch import mock as mock_patch
from scripts.patch import new_task
from scripts.review import mock

pytestmark = pytest.mark.skipif(os.getenv("FACTORY_INTEGRATION") != "1", reason="make db-test")


@pytest.mark.parametrize(
    "case",
    [
        "upgrade",
        "fresh",
        "immutable",
        "conflict",
        "rollback",
        "foreign",
        "stale",
        "race",
        "invalid",
        "timeout",
        "cancel",
        "tamper",
        "api",
    ],
)
def test_review(tmp_path: Path, case: str, monkeypatch: pytest.MonkeyPatch) -> None:
    m = fixture(tmp_path.resolve())
    uid, rid = uuid4(), uuid4()

    async def scenario() -> None:
        async with isolated_engine() as engine:
            s = async_sessionmaker(engine, expire_on_commit=False)
            async with engine.begin() as conn:
                await conn.run_sync(migrate, "0006" if case == "upgrade" else "head")
            key = await new_task(s, m)
            async with OllamaClient(
                Settings(), transport=httpx.MockTransport(mock_patch)
            ) as client:
                p = await patch(s, m, key, uid, client, 256, Trace(), synthetic=True)
            if case == "upgrade":
                async with engine.begin() as conn:
                    await conn.run_sync(migrate, "head")
                    assert (
                        await conn.scalar(text("select proposal_digest from patch_proposals"))
                        == p.digest()
                    )

            async def change() -> None:
                spec = specification(key.job_id, m.policy.grants[0])
                async with s.begin() as db:
                    await Tasks(db).submit(
                        key.job_id,
                        Submission(
                            expected_revision=1,
                            specification=spec.model_copy(update={"objective": "Superseded"}),
                        ),
                    )

            async def response(req: httpx.Request) -> httpx.Response:
                if case == "race":
                    await change()
                if case == "cancel":
                    raise asyncio.CancelledError
                if case == "timeout":
                    raise httpx.ReadTimeout("private")
                if case == "invalid":
                    return httpx.Response(
                        200, json={**mock(req).json(), "response": '{"approved":true}'}
                    )
                return mock(req)

            async with OllamaClient(Settings(), transport=httpx.MockTransport(response)) as client:
                if case in ("invalid", "cancel", "timeout", "race"):
                    with pytest.raises(
                        {
                            "race": Integrity,
                            "invalid": ValueError,
                            "cancel": asyncio.CancelledError,
                            "timeout": OllamaTimeout,
                        }[case]
                    ):
                        await generate(s, client, uid, rid, 512)
                    async with s.begin() as db:
                        assert await db.get(CodeReview, rid) is None
                    return
                r = await generate(s, client, uid, rid, 512)
            assert r.origin == "mock" and not r.facts.controls
            if case == "api":
                monkeypatch.setattr(app.state, "engine", engine, raising=False)
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app), base_url="http://localhost"
                ) as browser:
                    for path in (
                        "reviews?limit=1",
                        f"reviews/{rid}",
                        f"patches/{uid}/review-summary",
                        f"patches/{uid}/test-evidence",
                        f"patches/{uid}/diff",
                    ):
                        result = await browser.get("/api/" + path)
                        assert (
                            result.status_code == 200
                            and result.headers["cache-control"] == "no-store"
                        )
                        assert ("return price" in result.text) == path.endswith("/diff")
                        assert "permit" not in result.text
                    assert (await browser.get("/api/reviews?limit=0")).status_code == 422
                    assert (await browser.get(f"/api/reviews/{uuid4()}")).status_code == 404
            async with s.begin() as db:
                await save(db, r, key.job_id)
                assert await db.scalar(select(func.count()).select_from(CodeReview)) == 1
            if case == "stale":
                await change()
            async with s.begin() as db:
                row = await db.get(CodeReview, rid)
                assert row and await inspect(db, row) == (
                    r,
                    "stale" if case == "stale" else "current",
                )
                if case == "tamper":
                    db.expunge(row)
                    row.checksum = "0" * 64
                    with pytest.raises(Integrity):
                        decode(row)
            if case == "immutable":
                for statement in (
                    "UPDATE code_reviews SET checksum=checksum",
                    "DELETE FROM code_reviews",
                    "TRUNCATE code_reviews",
                ):
                    with pytest.raises(IntegrityError):
                        async with s.begin() as db:
                            await db.execute(text(statement))
            if case == "foreign":
                with pytest.raises(IntegrityError):
                    async with s.begin() as db:
                        db.add(
                            CodeReview(
                                id=uuid4(),
                                job_id=key.job_id,
                                revision_id=uuid4(),
                                digest=key.digest,
                                proposal_id=uid,
                                content=r.content(),
                                checksum=r.digest(),
                            )
                        )
            if case == "conflict":
                with pytest.raises(Integrity):
                    async with s.begin() as db:
                        await save(
                            db,
                            r.model_copy(
                                update={
                                    "metrics": r.metrics.model_copy(update={"wall_seconds": 999.0})
                                }
                            ),
                            key.job_id,
                        )
            if case == "rollback":
                other = uuid4()
                with pytest.raises(RuntimeError):
                    async with s.begin() as db:
                        await save(db, r.model_copy(update={"id": other}), key.job_id)
                        raise RuntimeError
                async with s.begin() as db:
                    assert await db.get(CodeReview, other) is None

    asyncio.run(scenario())
