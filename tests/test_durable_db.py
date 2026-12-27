import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker
from test_plans_db import isolated_engine, migrate
from test_workflow_db import simulated

from factory.config.settings import Settings
from factory.llm.client import OllamaClient
from factory.patching.service import Trace, generate
from factory.patching.synthetic import fixture, specification
from factory.reviewing.evidence import Integrity
from factory.workflows.checkpoint import Saver, pool, verify
from factory.workflows.nodes import Factory
from factory.workflows.operator import CommandRecord
from factory.workflows.read import detail
from factory.workflows.recovery import Durable
from factory.workflows.runner import run
from factory.workflows.state import Decision, Gate, Input, Ref
from factory.workflows.store import Lease, Lost, acquire, owned
from scripts.patch import mock as patch
from scripts.patch import new_task
from scripts.review import mock as review

pytestmark = pytest.mark.skipif(os.getenv("FACTORY_INTEGRATION") != "1", reason="make db-test")


@pytest.mark.parametrize(
    "case",
    [
        "normal",
        "race",
        "crash",
        "process_exit",
        "cancel",
        "corrupt",
        "rollback",
        "duplicate",
        "restart",
        "late",
        "ambiguous",
        "lock",
        "stale",
        "post_checkpoint",
        "command_loss",
        "heartbeat_loss",
    ],
)
def test_durable(tmp_path: Path, case: str) -> None:
    async def exercise() -> None:
        async with isolated_engine() as engine:
            async with engine.begin() as conn:
                await conn.run_sync(migrate, "head")
            sessions = async_sessionmaker(engine, expire_on_commit=False)
            manager = fixture(tmp_path.resolve())
            k = await new_task(sessions, manager)
            spec = specification(k.job_id, manager.policy.grants[0])
            calls = []

            async def mock(req: httpx.Request) -> httpx.Response:
                if "edits" in json.loads(req.content)["format"]["properties"]:
                    return patch(req)
                calls.append(1)
                if case == "late":
                    async with sessions.begin() as db:
                        await db.execute(text("UPDATE workflow_ownership SET expires=now()"))
                        await acquire(db, t.workflow_id)
                if case == "ambiguous":
                    raise ConnectionError
                return review(req)

            async with OllamaClient(Settings(), transport=httpx.MockTransport(mock)) as client:
                uid = uuid4()
                p = await generate(sessions, manager, k, uid, client, 512, Trace(), synthetic=True)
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
                a = await simulated(sessions, uid, "original")
                b = await simulated(sessions, uid, "patched")
                adapter = Factory(sessions, manager, client, 512)
                data: dict[str, Any] = {}
                cmd = None

                class Crash(Saver):
                    async def aput_writes(
                        self, config: Any, writes: Any, task_id: str, task_path: str = ""
                    ) -> None:
                        if calls:
                            raise ConnectionError
                        await super().aput_writes(config, writes, task_id, task_path)

                for i in range(4):
                    if i == 1 and case == "stale":
                        from factory.contracts import Submission
                        from factory.tasks import Tasks
                        from factory.workflows.graph import Stale

                        async with sessions.begin() as db:
                            await Tasks(db).submit(
                                k.job_id,
                                Submission(
                                    expected_revision=1,
                                    specification=spec.model_copy(
                                        update={"objective": "New revision"}
                                    ),
                                ),
                            )
                        async with pool(engine.url) as pg, owned(sessions, t) as lease:
                            with pytest.raises(Stale):
                                await run(
                                    Durable(adapter, lease), Saver(pg, lease), t, b"x" * 32, cmd=cmd
                                )
                        assert not calls
                        return
                    if i == 1 and case == "lock":
                        from sqlalchemy.exc import DBAPIError

                        async with sessions.begin() as db, sessions.begin() as other:
                            await db.execute(text("SELECT * FROM workflow_ownership FOR UPDATE"))
                            await other.execute(text("SET LOCAL lock_timeout='50ms'"))
                            with pytest.raises(DBAPIError):
                                await acquire(other, t.workflow_id)
                    if i == 1 and case == "restart":
                        child = await asyncio.create_subprocess_exec(
                            sys.executable,
                            "-c",
                            """import asyncio,sys
from factory.database import engine_for
from factory.config.settings import Settings
from factory.workflows.read import detail
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import UUID
async def main():
 c=Settings()
 e=engine_for(Settings(postgres_port=55437,postgres_db=sys.argv[1],
  postgres_password=c.test_password))
 async with AsyncSession(e) as db:
  item=await detail(db,UUID(sys.argv[2]))
  assert item.summary.interrupt==sys.argv[3] and str(item.latest)==sys.argv[4]
 await e.dispose()
asyncio.run(main())""",
                            str(engine.url.database),
                            str(t.workflow_id),
                            data["interrupt"],
                            data["checkpoint"],
                        )
                        assert await child.wait() == 0
                    if i == 1 and case == "corrupt":
                        async with sessions.begin() as db:
                            await db.execute(
                                text("""UPDATE factory_graph_v1.checkpoint_writes
                             SET blob='invalid' WHERE channel='__interrupt__'""")
                            )
                        async with sessions.begin() as db:
                            with pytest.raises(ValueError):
                                await verify(db, t.workflow_id)
                        return
                    if i == 1 and case == "race":
                        barrier = asyncio.Barrier(2)

                        async def contender(barrier: asyncio.Barrier = barrier) -> Lease | None:
                            async with sessions.begin() as db:
                                await barrier.wait()
                                try:
                                    return await acquire(db, t.workflow_id)
                                except Lost:
                                    return None

                        winners = [x for x in await asyncio.gather(contender(), contender()) if x]
                        (old,) = winners
                        await old.update(sessions)
                        async with sessions.begin() as db:
                            await db.execute(text("UPDATE workflow_ownership SET expires=now()"))
                        async with sessions.begin() as db:
                            current = await acquire(db, t.workflow_id)
                        assert current.e == old.e + 1
                        for release in (True, False):
                            with pytest.raises(Lost):
                                await old.update(sessions, release)
                        async with sessions.begin() as db:
                            with pytest.raises(Lost):
                                await old.event(db, "recovery")
                        async with pool(engine.url) as pg:
                            saver = Saver(pg, old)
                            cfg: Any = {
                                "configurable": {
                                    "thread_id": str(old.w),
                                    "checkpoint_ns": "",
                                    "checkpoint_id": data["checkpoint"],
                                }
                            }
                            cp = await saver.aget_tuple(cfg)
                            assert cp and cp.pending_writes
                            with pytest.raises(Lost):
                                await saver.aput(cfg, cp.checkpoint, cp.metadata, {})
                            with pytest.raises(Lost):
                                await saver.aput_writes(cfg, [("payload", None)], "test")
                        async with sessions.begin() as db:
                            await verify(db, t.workflow_id)
                        await current.update(sessions, True)
                    if i == 3 and case == "late":
                        with pytest.raises(Lost):
                            async with pool(engine.url) as pg, owned(sessions, t) as lease:
                                await run(
                                    Durable(adapter, lease, generate=True),
                                    Saver(pg, lease),
                                    t,
                                    b"x" * 32,
                                    cmd=cmd,
                                )
                        async with sessions.begin() as db:
                            assert not await db.scalar(text("SELECT count(*) FROM code_reviews"))
                            await verify(db, t.workflow_id)
                        assert calls == [1]
                        return
                    if i == 1 and case in ("post_checkpoint", "command_loss", "heartbeat_loss"):
                        from sqlalchemy.exc import DBAPIError

                        target = {
                            "command_loss": "workflow_commands",
                            "heartbeat_loss": "workflow_ownership",
                            "post_checkpoint": "workflow_instances",
                        }[case]
                        col = {
                            "command_loss": "phase",
                            "heartbeat_loss": "heartbeat",
                            "post_checkpoint": "summary",
                        }[case]
                        async with pool(engine.url) as pg, owned(sessions, t) as lease:
                            async with sessions.begin() as db:
                                await db.execute(
                                    text("""CREATE FUNCTION fail_test() RETURNS trigger
                                  LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'test'; END $$""")
                                )
                                await db.execute(
                                    text(f"""CREATE TRIGGER fault BEFORE UPDATE OF {col}
                                 ON {target} FOR EACH ROW EXECUTE FUNCTION fail_test()""")
                                )
                            with pytest.raises(DBAPIError):
                                if case == "heartbeat_loss":
                                    await lease.update(sessions)
                                else:
                                    await run(
                                        Durable(adapter, lease),
                                        Saver(pg, lease),
                                        t,
                                        b"x" * 32,
                                        cmd=cmd,
                                    )
                            async with sessions.begin() as db:
                                await db.execute(text(f"DROP TRIGGER fault ON {target}"))
                                await verify(db, t.workflow_id)
                        if case != "heartbeat_loss":
                            cmd = None
                    if i == 3 and case == "process_exit":
                        assert cmd
                        child = await asyncio.create_subprocess_exec(
                            sys.executable,
                            "-m",
                            "tests.crash_process",
                            str(engine.url.database),
                            t.model_dump_json(),
                            cmd.model_dump_json(),
                        )
                        assert await asyncio.wait_for(child.wait(), 30) == 87
                        async with sessions.begin() as db:
                            item = await detail(db, t.workflow_id)
                            assert item.artifact and item.lease == "active"
                            assert item.summary and not item.summary.state.review
                            await db.execute(text("UPDATE workflow_ownership SET expires=now()"))
                        cmd = None
                    if i == 3 and case == "crash":
                        with pytest.raises((ConnectionError, ExceptionGroup)):
                            async with pool(engine.url) as pg, owned(sessions, t) as lease:
                                await run(
                                    Durable(adapter, lease, generate=True),
                                    Crash(pg, lease),
                                    t,
                                    b"x" * 32,
                                    cmd=cmd,
                                )
                        async with sessions.begin() as db:
                            item = await detail(db, t.workflow_id)
                            assert item.artifact and item.recovery_required and calls == [1]
                        cmd = None
                    async with pool(engine.url) as pg, owned(sessions, t, new=i == 0) as lease:
                        state = await run(
                            Durable(adapter, lease, generate=True),
                            Saver(pg, lease),
                            t,
                            b"x" * 32,
                            new=i == 0,
                            cmd=cmd,
                        )
                        async with sessions.begin() as db:
                            item = await detail(db, t.workflow_id)
                            assert item.summary and item.summary.state == state
                            if case == "normal":
                                payloads = await db.scalars(
                                    text("""SELECT checkpoint::text ||
                                 metadata::text FROM factory_graph_v1.checkpoints UNION ALL
                                 SELECT convert_from(blob,'UTF8') FROM
                                 factory_graph_v1.checkpoint_blobs
                                 UNION ALL SELECT convert_from(blob,'UTF8') FROM
                                 factory_graph_v1.checkpoint_writes""")
                                )
                                stored = "".join(x for x in payloads if x)
                                assert "__start__" in stored
                                assert all(
                                    x not in stored
                                    for x in (
                                        "x" * 32,
                                        "/Users/",
                                        "/private/",
                                        "def total_price",
                                        "authorization",
                                        "prompt_tokens",
                                        "diff --git",
                                    )
                                )
                                with pytest.raises(ValueError):
                                    await Saver(pg, lease).aput(
                                        {"configurable": {"thread_id": str(lease.w)}},
                                        {},
                                        {"source": "loop", "step": 1, "secret": "private-canary"},
                                        {},
                                    )
                        if i == 3 and case == "ambiguous":
                            assert state.status == "waiting_for_operator_investigation"
                            assert item.phase == "ambiguous" and calls == [1]
                            return
                        if case == "cancel" and i == 1:
                            assert state.status == "cancelled" and not calls
                            return
                        if case == "duplicate" and i == 1:
                            with pytest.raises(Integrity):
                                await run(
                                    Durable(adapter, lease), Saver(pg, lease), t, b"x" * 32, cmd=cmd
                                )
                            async with sessions.begin() as db:
                                assert (
                                    await db.scalar(text("SELECT count(*) FROM workflow_commands"))
                                    == 1
                                )
                        if case == "rollback" and i == 0:
                            with pytest.raises(ConnectionError):
                                async with sessions.begin() as db:
                                    await lease.event(db, "recovery")
                                    raise ConnectionError
                            async with sessions.begin() as db:
                                assert not await db.scalar(
                                    text("SELECT 1 FROM workflow_events WHERE kind='recovery'")
                                )
                        assert (
                            state.status
                            == [
                                "waiting_for_plan_review",
                                "waiting_for_patch_review",
                                "waiting_for_test_evidence",
                                "completed_review_only",
                            ][i]
                        ), state.error
                        if i == 3:
                            break
                        async with sessions.begin() as db:
                            data = json.loads(
                                await db.scalar(text("select summary from workflow_instances"))
                            )
                        d = Decision(
                            gate=Gate.model_validate_json(json.dumps(data["gate"])),
                            interrupt_id=data["interrupt"],
                            action="stop"
                            if case == "cancel"
                            else "supply"
                            if i == 2
                            else "continue",
                            original=a if i == 2 else None,
                            patched=b if i == 2 else None,
                        )
                        cmd = CommandRecord(
                            id=uuid4(), checkpoint=UUID(data["checkpoint"]), decision=d
                        )
                assert calls == ([] if case == "process_exit" else [1])
                async with sessions.begin() as db:
                    with pytest.raises(Lost):
                        await acquire(db, t.workflow_id)
                    assert await db.scalar(text("SELECT count(*) FROM code_reviews")) == 1
                    assert (
                        await db.scalar(
                            text("""SELECT count(*) FROM workflow_commands
                     WHERE phase='applied'""")
                        )
                        == 3
                    )

    asyncio.run(exercise())
