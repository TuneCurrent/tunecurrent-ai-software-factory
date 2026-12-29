"""Trusted local control plane. No instructions are accepted from the transport."""

import argparse
import asyncio
import re
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import async_sessionmaker

from factory.config.settings import Settings
from factory.database import engine_for
from factory.workers.broker import app_for, broker_host, credential
from factory.workers.dispatch import publish, submit
from factory.workers.reliability import cancel, redeliver
from factory.workers.service import serve
from factory.workflows.operator import CommandRecord, authenticate
from factory.workflows.read import detail
from scripts.workflow import pricing


def settings(name: str | None) -> tuple[Settings, bytes]:
    cfg = Settings()
    if name:
        if not re.fullmatch("plan_[a-f0-9]{32}", name):
            raise ValueError
        return Settings(
            postgres_db=name,
            postgres_port=55437,
            postgres_password=cfg.test_password,
            postgres_host="127.0.0.1",
        ), bytes.fromhex(credential(True))
    if (cfg.postgres_host, cfg.postgres_port, cfg.postgres_db, str(cfg.ollama_url).rstrip("/")) != (
        broker_host(False),
        55436,
        "factory",
        f"http://{broker_host(False)}:11434",
    ):
        raise ValueError
    return cfg, authenticate()


async def control(args: argparse.Namespace, cfg: Settings, key: bytes, app: Any) -> None:
    engine = engine_for(cfg)
    sessions = async_sessionmaker(engine)
    try:
        if args.mode == "cancel":
            if not args.workflow or not args.command:
                raise ValueError
            async with sessions.begin() as db:
                print(await cancel(db, args.workflow, args.command))
        elif args.mode == "redeliver":
            async with sessions.begin() as db:
                await redeliver(db, args.event)
        elif args.mode == "publish":
            for _ in range(16):
                if not await publish(sessions, app, key):
                    break
        else:
            async with sessions.begin() as db:
                t = pricing()
                cmd = None
                if args.mode == "resume":
                    cmd = CommandRecord.model_validate_json(args.decision)
                    t = (await detail(db, cmd.decision.gate.workflow)).task
                elif args.workflow:
                    t = t.model_copy(update={"workflow_id": args.workflow})
                msg = await submit(db, t, key, cmd)
            print(msg.model_dump_json())
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "mode", choices=["worker", "publish", "start", "resume", "cancel", "redeliver"]
    )
    parser.add_argument("--test-db")
    parser.add_argument("--workflow", type=UUID)
    parser.add_argument("--decision")
    parser.add_argument("--event", type=UUID)
    parser.add_argument("--command", type=UUID)
    parser.add_argument("--crash-after-review", type=UUID)
    args = parser.parse_args()
    cfg, key = settings(args.test_db)
    app = app_for(bool(args.test_db))
    if args.mode == "worker":
        serve(app, cfg, key, args.crash_after_review)
    else:
        asyncio.run(control(args, cfg, key, app))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        raise SystemExit("Distributed command unavailable") from None
