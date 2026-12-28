"""Explicit local operator actions only. Each invocation is bound to one patch."""

import argparse
import asyncio
import json

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from factory.config.settings import Settings
from factory.database import engine_for
from factory.integrations.github import REPO, Reader, config
from factory.integrations.music import (
    BINDING,
    BODY,
    EXPECTED_COMMIT,
    EXPORT,
    PATCH,
    PLAN,
    REFERENCE,
    REVIEW,
    RID,
    SUMMARY,
    TASK,
    files,
)
from factory.integrations.publication import Blocked
from factory.integrations.publisher import STAGES, Publisher, credential
from factory.integrations.storage import BUCKET, client, verify
from scripts.artifacts import export
from scripts.draft_check import verified_target
from scripts.music_validation import BASE

PARAMS = dict(
    id=PLAN.operation, repo=RID, base=BASE, task=TASK, patch=PATCH, review=REVIEW, binding=BINDING
)
PIN = """exists(select 1 from github_connection where repo_id=:repo and repository=:name
 and status='connected' and sha=:base)"""
LINK = """exists(select 1 from artifact_references r join artifact_exports e on e.id=r.operation
 join artifact_objects o on o.object_key=r.object_key where r.id=:ref and e.id=:upload
 and e.phase='committed' and e.object_key=:key and o.object_key=:key and o.bucket=:bucket
 and e.source=:source and e.digest=:digest and e.representation=:body)"""
BOUND = dict(
    PARAMS,
    name=REPO,
    ref=REFERENCE,
    upload=EXPORT,
    key=SUMMARY.key(),
    bucket=BUCKET,
    source=SUMMARY.source,
    digest=SUMMARY.digest,
    body=SUMMARY.data().decode(),
)


async def reserve(e: AsyncEngine) -> tuple[int, str]:
    async with e.begin() as db:
        row = (
            await db.execute(
                text(
                    """insert into draft_publications
  (id,repo_id,base_sha,revision,patch,review,binding,phase,epoch,expires)
  select :id,:repo,:base,:task,:patch,:review,:binding,'reserved',1,now()+interval '180 seconds'
  where """
                    + PIN
                    + " and "
                    + LINK
                    + """
  on conflict(id) do update set epoch=draft_publications.epoch+1, expires=excluded.expires
  where draft_publications.epoch<5 and draft_publications.expires<=clock_timestamp()
  and draft_publications.binding=excluded.binding and draft_publications.review=excluded.review
  and draft_publications.phase in ('reserved','tree','commit','branch','draft')
  returning epoch,phase"""
                ),
                BOUND,
            )
        ).first()
        if not row:
            raise Blocked("not_claimable")
        return row.epoch, row.phase


async def advance(
    e: AsyncEngine, epoch: int, phase: str, next_phase: str, number: int | None = None
) -> None:
    stages = ("reserved", *STAGES, "complete")
    if next_phase != "investigate" and (
        next_phase not in stages
        or phase not in stages
        or stages.index(next_phase) < stages.index(phase)
    ):
        raise Blocked("transition")
    async with e.begin() as db:
        if not await db.scalar(
            text(
                """update draft_publications set phase=:new,number=:number
   where id=:id and binding=:binding and epoch=:epoch and phase=:phase and review=:review
   and expires>clock_timestamp() and """
                + PIN
                + " and "
                + LINK
                + " returning id"
            ),
            dict(BOUND, new=next_phase, number=number, phase=phase, epoch=epoch),
        ):
            raise Blocked("lost_claim")


async def operate(
    e: AsyncEngine, action: str, approval: str, *, use_existing: bool = False
) -> None:
    if action != "cancel":
        files()
    if action == "inspect":
        print(
            json.dumps(
                dict(
                    binding=BINDING,
                    expected_commit=EXPECTED_COMMIT,
                    operation=str(PLAN.operation),
                    review=json.loads(REVIEW),
                    proposed=BODY,
                    publication_authorized=False,
                )
            )
        )
        return
    if approval != BINDING:
        raise Blocked("approval_required")
    if action == "cancel":
        async with e.begin() as db:
            if not await db.scalar(
                text("""update draft_publications set phase='cancelled'
    where id=:id and binding=:binding and phase not in ('complete','cancelled')
    returning id"""),
                PARAMS,
            ):
                raise Blocked("not_active")
        return
    if await verified_target(e, Reader(config())) != PLAN.target:
        raise Blocked("target")
    storage = client()
    if action == "export":
        await export(async_sessionmaker(e), storage, EXPORT, music_review=True)
        return
    if action != "publish" or not verify(storage, SUMMARY):
        raise Blocked("storage")
    remote = Publisher(credential(use_existing=use_existing))
    epoch, phase = await reserve(e)

    async def guard(stage: str) -> None:
        nonlocal phase
        await advance(e, epoch, phase, stage)
        phase = stage

    try:
        async with asyncio.timeout(140):
            number = await remote.publish(guard, phase)
            await advance(e, epoch, phase, "complete", number)
            print("Verified draft", number)
    except Blocked as exc:
        if not str(exc).startswith("remote_uncertain") and str(exc) not in (
            "lost_claim",
            "forbidden_403_contents_write",
            "forbidden_403_pull_requests_write",
            "remote_rejected_401",
            "remote_rejected_403",
            "rate_limited",
        ):
            await advance(e, epoch, phase, "investigate")
        raise


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["inspect", "export", "publish", "cancel"])
    parser.add_argument("--approve", default="")
    parser.add_argument("--use-existing-pat", action="store_true")
    args = parser.parse_args()
    if args.use_existing_pat and args.action != "publish":
        parser.error("--use-existing-pat requires publish")
    e = engine_for(Settings())
    try:
        await operate(e, args.action, args.approve, use_existing=args.use_existing_pat)
    finally:
        await e.dispose()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Blocked as exc:
        raise SystemExit(str(exc)) from None
    except Exception:
        raise SystemExit("unavailable or ambiguous, inspect before recovery") from None
