"""Explicit operator-only exports of pinned sources."""

import asyncio
import os
import sys
from hashlib import sha256
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from factory.config.settings import Settings
from factory.database import engine_for
from factory.integrations.storage import BUCKET, PREFIX, Conflict, Summary, client, put, verify
from factory.models.reviews import CodeReview
from factory.reviewing.service import inspect
from factory.workflows.read import detail

W = UUID("81ab14dd-1d38-4f96-b864-b9aaf133e31d")
R = UUID("0b85ba7c-7160-564a-a731-2f367cb328da")
FIX = UUID("687e807e-2ec2-4d48-981a-4e12d043fced")
Sessions = async_sessionmaker[AsyncSession]


async def source(db: AsyncSession, fixture: bool) -> Summary:
    if fixture:
        return Summary(
            source=FIX,
            digest=sha256(b"synthetic evaluation v1: passed").hexdigest(),
            kind="evaluation",
            outcome="passed",
        )
    w = await detail(db, W)
    row = await db.get(CodeReview, R)
    if row is None or w.artifact != R or w.status != "completed_review_only" or w.stale:
        raise Conflict
    r, state = await inspect(db, row)
    if (
        state != "current"
        or r.digest() != "05b2a656d0c928ba57bbdd4b50af0f277308b55419c3161ad788ffc9d2a8409e"
    ):
        raise Conflict
    return Summary(source=R, digest=r.digest(), kind="review", outcome="review_only")


async def export(
    s: Sessions,
    c: Any,
    op: UUID,
    fixture: bool = False,
    crash: bool = False,
    *,
    music_review: bool = False,
    evaluation: UUID | None = None,
) -> None:
    from factory.integrations.music import EXPORT, REFERENCE, SUMMARY, files

    music = op == EXPORT
    if music and not music_review:
        raise Conflict
    if music:
        if fixture or crash:
            raise Conflict
        files()
    async with s.begin() as db:
        if evaluation:
            if music or fixture or crash:
                raise Conflict
            report = await db.scalar(
                text("""select body from factory_reports where
             id=:uid and kind='evaluations' and mode='live'"""),
                dict(uid=evaluation),
            )
            if not report:
                raise Conflict
            import json

            payload = json.loads(report)
            a = Summary(
                source=evaluation,
                digest=sha256(report.encode()).hexdigest(),
                kind="evaluation",
                outcome="failed" if payload["blocking"] else "passed",
            )
        else:
            a = SUMMARY if music else await source(db, fixture)
        args = dict(
            id=op,
            w=None if fixture or music or evaluation else W,
            src=a.source,
            d=a.digest,
            k=a.key(),
            n=len(a.data()),
            body=a.data().decode(),
        )
        epoch = await db.scalar(
            text("""insert into artifact_exports
  (id,workflow,source,digest,object_key,size,representation,phase,epoch,expires,result)
 values (:id,:w,:src,:d,:k,:n,:body,'uploading',1,clock_timestamp()+interval '25 seconds','pending')
  on conflict(id) do update set epoch=artifact_exports.epoch+1,phase='uploading',
  expires=excluded.expires where artifact_exports.phase in ('retry','uploading')
  and artifact_exports.epoch<3 and artifact_exports.expires<=clock_timestamp()
  and artifact_exports.representation=excluded.representation
  and artifact_exports.source=excluded.source and artifact_exports.digest=excluded.digest
  and artifact_exports.object_key=excluded.object_key
  and artifact_exports.workflow is not distinct from excluded.workflow returning epoch"""),
            args,
        )
        if not epoch:
            raise Conflict
    print(op, epoch, a.key(), len(a.data()), a.digest, flush=True)
    guard = """ where id=:id and phase='uploading' and epoch=:epoch
 and expires>clock_timestamp() and representation=:body and object_key=:k"""
    args.update(epoch=epoch)
    phase = "committed"
    try:
        if epoch > 1 and verify(c, a):
            result = "reconciled"
        else:
            async with s.begin() as db:
                if not await db.scalar(
                    text("select true from artifact_exports" + guard + " for update"), args
                ):
                    raise Conflict
            result = put(c, a)
            if fixture and crash and result == "created":
                os._exit(73)
            if not verify(c, a):
                raise Conflict
    except Conflict:
        phase, result = "investigate", "integrity"
    except Exception:
        phase, result = "retry" if epoch < 3 else "investigate", "remote_uncertain"
    async with s.begin() as db:
        if not await db.scalar(
            text(
                """update artifact_exports set phase=:phase,result=:result,
  expires=clock_timestamp()+interval '5 seconds' * epoch"""
                + guard
                + " returning id"
            ),
            dict(args, phase=phase, result=result),
        ):
            raise Conflict
        if phase == "committed":
            params = dict(
                args, h=sha256(a.data()).hexdigest(), b=BUCKET, r=REFERENCE if music else uuid4()
            )
            await db.execute(
                text("""insert into artifact_objects(object_key,sha256,bucket,media,retention)
   values(:k,:h,:b,'application/json','operator_hold') on conflict do nothing"""),
                params,
            )
            if not await db.scalar(
                text("""insert into artifact_references(id,operation,object_key)
   select :r,:id,object_key from artifact_objects where object_key=:k and sha256=:h and bucket=:b
   returning id"""),
                params,
            ):
                raise Conflict
            print(params["r"])
    print(phase, result)
    if phase != "committed":
        raise Conflict


async def inventory(s: Sessions, c: Any) -> None:
    from datetime import UTC, datetime

    async with s.begin() as db:
        known = dict(
            (r.object_key, r)
            for r in (
                await db.execute(
                    text("""
  select distinct on (e.object_key) e.object_key,e.representation,r.id from artifact_exports e
  left join artifact_references r on r.operation=e.id
  order by e.object_key,r.id nulls last limit 101""")
                )
            )
        )
    if len(known) > 100:
        print("partial inventory - metadata limit")
        return
    page = c.list_objects_v2(Bucket=BUCKET, Prefix=PREFIX, MaxKeys=100)
    for item in page["Contents"] if "Contents" in page else []:
        k = item["Key"]
        row = known.pop(k, None)
        if row is None:
            import re

            print(
                "unknown"
                if not re.fullmatch(
                    "factory/v1/(development|acceptance)/(review|workflow|evaluation|evidence)/sha256/[0-9a-f]{64}[.]json",
                    k,
                )
                else "grace"
                if (datetime.now(UTC) - item["LastModified"]).days < 30
                else "unreferenced"
            )
            continue
        a = Summary.model_validate_json(row.representation)
        try:
            print(
                k,
                ("referenced" if row.id else "pending")
                if k == a.key() and verify(c, a)
                else "missing",
            )
        except Conflict:
            print("conflict")
    if not page.get("IsTruncated"):
        for row in known.values():
            print("missing" if row.id else "pending")
    else:
        print("partial inventory")


async def main() -> None:
    engine = engine_for(Settings())
    s = async_sessionmaker(engine)
    try:
        cmd = sys.argv[1]
        if cmd == "cancel":
            async with s.begin() as db:
                await db.execute(
                    text("""update artifact_exports set phase='cancelled',result='inspect_orphan'
     where id=:id and phase in ('uploading','retry')"""),
                    {"id": UUID(sys.argv[2])},
                )
        elif cmd == "inventory":
            await inventory(s, client())
        elif cmd in ("review", "crash", "recover"):
            op = UUID(sys.argv[2]) if len(sys.argv) > 2 else uuid4()
            if cmd == "recover" and len(sys.argv) != 3:
                raise ValueError
            await export(s, client(), op, cmd != "review", cmd == "crash")
        else:
            raise ValueError
    finally:
        await engine.dispose()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as exc:
        sys.exit(type(exc).__name__)
