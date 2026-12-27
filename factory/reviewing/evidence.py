"""Reconstruct only the audited synthetic repository. No workload entry points."""

import subprocess
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from factory.jobs import MissingRecord
from factory.models.patches import PatchRow
from factory.models.plans import Proposal as PlanRow
from factory.models.tasks import TaskRevision
from factory.models.test_jobs import Execution
from factory.patching.models import FileChange, PatchError, Proposal, sha
from factory.patching.service import current, decode, read, verify
from factory.patching.synthetic import FILE, confirm, fixture, specification
from factory.planning.models import Strict
from factory.planning.service import review as inspect_plan
from factory.planning.validate import ordered
from factory.repositories.policy import Grant
from factory.sandbox.models import Policy
from factory.tasks import checked_spec
from factory.testing import jobs
from factory.testing.runtime import LIMITS, Outcome, definition

# Historical jobs have no origin column. Only externally witnessed checksums attest live runs.
WITNESSED = {
    "5df57e0ceb4d8ec744133a4989af38c9874370ed85a59c58a38226ad37063217",
    "301ee9f4a58939ee54de96ec4ff7029a9b2f155f13e83bb3828a16d437d92b60",
}


class Integrity(Exception):
    pass


class Control(Strict):
    id: UUID
    variant: str
    checksum: str
    origin: Literal["live", "simulated", "unverified"]
    result: Outcome
    counts: tuple[int, int, int] | None
    seconds: float
    expected: bool


class Facts(Strict):
    proposal_id: UUID
    proposal_digest: str
    revision: UUID
    number: int
    task_digest: str
    repository: str
    base: str
    snapshot: UUID
    objective: str
    criteria: tuple[str, ...]
    plan_id: UUID | None
    plan_digest: str | None
    files: tuple[FileChange, ...]
    diff_hash: str
    added: int
    removed: int
    syntax_valid: Literal[True] = True
    controls: tuple[Control, ...]
    definition: str
    policy: str
    harness: str
    limits: Policy
    proposed_at: datetime
    limitation: str = (
        "Synthetic pricing only. Five integer cases cannot establish general correctness."
    )

    def digest(self) -> str:
        return sha(jobs.canonical(self.model_dump(mode="json")).encode())


def control(row: Execution, p: Proposal) -> Control:
    if row.proposal != p.proposal_id or jobs.binding(p, row.variant) != row.binding:
        raise Integrity
    jobs.review(row)
    if not row.evidence or not row.checksum:
        raise Integrity
    e = jobs.Evidence.model_validate_json(row.evidence)
    counts = e.result.counts()
    return Control(
        id=row.id,
        variant=row.variant,
        checksum=row.checksum,
        origin="live"
        if row.checksum in WITNESSED
        else "simulated"
        if p.origin == "mock"
        else "unverified",
        result=e.result,
        counts=counts,
        seconds=(e.ended - e.started).total_seconds(),
        expected=counts == ((0, 5, 0) if row.variant == "original" else (5, 0, 0)),
    )


async def aggregate(db: AsyncSession, uid: UUID) -> tuple[Facts, Proposal, str]:
    record = await db.get(PatchRow, uid)
    if record is None:
        raise MissingRecord
    p = decode(record)
    revision = await db.get(TaskRevision, p.revision_id)
    if not revision or revision.number != p.revision_number:
        raise Integrity
    spec = checked_spec(revision)
    state = "current"
    try:
        await current(db, p.key())
    except PatchError as err:
        if str(err) != "stale_task":
            raise Integrity from None
        state = "stale"
    if p.repository != "example/pricing" or spec.paths != (FILE,):
        raise Integrity
    expected = Grant(
        "example/pricing", Path("unused"), "c8632403bf6a1f9fd0d5f466a601f356b3f6c2a9", (FILE,)
    )
    if spec != specification(p.job_id, expected):
        raise Integrity
    try:
        with TemporaryDirectory() as tmp:
            manager = fixture(Path(tmp).resolve())
            if spec != specification(p.job_id, manager.policy.grants[0]):
                raise Integrity
            with manager._materialize(p.key(), spec, (FILE,)) as snap:
                src = read(snap, p.key(), spec)
                verify(p, spec, src)
                confirm(p, src)
    except (OSError, subprocess.SubprocessError):
        state = "unverified"
    plan = await db.scalar(
        select(PlanRow)
        .where(PlanRow.revision_id == p.revision_id)
        .order_by(PlanRow.created_at.desc(), PlanRow.id)
        .limit(1)
    )
    if plan:
        checked = (await inspect_plan(db, plan.id)).plan
        if (
            checked.plan_id,
            checked.job_id,
            checked.revision_id,
            checked.task_digest,
            checked.base_sha,
            checked.repository,
            checked.revision_number,
        ) != (
            plan.id,
            p.job_id,
            p.revision_id,
            p.task_digest,
            p.base_sha,
            p.repository,
            p.revision_number,
        ):
            raise Integrity
        ordered(checked.proposal, spec, len(checked.references))
    rows = (
        await db.scalars(
            select(Execution)
            .where(Execution.proposal == uid, Execution.phase.in_(("done", "uncertain")))
            .order_by(Execution.id)
            .limit(9)
        )
    ).all()
    if len(rows) > 8:
        raise Integrity
    controls = tuple(control(r, p) for r in rows)
    meta = definition()
    facts = Facts(
        proposal_id=uid,
        proposal_digest=p.digest(),
        revision=p.revision_id,
        number=p.revision_number,
        task_digest=spec.digest(),
        repository=spec.repository,
        base=p.base_sha,
        snapshot=p.snapshot_id,
        objective=spec.objective,
        criteria=spec.acceptance_criteria,
        plan_id=plan.id if plan else None,
        plan_digest=sha(plan.content.encode()) if plan else None,
        files=p.files,
        diff_hash=p.diff_hash,
        added=p.added,
        removed=p.removed,
        controls=controls,
        definition=str(meta["name"]),
        policy=str(meta["policy"]),
        harness=str(meta["harness"]),
        limits=LIMITS,
        proposed_at=p.created_at,
    )
    return facts, p, state
