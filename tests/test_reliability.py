"""The test broker and dedicated temporary DB are the only allowed services."""

import asyncio
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker
from test_distributed import prepare, stop, until, worker
from test_plans_db import isolated_engine, migrate

from factory.reviewing.evidence import Integrity
from factory.workers.broker import app_for
from factory.workers.dispatch import Message, publish, submit
from factory.workers.inference import reserve
from factory.workers.reliability import backoff, cancel, redeliver
from factory.workers.service import consume
from factory.workflows.operator import CommandRecord
from factory.workflows.read import detail
from factory.workflows.state import Decision
from factory.workflows.store import Lost, acquire
from scripts.distributed import settings


@pytest.mark.parametrize(
    "attempt,age,want", [(1, 0, 1.5), (2, 0, 2.5), (3, 0, None), (1, 119, None), (2, 121, None)]
)
def test_backoff(attempt: int, age: int, want: float | None) -> None:
    now = datetime.now(UTC)
    assert backoff(attempt, now - timedelta(seconds=age), now, 0.5) == want


@pytest.mark.parametrize(
    "raw", ["{}", '{"body":"instruction"}', "null", "[]", '{"version":"dispatch-v2"}']
)
def test_untrusted(raw: str) -> None:
    with pytest.raises(ValueError):
        Message.model_validate_json(raw)


class Offline:
    def send_task(self, *args: Any, **kwargs: Any) -> None:
        raise ConnectionError


@pytest.mark.skipif(os.getenv("FACTORY_INTEGRATION") != "1", reason="make reliability-test")
@pytest.mark.parametrize(
    "case",
    [
        "midflight",
        "late_wait",
        "race_finish",
        "before",
        "queued",
        "gate",
        "active",
        "bad",
        "retry",
        "conflict",
        "ambiguous",
        "crash",
        "lost_marker",
        "compete",
    ],
)
def test_reliability(tmp_path: Path, case: str) -> None:
    async def exercise() -> None:
        async with isolated_engine() as e:
            async with e.begin() as conn:
                await conn.run_sync(migrate, "head")
            s = async_sessionmaker(e)
            cfg, key = settings(str(e.url.database))
            t, a, b = await prepare(s, tmp_path)
            w = t.workflow_id
            app = app_for(True)
            async with s.begin() as db:
                msg = await submit(db, t, key)
            if case in ("midflight", "late_wait", "race_finish"):
                from factory.workers.inference import current_lease

                async with s.begin() as db:
                    lease = await acquire(db, w)
                if case == "race_finish":
                    barrier = asyncio.Barrier(2)

                    async def finish() -> bool:
                        await barrier.wait()
                        try:
                            async with s.begin() as db:
                                await lease.guard(db)
                                await db.execute(
                                    text(
                                        "UPDATE workflow_instances "
                                        "SET status='completed_review_only'"
                                    )
                                )
                            return True
                        except Lost:
                            return False

                    async def request_cancel() -> bool:
                        await barrier.wait()
                        try:
                            async with s.begin() as db:
                                await cancel(db, w, uuid4())
                            return True
                        except Lost:
                            return False

                    assert sum(await asyncio.gather(finish(), request_cancel())) == 1
                    async with s.begin() as db:
                        status = await db.scalar(text("SELECT status FROM workflow_instances"))
                        assert status in ("cancelled", "completed_review_only")
                    return
                token = current_lease.set(lease)
                try:
                    async with reserve(cfg, 3):
                        async with s.begin() as db:
                            await cancel(db, w, uuid4())
                            assert (
                                await db.scalar(text("SELECT phase FROM factory_inference"))
                                == "active"
                            )
                        with pytest.raises(Lost):
                            if case == "midflight":
                                async with s.begin() as db:
                                    await lease.guard(db)
                            else:
                                async with reserve(cfg, 2):
                                    pytest.fail()
                finally:
                    current_lease.reset(token)
                return
            if case == "retry":
                for attempt in (1, 2, 3):
                    assert await publish(s, Offline(), key)
                    await e.dispose()
                    async with s.begin() as db:
                        row = (
                            await db.execute(text("SELECT attempts,phase FROM workflow_outbox"))
                        ).one()
                        assert row == (attempt, "exhausted" if attempt == 3 else "retry")
                        assert (
                            await db.scalar(text("SELECT count(*) FROM workflow_failures"))
                            == attempt
                        )
                        await db.execute(text("UPDATE workflow_outbox SET eligible=now()"))
                assert not await publish(s, app, key)
                return
            if case == "bad":
                async with s.begin() as db:
                    await db.execute(text("UPDATE workflow_outbox SET signature='invalid'"))
                assert await publish(s, app, key)
                async with s.begin() as db:
                    assert await db.scalar(text("SELECT phase FROM workflow_outbox")) == "failed"
                assert not await publish(s, app, key)
                return
            if case == "conflict":
                with pytest.raises(Integrity):
                    await consume(cfg, uuid4(), key, msg.model_copy(update={"digest": "0" * 64}))
                return
            if case == "ambiguous":
                from factory.llm.client import InferenceBusy

                with pytest.raises(ConnectionError):
                    async with reserve(cfg, 3):
                        raise ConnectionError
                with pytest.raises(InferenceBusy):
                    async with reserve(cfg, 3):
                        pytest.fail()
                return
            if case == "compete":
                assert sorted(
                    await asyncio.gather(publish(s, Offline(), key), publish(s, Offline(), key))
                ) == [False, True]
                return
            processes = []
            try:
                if case == "lost_marker":

                    class CrashPublisher:
                        def send_task(self, *args: Any, **kwargs: Any) -> None:
                            app.send_task(*args, **kwargs)
                            raise SystemExit

                    with pytest.raises(SystemExit):
                        await publish(s, CrashPublisher(), key)
                    async with s.begin() as db:
                        await db.execute(text("UPDATE workflow_outbox SET eligible=now()"))
                if case != "before":
                    assert await publish(s, app, key)
                if case == "active":
                    async with s.begin() as db:
                        old = await acquire(db, w)
                if case in ("before", "queued", "active"):
                    ident = uuid4()
                    async with s.begin() as db:
                        assert (
                            await cancel(db, w, ident) == await cancel(db, w, ident) == "cancelled"
                        )
                        if case == "active":
                            with pytest.raises(Lost):
                                await old.guard(db)
                    assert not await publish(s, app, key)
                    if case == "before":
                        return
                processes.append(
                    await worker(str(e.url.database), str(w) if case == "crash" else None)
                )
                if case in ("queued", "active", "lost_marker"):
                    await until(
                        s, "SELECT count(*) FROM workflow_deliveries WHERE outcome='duplicate'", 1
                    )
                    async with s.begin() as db:
                        assert (await detail(db, w)).status == (
                            "waiting_for_plan_review" if case == "lost_marker" else "cancelled"
                        )
                    return
                for i in range(3):
                    await until(
                        s, "SELECT count(*) FROM workflow_deliveries WHERE outcome='done'", i + 1
                    )
                    async with s.begin() as db:
                        if case == "gate":
                            await cancel(db, w, uuid4())
                            assert (await detail(db, w)).status == "cancelled"
                            return
                        v = (await detail(db, w)).summary
                        assert v and v.gate and v.interrupt
                        cmd = CommandRecord(
                            id=uuid4(),
                            checkpoint=v.checkpoint,
                            decision=Decision(
                                gate=v.gate,
                                interrupt_id=v.interrupt,
                                action="supply" if i == 2 else "continue",
                                original=a if i == 2 else None,
                                patched=b if i == 2 else None,
                            ),
                        )
                        msg = await submit(db, t, key, cmd)
                    assert await publish(s, app, key)
                assert await asyncio.wait_for(processes[0].wait(), 30) == 87
                async with s.begin() as db:
                    before = await detail(db, w)
                    assert before.artifact and before.summary and not before.summary.state.review
                    assert await db.scalar(text("SELECT count(*) FROM factory_inference")) == 1
                    await db.execute(text("UPDATE workflow_ownership SET expires=now()"))
                    await redeliver(db, msg.event)
                processes.append(await worker(str(e.url.database)))
                assert await publish(s, app, key)
                await until(s, "SELECT count(*) FROM workflow_deliveries WHERE outcome='done'", 4)
                async with s.begin() as db:
                    item = await detail(db, w)
                    assert (
                        item.status == "completed_review_only" and item.artifact == before.artifact
                    )
                    assert item.epoch > before.epoch
                    assert await db.scalar(text("SELECT count(*) FROM factory_inference")) == 1
                    with pytest.raises(Lost):
                        await cancel(db, w, uuid4())
            finally:
                await asyncio.gather(*(stop(p) for p in processes))
                app.close()

    asyncio.run(exercise())
