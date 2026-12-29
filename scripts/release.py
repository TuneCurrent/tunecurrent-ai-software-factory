"""Pinned operator-only release. Default invocation can only inspect."""

import argparse
import asyncio
import re
from typing import Any
from uuid import UUID

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from factory.config.settings import Settings
from factory.database import engine_for
from factory.integrations.github import REPO, URL, config
from factory.integrations.music import (
    PATCH,
    PLAN,
    RECEIPT,
    REFERENCE,
    REVIEW_HASH,
    RID,
    SUMMARY,
    TREE,
    files,
)
from factory.integrations.publisher import BRANCH, COMMIT, ROOT
from factory.integrations.storage import client, verify
from factory.releases import Approval, Denied, Merge, decide, fence, key, request
from scripts.music_validation import BASE
from scripts.publish import BOUND, LINK

TARGET = Merge(
    kind="merge",
    publication=PLAN.operation,
    repo_id=RID,
    repository="TuneCurrent/tunecurrent-ai-music-feedback",
    number=1,
    head=COMMIT,
    base=BASE,
    patch=PATCH,
    tests=RECEIPT,
    review=REVIEW_HASH,
    reference=REFERENCE,
)
PR = "/pulls/1"


def require(ok: bool) -> None:
    if not ok:
        raise Denied


async def read(h: httpx.AsyncClient, path: str) -> Any:
    async with h.stream("GET", ROOT + path) as r:
        require(r.status_code == 200)
        data = bytearray()
        async for b in r.aiter_bytes():
            data.extend(b)
            require(len(data) <= 1048576)
        return httpx.Response(200, content=bytes(data)).json()


def identity(p: Any) -> None:
    for side, sha, ref in (("head", COMMIT, BRANCH), ("base", BASE, "main")):
        r = p[side]
        require(
            r["repo"]["id"] == RID
            and r["repo"]["full_name"] == REPO
            and r["sha"] == sha
            and r["ref"] == ref
        )
    require(p["number"] == 1 and p["changed_files"] == 2 and p["commits"] == 1)


async def inspect(h: httpx.AsyncClient) -> str:
    p = await read(h, PR)
    identity(p)
    branch = await read(h, "/branches/main")
    changed = await read(h, PR + "/files")
    require(
        len(changed) == 2
        and {x["filename"]: x["sha"] for x in changed}
        == {
            "app/services/audio_validation.py": "d839dbd465012738e8eb12f491428e3b40f84c28",
            "tests/unit/test_audio_validation.py": "7c386feca092946c5485ebc9a992f56786568312",
        }
    )
    if p["merged"] is True:
        sha = p["merge_commit_sha"]
        require(bool(re.fullmatch("[0-9a-f]{40}", sha)))
        c = await read(h, "/git/commits/" + sha)
        require(
            c["sha"] == sha
            and [x["sha"] for x in c["parents"]] == [BASE, COMMIT]
            and c["tree"]["sha"] == TREE
        )
        return str(sha)
    require(branch["commit"]["sha"] == BASE and branch["protected"] is True)
    checks = await read(h, "/commits/" + COMMIT + "/check-runs")
    reviews = await read(h, PR + "/reviews")
    protection = await read(h, "/branches/main/protection")
    required = protection["required_status_checks"]
    require(set(required["contexts"]) <= {x["name"] for x in checks["check_runs"]})
    require(len(reviews) < 30)
    require(
        protection["required_status_checks"]["strict"] is True
        and checks["total_count"] == len(checks["check_runs"]) > 0
        and all(x["conclusion"] == "success" for x in checks["check_runs"])
        and any(x["state"] == "APPROVED" and x["commit_id"] == COMMIT for x in reviews)
        and not any(x["state"] == "CHANGES_REQUESTED" for x in reviews)
    )
    for _ in range(3):
        p = await read(h, PR)
        identity(p)
        if p["mergeable"] is not None:
            break
        await asyncio.sleep(1)
    require(
        p["state"] == "open"
        and p["draft"] is False
        and p["mergeable"] is True
        and p["mergeable_state"] == "clean"
    )
    return ""


async def evidence(e: AsyncEngine) -> None:
    async with e.connect() as db:
        require(
            bool(
                await db.scalar(
                    text(
                        """select true from draft_publications where id=:id and
 repo_id=:repo and phase='complete' and number=1 and binding=:binding and review=:review
 and patch=:patch and revision=:task and base_sha=:base and """
                        + LINK
                    ),
                    BOUND,
                )
            )
        )
    files()
    require(verify(client(), SUMMARY))


async def merge(e: AsyncEngine, h: httpx.AsyncClient, a: Approval, k: bytes, recover: bool) -> None:
    require(a.target == TARGET)
    if not recover:
        await evidence(e)
        require(not await inspect(h))
        await decide(e, k, a.id, a.checksum(), "consumed")
        await evidence(e)
        require(not await inspect(h))
        await fence(e, a, k, "reserved", "dispatched")
        try:
            from factory.telemetry import span

            with span("github.merge", a.id):
                await h.put(ROOT + PR + "/merge", json={"sha": COMMIT, "merge_method": "merge"})
        except httpx.HTTPError:
            pass
    sha = await inspect(h)
    require(bool(sha))
    await fence(e, a, k, "dispatched", "verified", sha)


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action", choices=["inspect", "approved", "rejected", "revoked", "merge", "recover"]
    )
    parser.add_argument("--id", type=UUID)
    parser.add_argument("--digest")
    args = parser.parse_args()
    e = engine_for(Settings())
    k = key()
    try:
        async with httpx.AsyncClient(
            base_url=URL,
            trust_env=False,
            timeout=6,
            headers={"Authorization": "Bearer " + config().get_secret_value()},
        ) as h:
            if args.action in ("approved", "rejected", "revoked"):
                if args.action == "approved":
                    await evidence(e)
                    require(not await inspect(h))
                await decide(e, k, args.id, args.digest, args.action)
                return
            if args.action == "inspect":
                await evidence(e)
                a = await request(e, k, TARGET)
                print(a.body(), a.checksum(), flush=True)
                sha = await inspect(h)
                if sha:
                    await decide(e, k, a.id, a.checksum(), "superseded")
                    print("externally merged", sha)
                return
            async with e.connect() as db:
                body = await db.scalar(
                    text("select body from release_approvals where id=:id"), dict(id=args.id)
                )
            a = Approval.model_validate_json(body)
            require(a.checksum() == args.digest)
            await merge(e, h, a, k, args.action == "recover")
    finally:
        await e.dispose()


if __name__ == "__main__":
    from factory.telemetry import configure

    configure("operator")
    try:
        asyncio.run(asyncio.wait_for(main(), 90))
    except Exception as exc:
        import traceback

        print(
            type(exc).__name__,
            [(x.name, x.lineno) for x in traceback.extract_tb(exc.__traceback__)][-6:],
        )
        raise SystemExit(1) from None
