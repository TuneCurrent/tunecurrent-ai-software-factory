"""One local solo worker per process. New HTTP and SQL pools for each delivery."""

import asyncio
import hmac
import logging
import threading
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from uuid import UUID, uuid4

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from factory.config.settings import Settings
from factory.database import engine_for
from factory.llm.client import OllamaClient
from factory.patching.service import Sessions
from factory.patching.synthetic import fixture
from factory.reviewing.evidence import Integrity
from factory.workers.broker import QUEUE
from factory.workers.dispatch import Message
from factory.workers.inference import current_lease
from factory.workers.reliability import Failure, failure
from factory.workflows.checkpoint import Saver, pool
from factory.workflows.nodes import Factory
from factory.workflows.operator import CommandRecord
from factory.workflows.recovery import Durable
from factory.workflows.runner import run
from factory.workflows.state import Input
from factory.workflows.store import Lost, owned
from scripts.review import mock
from scripts.workflow import pricing


async def consume(
    cfg: Settings, worker: UUID, key: bytes, msg: Message, crash: UUID | None = None
) -> None:
    engine = engine_for(cfg)
    s = async_sessionmaker(engine)
    try:
        async with asyncio.timeout(300):
            await deliver(s, cfg, worker, key, msg, crash)
    finally:
        await engine.dispose()


async def deliver(
    s: Sessions, cfg: Settings, worker: UUID, key: bytes, msg: Message, crash: UUID | None
) -> None:
    w = msg.workflow
    test = cfg.postgres_port == 55437
    attempt = uuid4()
    args = dict(id=msg.event, w=w, a=attempt, worker=worker)
    async with s.begin() as db:
        row = (
            await db.execute(
                text("""SELECT body,signature,phase,task,status FROM workflow_outbox o
   JOIN workflow_instances i ON o.workflow=i.id WHERE o.id=:id AND o.workflow=:w
   AND o.message=:m FOR UPDATE OF o"""),
                dict(**args, m=msg.id),
            )
        ).one()
        if row.body != msg.model_dump_json() or not hmac.compare_digest(
            row.signature, msg.sign(key)
        ):
            raise Integrity
        t = Input.model_validate_json(row.task)
        if (
            t.workflow_id != w
            or t.revision.id != msg.revision
            or t.revision.digest != msg.digest
            or not test
            and pricing().model_copy(update={"workflow_id": w}) != t
        ):
            raise Integrity
        if row.phase not in ("publishing", "published", "done", "cancelled"):
            return
        if (
            await db.scalar(text("SELECT count(*) FROM workflow_deliveries WHERE event=:id"), args)
            >= 16
        ):
            return
        await db.execute(
            text("""INSERT INTO workflow_deliveries(id,workflow,event,worker,outcome)
   VALUES (:a,:w,:id,:worker,'received')"""),
            args,
        )
        duplicate = row.phase in ("done", "cancelled")
        cmd = None
        if msg.command and not duplicate:
            c = (
                await db.execute(
                    text("""SELECT decision,signature,phase FROM workflow_commands
     WHERE workflow=:w AND id=:c AND checkpoint=:cp"""),
                    dict(w=w, c=msg.command, cp=msg.checkpoint),
                )
            ).one()
            cmd = CommandRecord.model_validate_json(c.decision)
            if cmd.id != msg.command or cmd.sign(key) != c.signature:
                raise Integrity
            duplicate = c.phase == "applied"
        if not msg.command and row.status != "created":
            duplicate = True
    outcome = "duplicate"
    if not duplicate:
        try:
            async with owned(s, t) as lease:
                async with s.begin() as db:
                    await lease.guard(db)
                    await db.execute(
                        text("UPDATE workflow_deliveries SET epoch=:e WHERE id=:a"),
                        dict(**args, e=lease.e),
                    )
                    await db.execute(
                        text("""UPDATE workflow_deliveries SET outcome='interrupted',
          finished=clock_timestamp() WHERE event=:id AND epoch<:e AND outcome='received'"""),
                        dict(**args, e=lease.e),
                    )
                    if not await db.scalar(
                        text("""SELECT 1 FROM workflow_outbox WHERE id=:id
        AND phase IN ('publishing','published')"""),
                        args,
                    ):
                        raise Lost
                    if msg.command and not await db.scalar(
                        text("""SELECT 1 FROM workflow_commands
      WHERE workflow=:w AND id=:c AND phase IN ('accepted','applying')"""),
                        dict(w=w, c=msg.command),
                    ):
                        raise Lost
                with TemporaryDirectory() as tmp:
                    async with (
                        OllamaClient(
                            cfg, transport=httpx.MockTransport(mock) if test else None
                        ) as client,
                        pool(engine_url(s)) as pg,
                    ):
                        client.coordinator = cfg
                        adapter = Factory(
                            s, fixture(Path(tmp).resolve()), client, cfg.ollama_max_output_tokens
                        )
                        a = Durable(
                            adapter,
                            lease,
                            generate=bool(cmd and cmd.decision.action == "supply"),
                            crash=crash == w,
                        )
                        token = current_lease.set(lease)
                        try:
                            state = await run(
                                a, Saver(pg, lease), t, key, new=not msg.command, cmd=cmd
                            )
                        finally:
                            current_lease.reset(token)
                        outcome = (
                            "investigate"
                            if state.status
                            in ("waiting_for_operator_investigation", "failed", "rejected", "stale")
                            else "done"
                        )
                async with s.begin() as db:
                    await lease.guard(db)
                    await db.execute(
                        text("UPDATE workflow_outbox SET phase=:phase WHERE id=:id"),
                        dict(**args, phase=outcome),
                    )
                    if outcome == "investigate":
                        await failure(
                            db,
                            msg.event,
                            Failure.AMBIGUOUS
                            if state.status == "waiting_for_operator_investigation"
                            else Failure.INVALID,
                        )
        except Lost:
            outcome = "busy"
        except Exception:
            outcome = "investigate"
    async with s.begin() as db:
        await db.execute(
            text("""UPDATE workflow_deliveries SET outcome=:outcome,
    finished=clock_timestamp() WHERE id=:a"""),
            dict(**args, outcome=outcome),
        )
        if outcome == "investigate":
            if await db.scalar(
                text("""UPDATE workflow_outbox SET phase='investigate',
              failure='investigation' WHERE id=:id AND phase IN ('publishing','published')
              AND NOT EXISTS (SELECT 1 FROM workflow_ownership WHERE workflow=:w
               AND owner IS NOT NULL AND expires>clock_timestamp()) RETURNING id"""),
                args,
            ):
                await failure(db, msg.event, Failure.INVESTIGATE)
        if outcome == "duplicate":
            await db.execute(
                text("""UPDATE workflow_outbox SET phase='done' WHERE id=:id
    AND phase IN ('publishing','published')"""),
                args,
            )


def engine_url(s: Sessions) -> Any:
    return s.kw["bind"].url


async def observe(cfg: Settings, uid: UUID, stop: bool = False) -> None:
    e = engine_for(cfg)
    try:
        async with e.begin() as conn:
            await conn.execute(
                text("""INSERT INTO factory_workers(id,heartbeat) VALUES (:id,clock_timestamp())
    ON CONFLICT(id) DO UPDATE SET heartbeat=clock_timestamp(),
    stopped=CASE WHEN :stop THEN clock_timestamp() ELSE NULL END"""),
                dict(id=uid, stop=stop),
            )
    finally:
        await e.dispose()


def serve(app: Any, cfg: Settings, key: bytes, crash: UUID | None) -> None:
    from celery.signals import worker_ready  # type: ignore[import-untyped]

    uid = uuid4()
    end = threading.Event()

    def pulse() -> None:
        while not end.is_set():
            try:
                asyncio.run(observe(cfg, uid))
            except Exception:
                pass
            end.wait(5)

    def ready(**kwargs: Any) -> None:
        threading.Thread(target=pulse, daemon=True).start()
        print("ready", uid, flush=True)

    worker_ready.connect(ready, weak=False)

    def task(self: Any, body: str) -> None:
        req = self.request
        if (
            not isinstance(body, str)
            or len(body) > 2048
            or any((req.callbacks, req.errbacks, req.chain, req.chord))
        ):
            return
        try:
            msg = Message.model_validate_json(body)
            if req.id != str(msg.id):
                return
            from factory.telemetry import span

            with span("workflow.delivery", msg.id):
                asyncio.run(consume(cfg, uid, key, msg, crash))
            print("processed", msg.id, flush=True)
        except Exception:
            print("delivery unavailable", flush=True)

    app.task(bind=True, name="factory.advance", shared=False)(task)
    app.finalize()
    for name in list(app.tasks):
        if name != "factory.advance":
            app.tasks.pop(name)
    logging.disable(logging.CRITICAL)
    try:
        app.worker_main(
            [
                "--quiet",
                "worker",
                "--pool=solo",
                "--concurrency=1",
                "-Q",
                QUEUE,
                "--without-mingle",
                "--without-gossip",
                "--without-heartbeat",
                "--hostname",
                f"factory-{uid}@local",
            ]
        )
    finally:
        end.set()
        asyncio.run(observe(cfg, uid, True))
