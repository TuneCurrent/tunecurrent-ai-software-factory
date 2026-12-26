"""Local operator trust boundary. No API routes, model tools or command parameters."""

import asyncio
import json
import os
import stat
import threading
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from factory.jobs import Jobs
from factory.models.patches import PatchRow
from factory.models.test_jobs import Execution
from factory.patching.models import Proposal, sha
from factory.patching.service import Sessions, current, decode, read, verify
from factory.patching.synthetic import FILE, ORIGINAL, fixture, specification
from factory.patching.validate import unified
from factory.sandbox.docker import HOME, Unsafe
from factory.sandbox.models import Strict
from factory.testing.runtime import LIMITS, PATCH_HASH, Outcome, definition, execute

ROOT = HOME / ".config/tunecurrent/executions"


def canonical(obj: object) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


class Permit(Strict):
    authorization: UUID
    job: UUID
    binding: str
    expires: datetime


def operator(row: Execution) -> Permit:
    path = ROOT / f"{row.id}.json"
    if path.resolve(strict=True) != path:
        raise Unsafe
    info = ROOT.stat()
    if info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise Unsafe
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_mode & 0o077
            or info.st_nlink != 1
            or info.st_size > 4096
        ):
            raise Unsafe
        raw = os.read(fd, 4097).strip()
    finally:
        os.close(fd)
    permit = Permit.model_validate_json(raw)
    if (
        permit.model_dump_json().encode() != raw
        or permit.job != row.id
        or permit.binding != row.binding
        or permit.expires <= datetime.now(UTC)
        or permit.authorization.version != 4
    ):
        raise Unsafe
    return permit


def plan(p: Proposal, variant: str) -> dict[str, object]:
    if variant not in ("original", "patched") or p.repository != "example/pricing":
        raise Unsafe
    return dict(
        proposal=str(p.proposal_id),
        digest=p.digest(),
        revision=str(p.revision_id),
        task=p.task_digest,
        repository=p.repository,
        base=p.base_sha,
        snapshot=str(p.snapshot_id),
        definition=definition(),
        variant=variant,
        source=sha(ORIGINAL) if variant == "original" else PATCH_HASH,
    )


def binding(p: Proposal, variant: str) -> str:
    return sha(canonical(plan(p, variant)).encode())


async def proposal(db: AsyncSession, uid: UUID) -> Proposal:
    record = await db.get(PatchRow, uid)
    if record is None:
        raise Unsafe
    return decode(record)


async def materialize(db: AsyncSession, p: Proposal, variant: str) -> bytes:
    await Jobs(db).get(p.job_id, lock=True)
    spec = await current(db, p.key())
    LIMITS.check_budget(spec.resources)
    with TemporaryDirectory() as tmp:
        manager = fixture(Path(tmp).resolve())
        if spec != specification(p.job_id, manager.policy.grants[0]):
            raise Unsafe
        with manager._materialize(p.key(), spec, (FILE,)) as snapshot:
            if os.listdir(snapshot.path) != [FILE]:
                raise Unsafe
            source = read(snapshot, p.key(), spec)
            verify(p, spec, source)
            if source != {FILE: ORIGINAL}:
                raise Unsafe
            data, _ = unified(p.draft.edits[0], source[FILE])
            if sha(data) != PATCH_HASH or p.files[0].proposed != PATCH_HASH:
                raise Unsafe
            return ORIGINAL if variant == "original" else data


async def load(db: AsyncSession, uid: UUID) -> tuple[Execution, Proposal]:
    row = await db.get(Execution, uid, with_for_update=True)
    if row is None:
        raise Unsafe
    p = await proposal(db, row.proposal)
    if row.binding != binding(p, row.variant):
        raise Unsafe
    return row, p


async def request(db: AsyncSession, uid: UUID, p: Proposal, variant: str) -> Execution:
    await materialize(db, p, variant)
    row = Execution(
        id=uid,
        proposal=p.proposal_id,
        phase="pending",
        variant=variant,
        binding=binding(p, variant),
    )
    db.add(row)
    await db.flush()
    return row


async def check(db: AsyncSession, row: Execution, p: Proposal) -> Permit:
    if row.phase != "pending":
        raise Unsafe
    grant = operator(row)
    if await db.scalar(
        text("select 1 from bounded_jobs where permit_id=:a"), {"a": grant.authorization}
    ):
        raise Unsafe
    await materialize(db, p, row.variant)
    if grant != operator(row):
        raise Unsafe
    return grant


async def reserve(s: Sessions, uid: UUID) -> None:
    async with s.begin() as db:
        row, p = await load(db, uid)
        grant = await check(db, row, p)
        row.reserved_at = datetime.now(UTC)
        row.permit_id = grant.authorization
        row.permit = grant.model_dump_json()
        row.phase = "preparing"


class Evidence(Strict):
    job: UUID
    authorization: UUID | None
    binding: str
    permit_hash: str
    started: datetime
    ended: datetime
    result: Outcome


def seal(row: Execution, start: datetime, out: Outcome) -> None:
    if row.evidence is not None:
        raise Unsafe
    if row.phase == "cancelling" and out.cleanup != "unknown":
        out = out.model_copy(update={"status": "cancelled"})
    row.phase = "uncertain" if out.cleanup == "unknown" else "done"
    row.evidence = Evidence(
        job=row.id,
        authorization=row.permit_id,
        binding=row.binding,
        permit_hash=sha((row.permit or "").encode()),
        started=row.reserved_at or start,
        ended=datetime.now(UTC),
        result=out,
    ).model_dump_json()
    row.checksum = sha(row.evidence.encode())
    review(row)


def review(row: Execution) -> dict[str, object]:
    raw = row.evidence
    if not raw or sha(raw.encode()) != row.checksum:
        raise Unsafe
    e = Evidence.model_validate_json(raw)
    out = e.result
    if row.permit:
        grant = Permit.model_validate_json(row.permit)
        if (grant.authorization, grant.job, grant.binding) != (
            row.permit_id,
            row.id,
            row.binding,
        ):
            raise Unsafe
    elif out.status != "cancelled" or row.permit_id is not None:
        raise Unsafe
    if (
        e.model_dump_json() != raw
        or e.job != row.id
        or e.binding != row.binding
        or e.authorization != row.permit_id
        or (row.reserved_at is not None and e.started != row.reserved_at)
        or e.ended < e.started
        or e.permit_hash != sha((row.permit or "").encode())
        or row.phase != ("uncertain" if out.cleanup == "unknown" else "done")
        or (out.cleanup == "unknown") != (out.status == "cleanup_uncertain")
        or not 0 <= out.captured <= LIMITS.output_bytes
        or (out.code is not None and not 0 <= out.code <= 255)
    ):
        raise Unsafe
    if out.status in ("passed", "failed") and (
        out.cleanup != "removed"
        or out.captured != 77
        or not out.verified
        or out.truncated
        or out.code is None
        or not 10 <= out.code <= 15
        or (out.code == 10) != (out.status == "passed")
    ):
        raise Unsafe
    return dict(
        evidence=e.model_dump(mode="json"),
        sha256=row.checksum,
        duration=(e.ended - e.started).total_seconds(),
        counts=out.counts(),
    )


async def cancel(s: Sessions, uid: UUID) -> None:
    async with s.begin() as db:
        row, _ = await load(db, uid)
        if row.phase == "pending":
            seal(row, datetime.now(UTC), Outcome(status="cancelled", cleanup="not_created"))
        elif row.phase in ("preparing", "running"):
            row.phase = "cancelling"
        else:
            raise Unsafe


async def run(s: Sessions, uid: UUID, *, recover: bool = False) -> None:
    # A distinct connection holds this interlock across the short committed transitions.
    async with s.begin() as owner:
        if not await owner.scalar(text("select pg_try_advisory_xact_lock(140014)")):
            raise Unsafe
        start = datetime.now(UTC)
        unknown = Outcome(status="cleanup_uncertain", cleanup="unknown")
        if recover:
            async with s.begin() as db:
                row, _ = await load(db, uid)
                if row.phase not in ("preparing", "running", "cancelling"):
                    raise Unsafe
                seal(row, start, unknown)
            return
        await reserve(s, uid)
        out = Outcome(status="rejected", cleanup="not_created")
        stop = threading.Event()
        try:
            async with s.begin() as db:
                row, p = await load(db, uid)
                if row.phase == "cancelling":
                    return
                if row.phase != "preparing" or operator(row).model_dump_json() != row.permit:
                    raise Unsafe
                data = await materialize(db, p, row.variant)
                if operator(row).model_dump_json() != row.permit:
                    raise Unsafe
                row_permit = row.permit
                row.phase = "running"
            out = unknown
            loop = asyncio.get_running_loop()

            async def recheck() -> bool:
                async with s.begin() as db:
                    latest, target = await load(db, uid)
                    if latest.phase != "running" or latest.permit != row_permit:
                        return False
                    await Jobs(db).get(target.job_id, lock=True)
                    await current(db, target.key())
                    return operator(latest).model_dump_json() == latest.permit

            def authorized() -> bool:
                try:
                    return asyncio.run_coroutine_threadsafe(recheck(), loop).result(timeout=5)
                except Exception:
                    return False

            task = asyncio.create_task(asyncio.to_thread(execute, uid, data, stop, authorized))
            try:
                while not task.done():
                    await asyncio.wait([task], timeout=0.2)
                    if not task.done():
                        async with s.begin() as db:
                            if (await load(db, uid))[0].phase != "running":
                                stop.set()
            finally:
                stop.set()
                out = await asyncio.shield(task)
        finally:
            async with s.begin() as db:
                row, _ = await load(db, uid)
                seal(row, start, out)
