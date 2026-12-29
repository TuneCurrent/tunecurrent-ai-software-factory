import asyncio
import sys
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from factory.config.settings import Settings
from factory.database import engine_for
from factory.integrations.github import Failure, check
from factory.telemetry import publish_probe, register
from factory.workers.broker import app_for

NAME = "factory.candidate"


async def process(e: AsyncEngine, event: UUID, attempt: int) -> None:
    async with e.connect() as db:
        if not await db.scalar(
            text("""select true from github_outbox
   where event=:id and attempt=:attempt and phase='published' and due>clock_timestamp()"""),
            dict(id=event, attempt=attempt),
        ):
            return
    try:
        info = await check(e)
    except Failure:
        async with e.begin() as db:
            await db.execute(
                text("""update github_outbox set phase='unavailable'
   where event=:id and attempt=:attempt and phase='published' and due>clock_timestamp()"""),
                dict(id=event, attempt=attempt),
            )
        return
    async with e.begin() as db:
        params = dict(id=event, attempt=attempt, r=info["repo_id"], c=uuid4())
        if await db.scalar(
            text("""update github_outbox set phase='done'
  where event=:id and attempt=:attempt and phase='published' and due>clock_timestamp() and exists
  (select 1 from github_inbox where id=:id and repo_id=:r) returning event"""),
            params,
        ):
            await db.execute(
                text("""insert into github_candidates(id,event,status)
   values(:c,:id,'pending_review')"""),
                params,
            )


async def run(app: Any, event: UUID | None = None, attempt: int = 0) -> None:
    e = engine_for(Settings())
    try:
        if event:
            await process(e, event, attempt)
            return
        await publish_probe(app, e)
        async with e.begin() as db:
            row = (
                await db.execute(
                    text("""update github_outbox set phase='published',
    attempt=attempt+1,due=now()+interval '60 seconds' where event=(
    select event from github_outbox where phase!='done' and attempt<3 and due<=now()
    order by created limit 1 for update skip locked) returning event, attempt""")
                )
            ).first()
        if row:
            app.send_task(
                NAME,
                args=[str(row.event), row.attempt],
                task_id=str(row.event),
                queue="factory.maintenance",
                retry=False,
            )
            print("published", row.event)
    finally:
        await e.dispose()


def main() -> None:
    app = app_for(False)

    def candidate(event: str, attempt: int) -> None:
        if type(attempt) is int and 1 <= attempt <= 3:
            asyncio.run(run(app, UUID(event), attempt))

    app.task(name=NAME, shared=False)(candidate)
    register(app)
    if sys.argv[1] == "worker":
        for k in list(app.tasks):
            if k not in (NAME, "factory.probe"):
                del app.tasks[k]
        app.worker_main(
            [
                "worker",
                "-Q",
                "factory.maintenance",
                "--pool=solo",
                "--without-gossip",
                "--without-mingle",
                "--without-heartbeat",
            ]
        )
    elif sys.argv[1] == "publish":
        asyncio.run(run(app))


if __name__ == "__main__":
    main()
