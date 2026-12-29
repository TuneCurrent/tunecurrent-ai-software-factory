"""Real solo workers, disposable Redis, disposable PostgreSQL, no model or executor."""

import asyncio
import os
import sys
import time
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker
from test_plans_db import isolated_engine, migrate
from test_workflow_db import simulated

from factory.config.settings import Settings
from factory.llm.client import OllamaClient
from factory.operations import QUERY, TIMELINE, record
from factory.patching.service import Sessions, Trace, generate
from factory.patching.synthetic import fixture, specification
from factory.workers.broker import QUEUE, app_for, credential
from factory.workers.dispatch import publish, submit
from factory.workflows.operator import CommandRecord
from factory.workflows.read import detail
from factory.workflows.state import Decision, Input, Ref
from scripts.patch import mock, new_task

pytestmark = pytest.mark.skipif(
    os.getenv("FACTORY_INTEGRATION") != "1", reason="make distributed-test"
)


async def prepare(s: Sessions, path: Path) -> tuple[Input, Any, Any]:
    manager = fixture(path.resolve())
    k = await new_task(s, manager)
    spec = specification(k.job_id, manager.policy.grants[0])
    async with OllamaClient(Settings(), transport=httpx.MockTransport(mock)) as client:
        uid = uuid4()
        p = await generate(s, manager, k, uid, client, 512, Trace(), synthetic=True)
        t = Input(
            workflow_id=uuid4(),
            job_id=k.job_id,
            revision=Ref(id=k.revision_id, digest=k.digest),
            number=1,
            repository="example/pricing",
            base_sha=spec.base_sha,
            mode="reuse",
            selected_patch=Ref(id=uid, digest=p.digest()),
        )
        return t, await simulated(s, uid, "original"), await simulated(s, uid, "patched")


async def stop(proc: asyncio.subprocess.Process) -> None:
    if proc.returncode is None:
        proc.terminate()
        try:
            await asyncio.wait_for(proc.wait(), 12)
        except TimeoutError:
            proc.kill()
            await proc.wait()


async def worker(name: str, crash: str | None = None) -> asyncio.subprocess.Process:
    p = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "scripts.distributed",
        "worker",
        "--test-db",
        name,
        *(["--crash-after-review", crash] if crash else []),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    assert p.stdout
    try:
        async with asyncio.timeout(20):
            while line := await p.stdout.readline():
                if line.startswith(b"ready "):
                    return p
                if b"Error:" in line:
                    print(line[:120])
        raise RuntimeError("worker failed")
    except BaseException:
        await stop(p)
        raise


async def until(s: Sessions, sql: str, n: int) -> None:
    async with asyncio.timeout(35):
        while True:
            async with s.begin() as db:
                if await db.scalar(text(sql)) == n:
                    return
            await asyncio.sleep(0.1)


def test_workers(tmp_path: Path) -> None:
    async def exercise() -> None:
        async with isolated_engine() as e:
            async with e.begin() as conn:
                await conn.run_sync(migrate, "head")
            s = async_sessionmaker(e)
            tick = time.monotonic()
            t, a, b = await prepare(s, tmp_path)
            print("fixture", t.workflow_id, "prepare_s", time.monotonic() - tick)
            key = bytes.fromhex(credential(True))
            app = app_for(True)
            workers = []
            try:
                tick = time.monotonic()
                workers.append(await worker(str(e.url.database)))
                print("startup_s", time.monotonic() - tick)
                cmd = None
                for i in range(4):
                    tick = time.monotonic()
                    async with s.begin() as db:
                        msg = await submit(db, t, key, cmd)
                        assert await submit(db, t, key, cmd) == msg
                    print("submit_s", i, time.monotonic() - tick)
                    tick = time.monotonic()
                    assert await publish(s, app, key)
                    await until(
                        s, "SELECT count(*) FROM workflow_deliveries WHERE outcome='done'", i + 1
                    )
                    async with s.begin() as db:
                        print("publish_to_checkpoint_observed_s", i, time.monotonic() - tick)
                        tick = time.monotonic()
                        item = await detail(db, t.workflow_id)
                        print("detail_recovery_s", i, time.monotonic() - tick)
                        rows = (
                            await db.execute(text(TIMELINE), dict(w=t.workflow_id, off=0))
                        ).all()
                        assert rows and rows == sorted(rows, key=lambda r: r.observed)
                        if i == 0:
                            pending = dict((await db.execute(text(QUERY))).tuples().all())
                            assert pending["review_pending"]
                            for active in (True, True, False):
                                await record(db, "synthetic", active)
                            assert await db.scalar(
                                text("""select occurrences=2 and
                             resolved is not null from operational_alerts
                             where signal='synthetic'""")
                            )
                            assert item.status == "waiting_for_plan_review"
                        if i == 3:
                            print("acceptance", t.workflow_id, item.status, item.latest)
                        v = item.summary
                        assert v and item.lease == "released"
                        if i == 3:
                            assert item.status == "completed_review_only"
                            break
                        assert v.gate and v.interrupt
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
                    if i == 0:
                        workers.append(await worker(str(e.url.database)))
                        await stop(workers[0])
                    if i == 1:
                        workers.append(await worker(str(e.url.database)))
                app.send_task(
                    "factory.advance",
                    args=[msg.model_dump_json()],
                    task_id=str(msg.id),
                    queue=QUEUE,
                )
                await until(
                    s, "SELECT count(*) FROM workflow_deliveries WHERE outcome='duplicate'", 1
                )
                async with s.begin() as db:
                    assert (
                        await db.scalar(
                            text("SELECT count(DISTINCT worker) FROM workflow_deliveries")
                        )
                        >= 2
                    )
                    assert await db.scalar(text("SELECT count(*) FROM factory_inference")) == 1
                    assert await db.scalar(text("SELECT count(*) FROM code_reviews")) == 1
            finally:
                await asyncio.gather(*(stop(p) for p in workers))
                app.close()

    asyncio.run(exercise())


def test_two_workers_share_admission(tmp_path: Path) -> None:
    from factory.workers.inference import reserve
    from scripts.distributed import settings

    async def exercise() -> None:
        async with isolated_engine() as e:
            async with e.begin() as conn:
                await conn.run_sync(migrate, "head")
            s = async_sessionmaker(e)
            t, a, b = await prepare(s, tmp_path)
            tasks = [t, t.model_copy(update={"workflow_id": uuid4()})]
            cfg, key = settings(str(e.url.database))
            app = app_for(True)
            workers = []
            try:
                for _ in tasks:
                    workers.append(await worker(str(e.url.database)))
                commands: dict[Any, CommandRecord] = {}
                for i in range(4):
                    async with s.begin() as db:
                        for task in tasks:
                            await submit(db, task, key, commands.get(task.workflow_id))
                    if i == 3:
                        async with reserve(cfg, 5):
                            assert all(
                                await asyncio.gather(publish(s, app, key), publish(s, app, key))
                            )
                            await until(
                                s,
                                "SELECT count(*) FROM workflow_operations WHERE phase='dispatched'",
                                2,
                            )
                            await until(
                                s, "SELECT count(*) FROM factory_inference WHERE phase='active'", 1
                            )
                    else:
                        assert all(await asyncio.gather(publish(s, app, key), publish(s, app, key)))
                    await until(
                        s,
                        "SELECT count(*) FROM workflow_deliveries WHERE outcome='done'",
                        2 * (i + 1),
                    )
                    async with s.begin() as db:
                        if i == 3:
                            assert (
                                await db.scalar(
                                    text(
                                        "SELECT count(*) FROM factory_inference WHERE phase='done'"
                                    )
                                )
                                == 3
                            )
                            assert not await db.scalar(
                                text("""SELECT 1 FROM factory_inference x, factory_inference y
         WHERE x.id<>y.id AND x.created<y.finished AND y.created<x.finished""")
                            )
                            assert await db.scalar(text("SELECT count(*) FROM code_reviews")) == 2
                            break
                        for task in tasks:
                            item = await detail(db, task.workflow_id)
                            v = item.summary
                            assert v and v.gate and v.interrupt
                            commands[task.workflow_id] = CommandRecord(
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
            finally:
                await asyncio.gather(*(stop(p) for p in workers))
                app.close()

    asyncio.run(exercise())


def test_backpressure(tmp_path: Path) -> None:
    from factory.workers.dispatch import Busy

    async def exercise() -> None:
        async with isolated_engine() as e:
            async with e.begin() as conn:
                await conn.run_sync(migrate, "head")
            s = async_sessionmaker(e)
            t, _, _ = await prepare(s, tmp_path)
            key = bytes.fromhex(credential(True))
            async with s.begin() as db:
                await submit(db, t, key)
                await db.execute(
                    text("""INSERT INTO workflow_outbox
     (id,workflow,message,body,signature,phase,attempts,eligible)
     SELECT gen_random_uuid(),:w,gen_random_uuid(),'{}','test','pending',0,now()
     FROM generate_series(1,63)"""),
                    dict(w=t.workflow_id),
                )
                with pytest.raises(Busy):
                    await submit(db, t.model_copy(update={"workflow_id": uuid4()}), key)
                assert await db.scalar(text("SELECT count(*) FROM workflow_instances")) == 1

    asyncio.run(exercise())
