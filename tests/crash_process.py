"""Disposable child. Exit only after a mock review committed on the tmpfs database."""

import asyncio
import os
import re
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import async_sessionmaker

from factory.config.settings import Settings
from factory.database import engine_for
from factory.llm.client import OllamaClient
from factory.patching.synthetic import fixture
from factory.workflows.checkpoint import Saver, pool
from factory.workflows.nodes import Factory
from factory.workflows.operator import CommandRecord
from factory.workflows.recovery import Durable
from factory.workflows.runner import run
from factory.workflows.state import Input
from factory.workflows.store import owned
from scripts.review import mock


class ExitAfterCommit(Saver):
    async def aput_writes(
        self, config: Any, writes: Any, task_id: str, task_path: str = ""
    ) -> None:
        if any(
            k == "payload" and '"stage":"resolve_review"' in v and '"assessment":null' not in v
            for k, v in writes
        ):
            os._exit(87)
        await super().aput_writes(config, writes, task_id, task_path)


async def main() -> None:
    name, task, command = sys.argv[1:]
    if not re.fullmatch("plan_[a-f0-9]{32}", name):
        raise ValueError
    cfg = Settings(
        postgres_host="127.0.0.1",
        postgres_port=55437,
        postgres_db=name,
        postgres_password=Settings().test_password,
    )
    engine = engine_for(cfg)
    s = async_sessionmaker(engine)
    t = Input.model_validate_json(task)
    with TemporaryDirectory() as tmp:
        async with (
            OllamaClient(cfg, transport=httpx.MockTransport(mock)) as client,
            pool(engine.url) as pg,
            owned(s, t) as lease,
        ):
            adapter = Factory(s, fixture(Path(tmp).resolve()), client, 512)
            await run(
                Durable(adapter, lease, generate=True),
                ExitAfterCommit(pg, lease),
                t,
                b"x" * 32,
                cmd=CommandRecord.model_validate_json(command),
            )


if __name__ == "__main__":
    asyncio.run(main())
