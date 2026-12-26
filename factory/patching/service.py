"""Trusted operator flow only. No execution, application or repository write API."""

from dataclasses import dataclass
from datetime import UTC, datetime
from time import monotonic
from uuid import UUID

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from factory.contracts import Approval, Specification
from factory.jobs import Jobs
from factory.llm.client import OllamaClient
from factory.models.patches import PatchRow
from factory.models.tasks import TaskRevision
from factory.patching.models import Changes, Metrics, PatchError, Proposal, sha
from factory.patching.prompt import request_for
from factory.patching.validate import parse, permitted, validate
from factory.repositories.workspace import Manager, Snapshot, TaskKey
from factory.tasks import Tasks, checked_spec

type Sessions = async_sessionmaker[AsyncSession]


@dataclass
class Trace:
    metrics: Metrics | None = None
    validated: bool = False
    persisted: bool = False


async def current(db: AsyncSession, key: TaskKey) -> Specification:
    rows = await Tasks(db).revisions(key.job_id, 1, 0)
    if rows:
        row, state = rows[0]
        if (row.id, row.number, row.digest) == (
            key.revision_id,
            key.number,
            key.digest,
        ) and state.state in (Approval.pending, Approval.approved):
            spec = checked_spec(row)
            permitted(spec)
            return spec
    raise PatchError("stale_task")


def read(snapshot: Snapshot, key: TaskKey, spec: Specification) -> dict[str, bytes]:
    snapshot.require_active()
    m = snapshot.manifest
    if (
        m.task != key
        or key.digest != spec.digest()
        or spec.job_id != key.job_id
        or (m.repository, m.base_sha) != (spec.repository, spec.base_sha)
        or not m.execution_not_authorized
    ):
        raise PatchError("snapshot_binding")
    source = {path: snapshot.read(path) for path in spec.paths}
    if tuple(sorted((path, sha(raw)) for path, raw in source.items())) != m.files:
        raise PatchError("source_hash")
    return source


def verify(proposal: Proposal, spec: Specification, source: dict[str, bytes]) -> None:
    if (
        proposal.repository != spec.repository
        or proposal.base_sha != spec.base_sha
        or proposal.task_digest != spec.digest()
        or proposal.job_id != spec.job_id
        or proposal.sources != tuple(sorted((p, sha(b)) for p, b in source.items()))
        or (proposal.origin == "mock") != (proposal.model_digest is None)
    ):
        raise PatchError("provenance")
    expected = validate(proposal.draft, spec, source)
    if expected.model_dump() != proposal.model_dump(include=set(Changes.model_fields)):
        raise PatchError("diff_integrity")


def decode(row: PatchRow) -> Proposal:
    if sha(row.content.encode()) != row.proposal_digest:
        raise PatchError("record_integrity")
    try:
        result = Proposal.model_validate_json(row.content)
    except ValueError:
        raise PatchError("invalid_record") from None
    if result.canonical() != row.content or (
        result.proposal_id,
        result.job_id,
        result.revision_id,
        result.task_digest,
        result.base_sha,
        result.created_at,
    ) != (row.id, row.job_id, row.revision_id, row.digest, row.base_sha, row.created_at):
        raise PatchError("record_binding")
    return result


async def _insert(db: AsyncSession, proposal: Proposal) -> None:
    stmt = (
        insert(PatchRow)
        .values(
            id=proposal.proposal_id,
            job_id=proposal.job_id,
            revision_id=proposal.revision_id,
            digest=proposal.task_digest,
            base_sha=proposal.base_sha,
            content=proposal.canonical(),
            proposal_digest=proposal.digest(),
            created_at=proposal.created_at,
        )
        .on_conflict_do_nothing()
        .returning(PatchRow.id)
    )
    if await db.scalar(stmt) is None:
        prior = await db.get(PatchRow, proposal.proposal_id)
        if prior is None or decode(prior) != proposal:
            raise PatchError("proposal_conflict")


async def generate(
    sessions: Sessions,
    manager: Manager,
    key: TaskKey,
    proposal_id: UUID,
    client: OllamaClient,
    limit: int,
    trace: Trace,
    *,
    synthetic: bool = False,
) -> Proposal:
    async with sessions.begin() as db:
        spec = await current(db, key)
        if await db.get(PatchRow, proposal_id):
            raise PatchError("proposal_conflict")
    async with manager.checkout(sessions, key, spec.paths) as snapshot:
        source = read(snapshot, key, spec)
        request = request_for(spec, source, limit)
        digest = None if client.injected_transport else await client.model_digest()
        start = monotonic()
        response = await client.generate(request)
        trace.metrics = Metrics(
            wall_seconds=monotonic() - start,
            load_ns=response.load_duration,
            prompt_eval_ns=response.prompt_eval_duration,
            eval_ns=response.eval_duration,
            prompt_tokens=response.prompt_eval_count,
            output_tokens=response.eval_count,
            tokens_per_second=response.tokens_per_second,
        )
        if response.done_reason != "stop":
            raise PatchError("truncated")
        changes = validate(parse(response.response, spec), spec, source)
        if synthetic:
            from factory.patching.synthetic import confirm

            confirm(changes, source)
        if digest and await client.model_digest() != digest:
            raise PatchError("model_changed")
        proposal = Proposal(
            **changes.model_dump(),
            proposal_id=proposal_id,
            job_id=key.job_id,
            revision_id=key.revision_id,
            revision_number=key.number,
            task_digest=key.digest,
            repository=spec.repository,
            base_sha=spec.base_sha,
            snapshot_id=snapshot.manifest.snapshot_id,
            sources=snapshot.manifest.files,
            origin="mock" if client.injected_transport else "ollama",
            model_digest=digest,
            metrics=trace.metrics,
            created_at=datetime.now(UTC),
        )
        if len(proposal.canonical().encode()) > 98304:
            raise PatchError("record_size")
        # Reopen the pinned Git tree independently of the original workspace.
        with manager._materialize(key, spec, spec.paths) as fresh:
            if read(fresh, key, spec) != source:
                raise PatchError("source_changed")
        async with sessions.begin() as db:
            await Jobs(db).get(key.job_id, lock=True)
            if await current(db, key) != spec:
                raise PatchError("task_changed")
            manager.policy.authorize(spec, spec.paths)
            verify(proposal, spec, read(snapshot, key, spec))
            trace.validated = True
            await _insert(db, proposal)
        trace.persisted = True
        return proposal


async def review(sessions: Sessions, manager: Manager, proposal_id: UUID) -> tuple[Proposal, bool]:
    async with sessions.begin() as db:
        record = await db.get(PatchRow, proposal_id)
        if record is None:
            raise PatchError("not_found")
        proposal = decode(record)
        row = await db.get(TaskRevision, proposal.revision_id)
        if row is None or row.number != proposal.revision_number:
            raise PatchError("revision_mismatch")
        spec = checked_spec(row)
    with manager._materialize(proposal.key(), spec, spec.paths) as snap:
        verify(proposal, spec, read(snap, proposal.key(), spec))
    async with sessions.begin() as db:
        try:
            await current(db, proposal.key())
        except PatchError as exc:
            if str(exc) != "stale_task":
                raise
            return proposal, False
    return proposal, True
