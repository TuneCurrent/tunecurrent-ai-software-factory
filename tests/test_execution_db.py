"""Real PostgreSQL with an entirely simulated sandbox and no live model."""

import asyncio
import os
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker
from test_plans_db import isolated_engine, migrate

from factory.config.settings import Settings
from factory.contracts import Submission
from factory.llm.client import OllamaClient
from factory.patching.models import PatchError, sha
from factory.patching.service import Sessions, Trace, generate
from factory.patching.synthetic import ORIGINAL, fixture, specification
from factory.sandbox.docker import Unsafe
from factory.tasks import Tasks
from factory.testing import jobs
from factory.testing.runtime import PATCH_HASH, Outcome
from scripts.patch import mock, new_task

pytestmark = pytest.mark.skipif(os.getenv("FACTORY_INTEGRATION") != "1", reason="make db-test")


@pytest.mark.parametrize(
    "case",
    [
        "original",
        "patched",
        "replay",
        "concurrent",
        "rollback",
        "cancel",
        "running",
        "recover",
        "uncertain",
        "stale",
        "revoked",
        "invalid",
        "prepare",
        "race_result",
    ],
)
def test_lifecycle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str) -> None:
    root = tmp_path.resolve()
    root.chmod(0o700)
    monkeypatch.setattr(jobs, "ROOT", root)
    manager = fixture(root)
    uid = uuid4()
    calls = []
    started = threading.Event()

    def fake(
        job: UUID, data: bytes, stop: threading.Event, authorized: Callable[[], bool]
    ) -> Outcome:
        assert authorized()
        assert job == uid and sha(data) == (sha(ORIGINAL) if case == "original" else PATCH_HASH)
        calls.append(job)
        started.set()
        if case == "running":
            assert stop.wait(4)
        if case == "uncertain":
            return Outcome(status="cleanup_uncertain", cleanup="unknown")
        if case == "original":
            return Outcome(status="failed", cleanup="removed", verified=True, captured=77, code=15)
        return Outcome(status="passed", cleanup="removed", verified=True, captured=77, code=10)

    monkeypatch.setattr(jobs, "execute", fake)

    async def scenario() -> None:
        async with isolated_engine() as engine:
            s = async_sessionmaker(engine, expire_on_commit=False)
            async with engine.begin() as conn:
                await conn.run_sync(migrate, "0005")
            key = await new_task(s, manager)
            async with OllamaClient(Settings(), transport=httpx.MockTransport(mock)) as client:
                p = await generate(s, manager, key, uuid4(), client, 256, Trace(), synthetic=True)
            async with engine.begin() as conn:
                await conn.run_sync(migrate, "head")
            variant = "original" if case == "original" else "patched"
            async with s.begin() as db:
                row = await jobs.request(db, uid, p, variant)
            grant = jobs.Permit(
                authorization=uuid4(),
                job=uid,
                binding=row.binding,
                expires=datetime.now(UTC) + timedelta(minutes=5),
            )
            path = root / f"{uid}.json"
            path.write_text(grant.model_dump_json())
            path.chmod(0o600)
            if case == "stale":
                spec = specification(key.job_id, manager.policy.grants[0])
                async with s.begin() as db:
                    await Tasks(db).submit(
                        key.job_id,
                        Submission(
                            expected_revision=1,
                            specification=spec.model_copy(update={"objective": "Changed revision"}),
                        ),
                    )
                with pytest.raises(PatchError):
                    await jobs.run(s, uid)
                assert not calls
                return
            if case == "invalid":
                with pytest.raises(IntegrityError):
                    async with s.begin() as db:
                        (await jobs.load(db, uid))[0].phase = "running"
                return
            if case == "rollback":
                with pytest.raises(RuntimeError):
                    async with s.begin() as db:
                        item, _ = await jobs.load(db, uid)
                        item.reserved_at = datetime.now(UTC)
                        item.permit_id = grant.authorization
                        item.permit = grant.model_dump_json()
                        item.phase = "preparing"
                        await db.flush()
                        raise RuntimeError
            if case == "cancel":
                await jobs.cancel(s, uid)
            elif case == "recover":
                await jobs.reserve(s, uid)
                await engine.dispose()
                await jobs.run(s, uid, recover=True)
            elif case == "running":
                running = asyncio.create_task(jobs.run(s, uid))
                assert await asyncio.to_thread(started.wait, 4)
                with pytest.raises(Unsafe):
                    await jobs.run(s, uid, recover=True)
                await jobs.cancel(s, uid)
                await running
            elif case in ("prepare", "revoked"):
                reserve = jobs.reserve

                async def intercept(sessions: Sessions, job: UUID) -> None:
                    await reserve(sessions, job)
                    if case == "prepare":
                        await jobs.cancel(sessions, job)
                    else:
                        path.unlink()

                monkeypatch.setattr(jobs, "reserve", intercept)
                if case == "revoked":
                    with pytest.raises(FileNotFoundError):
                        await jobs.run(s, uid)
                else:
                    await jobs.run(s, uid)
                monkeypatch.setattr(jobs, "reserve", reserve)
            elif case == "concurrent":
                outcomes = await asyncio.gather(
                    jobs.run(s, uid), jobs.run(s, uid), return_exceptions=True
                )
                assert sum(isinstance(x, Unsafe) for x in outcomes) == 1
            elif case == "race_result":
                outcomes = await asyncio.gather(
                    jobs.cancel(s, uid), jobs.cancel(s, uid), return_exceptions=True
                )
                assert sum(isinstance(x, Unsafe) for x in outcomes) == 1
            else:
                await jobs.run(s, uid)
            await engine.dispose()
            async with s.begin() as db:
                saved, original = await jobs.load(db, uid)
                assert original == p and jobs.review(saved) == jobs.review(saved)
                evidence = jobs.Evidence.model_validate_json(saved.evidence or "")
                expected = {
                    "original": "failed",
                    "cancel": "cancelled",
                    "race_result": "cancelled",
                    "prepare": "cancelled",
                    "revoked": "rejected",
                    "running": "cancelled",
                    "recover": "cleanup_uncertain",
                    "uncertain": "cleanup_uncertain",
                }.get(case, "passed")
                assert evidence.result.status == expected
                if case in ("original", "patched"):
                    assert evidence.result.counts() == (
                        (0, 5, 0) if case == "original" else (5, 0, 0)
                    )
            with pytest.raises(Unsafe):
                await jobs.run(s, uid)
            with pytest.raises(IntegrityError):
                async with s.begin() as db:
                    await db.execute(text("UPDATE bounded_jobs SET phase=phase"))
            assert len(calls) == int(
                case not in ("prepare", "recover", "race_result", "cancel", "revoked")
            )
            assert (manager.policy.grants[0].source / "pricing.py").read_bytes() == ORIGINAL
            assert not list(manager.root.iterdir())
            if case in ("replay", "uncertain"):
                other = uuid4()
                async with s.begin() as db:
                    await jobs.request(db, other, p, variant)
                second = root / f"{other}.json"
                second.write_text(
                    grant.model_copy(
                        update={
                            "job": other,
                            "authorization": grant.authorization if case == "replay" else uuid4(),
                        }
                    ).model_dump_json()
                )
                second.chmod(0o600)
                with pytest.raises((Unsafe, IntegrityError)):
                    await jobs.run(s, other)
                assert len(calls) == 1

    asyncio.run(scenario())
