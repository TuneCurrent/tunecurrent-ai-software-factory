"""Bounded snapshot reconciliation. No inbound listener or external writes."""

import argparse
import asyncio
import json
import re
from hashlib import sha256
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from factory.config.settings import Settings
from factory.database import engine_for
from factory.integrations.events import positive, record
from factory.integrations.github import REPO, Failure, Reader, config


def observation(
    repo: int, kind: str, identity: list[Any], number: int | None, sha: str | None, sender: int
) -> dict[str, Any]:
    digest = sha256(json.dumps(["poll-v1", repo, kind, identity]).encode()).hexdigest()
    return dict(
        repo=repo,
        kind=kind,
        action="observed",
        semantic=digest,
        num=number,
        sha=sha,
        sender=sender,
        synthetic=False,
    )


def observations(repo: int, kind: str, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result = []
    for item in items:
        if kind == "issues" and "pull_request" in item:
            continue
        if item["state"] != "open":
            raise Failure("state")
        number = positive(item["number"])
        author = positive(item["user"]["id"])
        if kind == "issues":
            sha = None
            fields = [item["updated_at"], item["title"], item.get("body")]
        else:
            sha = item["head"]["sha"]
            if not re.fullmatch("[a-f0-9]{40}", sha):
                raise Failure("head")
            fields = [sha]
        result.append(
            observation(
                repo,
                "issues" if kind == "issues" else "pull_request",
                [positive(item["id"]), number, *fields],
                number,
                sha,
                author,
            )
        )
    return result


async def poll(e: AsyncEngine, reader: Reader) -> dict[str, int]:
    async with e.connect() as db:
        pin = (
            await db.execute(
                text("select * from github_connection where repository=:r"), dict(r=REPO)
            )
        ).one_or_none()
    if not pin:
        raise Failure("run github-check first")
    try:
        snapshot = await reader.read(REPO, pin.repo_id, pin.actor, poll=True)
    except Failure as err:
        async with e.begin() as db:
            await db.execute(
                text("update github_connection set status=:s where id=:id"),
                dict(s=str(err), id=pin.id),
            )
        raise
    rows = snapshot["records"]
    sha = snapshot["sha"]
    if pin.sha != sha:
        rows.insert(
            0, observation(pin.repo_id, "push", ["main", pin.sha, sha], None, sha, pin.actor)
        )
    accepted = 0
    async with e.begin() as db:
        await db.execute(text("select pg_advisory_xact_lock(180002)"))
        available = 64 - int(
            await db.scalar(text("select count(*) from github_outbox where phase!='done'")) or 0
        )
        if available <= 0:
            return dict(observed=len(rows), accepted=0, deferred=len(rows))
        if not await db.scalar(
            text("""update github_connection set status='connected',verified=now(),
  remaining=:remaining,sha=:sha where id=:id and sha=:old and repo_id=:repo and actor=:actor
  returning id"""),
            dict(
                id=pin.id,
                old=pin.sha,
                sha=sha,
                remaining=snapshot["remaining"],
                repo=pin.repo_id,
                actor=pin.actor,
            ),
        ):
            raise Failure("concurrent_poll")
        for index, row in enumerate(rows):
            if accepted >= available:
                return dict(observed=len(rows), accepted=accepted, deferred=len(rows) - index)
            result = await record(db, row)
            accepted += result["status"] == "accepted"
    return dict(observed=len(rows), accepted=accepted)


async def main(watch: bool) -> None:
    e = engine_for(Settings())
    try:
        while True:
            print(await poll(e, Reader(config())), flush=True)
            if not watch:
                return
            from factory.workers.broker import app_for
            from scripts.events import run

            app = app_for(False)
            try:
                for _ in range(8):
                    await run(app)
            finally:
                app.close()
            await asyncio.sleep(300)
    finally:
        await e.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--watch", action="store_true")
    try:
        asyncio.run(main(parser.parse_args().watch))
    except Failure as err:
        raise SystemExit(str(err)) from None
    except Exception:
        raise SystemExit("poll unavailable") from None
