import os
import stat
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter

from factory.api.jobs import DB, Limit, Offset
from factory.api.reviews import Private
from factory.models.reviews import CodeReview
from factory.patching.models import PatchError
from factory.patching.service import current
from factory.planning.models import Strict
from factory.repositories.workspace import TaskKey
from factory.reviewing.evidence import Control, Integrity, aggregate
from factory.reviewing.service import inspect
from factory.workers.monitor import Monitor, monitor
from factory.workflows.read import Detail, detail, listing
from factory.workflows.state import STAGES, State

router = APIRouter(prefix="/api", route_class=Private)
REPORT = Path(".factory/workflow-report.json")


class Report(Strict):
    state: State
    stale: bool
    controls: tuple[Control, ...]
    resumable: None = None


def read_report() -> State | None:
    try:
        if REPORT.parent.is_symlink():
            raise Integrity
        fd = os.open(REPORT, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    try:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_mode & 0o077
            or info.st_size > 16384
            or info.st_nlink != 1
        ):
            raise Integrity
        s = State.model_validate_json(os.read(fd, 16385))
    finally:
        os.close(fd)
    if tuple(x.stage for x in s.history) != STAGES[: len(s.history)] or any(
        x.operation != s.operation(x.stage) for x in s.history
    ):
        raise Integrity
    if s.status == "completed_review_only" and (
        len(s.history) != len(STAGES)
        or not s.review
        or not s.original
        or not s.patched
        or not s.patch
    ):
        raise Integrity
    return s


@router.get("/workflows/report")
async def report(db: DB) -> Report | None:
    s = read_report()
    if not s:
        return None
    t = s.task
    stale = False
    try:
        spec = await current(db, TaskKey(t.job_id, t.revision.id, t.number, t.revision.digest))
        if (spec.base_sha, spec.repository) != (t.base_sha, t.repository):
            raise Integrity
    except PatchError:
        stale = True
    controls: tuple[Control, ...] = ()
    if s.patch:
        f, p, status = await aggregate(db, s.patch.id)
        if (p.job_id, p.revision_id, p.task_digest, p.base_sha, p.snapshot_id, p.digest()) != (
            t.job_id,
            t.revision.id,
            t.revision.digest,
            t.base_sha,
            s.snapshot,
            s.patch.digest,
        ):
            raise Integrity
        stale = stale or status != "current"
        if s.evidence_digest:
            if s.evidence_digest != f.digest():
                stale = True
            for variant, ref in (("original", s.original), ("patched", s.patched)):
                if not ref or not any(
                    c.id == ref.id and c.checksum == ref.digest and c.variant == variant
                    for c in f.controls
                ):
                    raise Integrity
            controls = f.controls
    if s.review:
        row = await db.get(CodeReview, s.review.id)
        if not row:
            raise Integrity
        r, status = await inspect(db, row)
        if (
            r.digest() != s.review.digest
            or r.evidence_digest != s.evidence_digest
            or r.opinion.assessment != s.assessment
        ):
            raise Integrity
        stale = stale or status != "current"
    return Report(state=s, stale=stale, controls=controls)


@router.get("/workflows")
async def workflows(db: DB, limit: Limit = 10, offset: Offset = 0) -> list[UUID]:
    return await listing(db, limit, offset)


@router.get("/workflows/{workflow}")
async def workflow(db: DB, workflow: UUID) -> Detail:
    return await detail(db, workflow)


@router.get("/workflows/{workflow}/operations")
async def operations(db: DB, workflow: UUID) -> Monitor:
    return await monitor(db, workflow)


@router.get("/workflows/{workflow}/timeline")
async def timeline(db: DB, workflow: UUID, offset: Offset = 0) -> list[dict[str, str]]:
    from sqlalchemy import text

    from factory.operations import TIMELINE

    rows = await db.execute(text(TIMELINE), dict(w=workflow, off=offset))
    return [{k: str(v) for k, v in r.items() if v is not None} for r in rows.mappings()]
