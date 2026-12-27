"""No expiry. Lost responses and abandoned slots block subsequent inference."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from contextvars import ContextVar
from uuid import uuid4

from sqlalchemy import text

from factory.config.settings import Settings
from factory.database import engine_for
from factory.workflows.store import Lease, Lost

current_lease: ContextVar[Lease | None] = ContextVar("current_lease", default=None)


@asynccontextmanager
async def reserve(cfg: Settings | None, seconds: float) -> AsyncIterator[None]:
    if cfg is None:
        yield
        return
    from factory.llm.client import InferenceBusy

    engine = engine_for(cfg)
    attempt = uuid4()
    try:
        async with asyncio.timeout(seconds):
            while True:
                async with engine.begin() as conn:
                    await conn.execute(text("SELECT pg_advisory_xact_lock(180001)"))
                    lease = current_lease.get()
                    if lease and not await conn.scalar(
                        text("""SELECT 1 FROM workflow_ownership
                      WHERE workflow=:w AND epoch=:e AND owner=:o AND expires>clock_timestamp()
                      FOR UPDATE"""),
                        lease.params,
                    ):
                        raise Lost
                    status = await conn.scalar(
                        text("SELECT phase FROM factory_inference WHERE phase!='done' LIMIT 1")
                    )
                    if status == "ambiguous":
                        raise InferenceBusy("Investigation required")
                    if not status:
                        await conn.execute(
                            text("INSERT INTO factory_inference(id,phase) VALUES (:a,'active')"),
                            dict(a=attempt),
                        )
                        break
                await asyncio.sleep(0.1)
        result = "ambiguous"
        try:
            yield
            result = "done"
        finally:
            async with engine.begin() as conn:
                await conn.execute(
                    text("""UPDATE factory_inference SET phase=:result,finished=clock_timestamp()
       WHERE id=:a AND phase='active'"""),
                    dict(a=attempt, result=result),
                )
    finally:
        await engine.dispose()
