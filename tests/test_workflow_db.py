"""Isolated PostgreSQL. Synthetic terminal rows only, no permit files or test dispatch."""

import asyncio
import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import async_sessionmaker
from test_plans_db import isolated_engine, migrate
from test_workflow import decide

from factory.config.settings import Settings
from factory.contracts import Submission
from factory.llm.client import OllamaClient
from factory.models.reviews import CodeReview
from factory.models.test_jobs import Execution
from factory.patching.service import Sessions
from factory.patching.synthetic import fixture, specification
from factory.reviewing.evidence import Integrity
from factory.reviewing.service import inspect
from factory.tasks import Tasks
from factory.testing import jobs
from factory.testing.runtime import Outcome
from factory.workflows.graph import Registry
from factory.workflows.nodes import Factory
from factory.workflows.state import Decision, Input, Ref
from scripts.patch import mock as patch
from scripts.patch import new_task
from scripts.review import mock as review

pytestmark = pytest.mark.skipif(os.getenv("FACTORY_INTEGRATION") != "1", reason="make db-test")


async def simulated(s: Sessions, uid: UUID, variant: str) -> UUID:
    async with s.begin() as db:
        p = await jobs.proposal(db, uid)
        row = await jobs.request(db, uuid4(), p, variant)
        now = datetime.now(UTC)
        row.phase = "preparing"
        row.permit_id = uuid4()
        row.reserved_at = now
        row.permit = jobs.Permit(
            authorization=row.permit_id,
            job=row.id,
            binding=row.binding,
            expires=now - timedelta(days=1),
        ).model_dump_json()
        await db.flush()
        row.phase = "running"
        await db.flush()
        original = variant == "original"
        jobs.seal(
            row,
            now,
            Outcome(
                status="failed" if original else "passed",
                cleanup="removed",
                code=15 if original else 10,
                captured=77,
                verified=True,
            ),
        )
        return row.id


@pytest.mark.parametrize(
    "case",
    [
        "complete",
        "reuse",
        "forged",
        "swapped",
        "stale",
        "conflict",
        "missing",
        "bad_plan",
        "rollback",
        "race",
        "wrong_base",
        "wrong_task",
        "bad_digest",
    ],
)
def test_workflow_db(tmp_path: Path, case: str) -> None:
    manager = fixture(tmp_path.resolve())

    async def run() -> None:
        async with isolated_engine() as engine:
            async with engine.begin() as conn:
                await conn.run_sync(migrate, "head")
                assert await conn.scalar(text("select version_num from alembic_version")) == "0014"
            s = async_sessionmaker(engine, expire_on_commit=False)
            key = await new_task(s, manager)
            spec = specification(key.job_id, manager.policy.grants[0])
            t = Input(
                workflow_id=uuid4(),
                job_id=key.job_id,
                revision=Ref(
                    id=key.revision_id, digest="0" * 64 if case == "wrong_task" else key.digest
                ),
                number=key.number,
                repository="example/pricing",
                mode="fresh",
                base_sha="a" * 40 if case == "wrong_base" else spec.base_sha,
            )
            calls = []

            async def supersede() -> None:
                async with s.begin() as db:
                    await Tasks(db).submit(
                        key.job_id,
                        Submission(
                            expected_revision=1,
                            specification=spec.model_copy(update={"objective": "Changed revision"}),
                        ),
                    )

            async def reply(req: httpx.Request) -> httpx.Response:
                props = json.loads(req.content)["format"]["properties"]
                if "edits" in props:
                    calls.append("patch")
                    return patch(req)
                if "assessment" in props:
                    calls.append("review")
                    if case == "race":
                        await supersede()
                    return review(req)
                calls.append("plan")
                draft = dict(
                    summary="Assess existing behavior",
                    assumptions=["Fixed base revision"],
                    risks=["Regression"],
                    requires_human_review=True,
                    steps=[
                        dict(
                            id="S1",
                            operation="propose_patch",
                            intent="update implementation",
                            paths=["pricing.py"],
                            depends_on=[],
                            criteria=[1, 2, 3],
                            verification=["manual_review"],
                            sources=[],
                        )
                    ],
                )
                if case == "bad_plan":
                    draft["approved"] = True
                return httpx.Response(
                    200,
                    json=dict(
                        model="qwen4:latest",
                        done=True,
                        done_reason="stop",
                        response=json.dumps(draft),
                    ),
                )

            async with OllamaClient(Settings(), transport=httpx.MockTransport(reply)) as client:
                adapter = Factory(s, manager, client, 512)
                reg = Registry(adapter)
                state = await reg.start(t)
                if case in ("wrong_task", "wrong_base", "bad_plan"):
                    assert state.status in ("rejected", "stale") and not state.plan
                    return
                assert state.plan and state.status == "waiting_for_plan_review"
                if case == "stale":
                    await supersede()
                state = await reg.resume(decide(reg, state))
                if case == "stale":
                    assert state.status == "stale" and calls == ["plan"]
                    return
                assert state.patch and state.snapshot
                proposal = state.patch
                state = await reg.resume(decide(reg, state))
                assert state.status == "waiting_for_test_evidence"
                if case == "missing":
                    state = await reg.resume(decide(reg, state))
                    assert state.error == "missing_evidence" and calls == ["plan", "patch"]
                    return
                if case == "rollback":
                    with pytest.raises(RuntimeError):
                        async with s.begin() as db:
                            await jobs.request(
                                db, uuid4(), await jobs.proposal(db, proposal.id), "original"
                            )
                            raise RuntimeError
                    async with s.begin() as db:
                        assert await db.scalar(select(func.count()).select_from(Execution)) == 0
                    return
                a = await simulated(s, proposal.id, "original")
                b = await simulated(s, proposal.id, "patched")

                def supply(d: Decision) -> Decision:
                    return d.model_copy(update={"original": a, "patched": b})

                if case == "swapped":
                    a, b = b, a
                state = await reg.resume(supply(decide(reg, state)))
                if case in ("swapped", "race"):
                    assert state.status in ("stale", "rejected") and state.review is None
                    return
                assert state.status == "completed_review_only" and state.review
                assert calls == ["plan", "patch", "review"]
                if case == "bad_digest":
                    with pytest.raises(Integrity):
                        await adapter.facts(state.change(evidence_digest="0" * 64))
                    return
                await engine.dispose()
                async with s.begin() as db:
                    row = await db.get(CodeReview, state.review.id)
                    assert row and (await inspect(db, row))[0].digest() == state.review.digest
                other = Registry(adapter)
                if case == "complete":
                    replay = t
                else:
                    selected = (
                        proposal if case != "forged" else Ref(id=proposal.id, digest="0" * 64)
                    )
                    target = (
                        state.review
                        if case != "conflict"
                        else Ref(id=state.review.id, digest="0" * 64)
                    )
                    replay = t.model_copy(
                        update=dict(
                            workflow_id=uuid4(),
                            mode="reuse",
                            selected_patch=selected,
                            selected_review=target,
                        )
                    )
                again = await other.start(replay)
                assert again.plan == state.plan
                again = await other.resume(decide(other, again))
                if case == "forged":
                    assert again.status == "rejected"
                    return
                again = await other.resume(decide(other, again))
                again = await other.resume(supply(decide(other, again)))
                assert again.status == (
                    "rejected" if case == "conflict" else "completed_review_only"
                )
                assert calls == ["plan", "patch", "review"]

    asyncio.run(run())
