from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from time import monotonic
from typing import Literal
from uuid import UUID

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from factory.contracts import Digest
from factory.jobs import Jobs
from factory.llm.client import OllamaClient
from factory.models.reviews import CodeReview
from factory.patching.models import Metrics, sha
from factory.patching.service import Sessions
from factory.planning.models import Strict
from factory.reviewing.draft import Draft, parse, request
from factory.reviewing.evidence import Facts, Integrity, aggregate
from factory.testing.jobs import canonical


class Record(Strict):
    id: UUID
    version: Literal["review-v1"] = "review-v1"
    facts: Facts
    evidence_digest: Digest
    opinion: Draft
    origin: Literal["mock", "ollama"]
    model: Literal["qwen4:latest"] = "qwen4:latest"
    model_digest: Digest | None
    metrics: Metrics
    created: datetime
    requires_human_review: Literal[True] = True
    execution_not_authorized: Literal[True] = True
    merge_not_authorized: Literal[True] = True
    deployment_not_authorized: Literal[True] = True

    def content(self) -> str:
        return canonical(self.model_dump(mode="json"))

    def digest(self) -> str:
        return sha(self.content().encode())


def decode(row: CodeReview) -> Record:
    r = Record.model_validate_json(row.content)
    if (
        r.id,
        r.created,
        r.facts.proposal_id,
        r.facts.revision,
        r.facts.task_digest,
        r.digest(),
        r.content(),
        r.facts.digest(),
        r.model_digest is None,
    ) != (
        row.id,
        row.created_at,
        row.proposal_id,
        row.revision_id,
        row.digest,
        row.checksum,
        row.content,
        r.evidence_digest,
        r.origin == "mock",
    ):
        raise Integrity
    parse(r.opinion.model_dump_json(), r.facts)
    return r


async def inspect(db: AsyncSession, row: CodeReview) -> tuple[Record, str]:
    r = decode(row)
    f, p, state = await aggregate(db, row.proposal_id)
    if p.job_id != row.job_id:
        raise Integrity
    if f != r.facts:
        if f.model_copy(
            update={
                "controls": r.facts.controls,
                "plan_id": r.facts.plan_id,
                "plan_digest": r.facts.plan_digest,
            }
        ) != r.facts or any(c not in f.controls for c in r.facts.controls):
            raise Integrity
        state = "stale"
    return r, state


async def save(db: AsyncSession, r: Record, job: UUID) -> None:
    await Jobs(db).get(job, lock=True)
    facts, p, state = await aggregate(db, r.facts.proposal_id)
    if (
        state != "current"
        or p.job_id != job
        or facts != r.facts
        or facts.digest() != r.evidence_digest
    ):
        raise Integrity
    parse(r.opinion.model_dump_json(), facts)
    stmt = (
        insert(CodeReview)
        .values(
            id=r.id,
            created_at=r.created,
            job_id=job,
            revision_id=facts.revision,
            digest=facts.task_digest,
            proposal_id=facts.proposal_id,
            content=r.content(),
            checksum=r.digest(),
        )
        .on_conflict_do_nothing()
        .returning(CodeReview.id)
    )
    if await db.scalar(stmt) is None:
        prior = await db.get(CodeReview, r.id)
        if prior is None or decode(prior) != r:
            raise Integrity


async def generate(
    s: Sessions,
    client: OllamaClient,
    uid: UUID,
    rid: UUID,
    limit: int,
    *,
    commit: Callable[[AsyncSession, Record], Awaitable[None]] | None = None,
) -> Record:
    async with s.begin() as db:
        if await db.get(CodeReview, rid):
            raise Integrity
        f, p, state = await aggregate(db, uid)
        if state != "current":
            raise Integrity
    mock = client.injected_transport
    if not mock and (
        len(f.controls) != 2
        or {c.variant for c in f.controls if c.origin == "live" and c.expected}
        != {"original", "patched"}
    ):
        raise Integrity
    req = request(f, p.diff, limit)
    digest = None if mock else await client.model_digest()
    start = monotonic()
    response = await client.generate(req)
    elapsed = monotonic() - start
    if response.done_reason != "stop" or (digest and digest != await client.model_digest()):
        raise Integrity
    opinion = parse(response.response, f)
    r = Record(
        id=rid,
        facts=f,
        evidence_digest=f.digest(),
        opinion=opinion,
        origin="mock" if mock else "ollama",
        model_digest=digest,
        created=datetime.now(UTC),
        metrics=Metrics(
            wall_seconds=elapsed,
            load_ns=response.load_duration,
            prompt_eval_ns=response.prompt_eval_duration,
            eval_ns=response.eval_duration,
            prompt_tokens=response.prompt_eval_count,
            output_tokens=response.eval_count,
            tokens_per_second=response.tokens_per_second,
        ),
    )
    async with s.begin() as db:
        if commit:
            await Jobs(db).get(p.job_id, lock=True)
            await commit(db, r)
        await save(db, r, p.job_id)
    return r
