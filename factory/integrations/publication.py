"""Read-only draft preparation. No publication credentials or transport."""

from typing import Literal
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic import Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from factory.contracts import Digest
from factory.integrations.github import REPO
from factory.integrations.storage import BUCKET, Summary
from factory.models.reviews import CodeReview
from factory.planning.models import Strict
from factory.reviewing.service import inspect
from factory.workflows.read import detail


class Blocked(Exception):
    pass


class Evidence(Strict):
    repository: str = Field(pattern=r"^[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+$")
    base: str = Field(pattern="^[a-f0-9]{40}$")
    revision: UUID
    patch: Digest
    review: Digest
    tests: Digest
    reference: UUID
    passed: int = Field(gt=0)
    synthetic: bool = False


class Target(Strict):
    repository: str
    repo_id: int = Field(gt=0)
    base: str = Field(pattern="^[a-f0-9]{40}$")


class Preview(Strict):
    operation: UUID
    target: Target
    evidence: Evidence
    publication_authorized: Literal[False] = False

    def payload(self) -> dict[str, str | bool]:
        e = self.evidence
        if e.synthetic:
            return dict(
                title="[TEST ONLY] Draft contract rehearsal",
                head=f"factory/test-only/{self.operation}",
                base="main",
                draft=True,
                body=(
                    f"<!-- factory-test:{self.operation} -->\n"
                    f"Repository: {e.repository}\nBase: {e.base}\n"
                    "Simulated evidence only. No repository tests ran. Do not publish."
                ),
            )
        return dict(
            title=f"Draft change for revision {e.revision}",
            head=f"factory/{self.operation}",
            base="main",
            draft=True,
            body=(
                f"<!-- factory:{self.operation} -->\nHuman review required.\n\n"
                f"Base: `{e.base}`\nPatch: `{e.patch}`\n"
                f"Patched tests passed: {e.passed}\nEvidence: `{e.tests}`\n"
                f"Advisory review: `{e.review}`\nVerified artifact reference: `{e.reference}`"
            ),
        )


def prepare(e: Evidence, t: Target) -> Preview:
    if e.repository != t.repository:
        raise Blocked("repository_mismatch")
    if e.base != t.base:
        raise Blocked("base_changed")
    identity = f"factory/draft/v1/{t.repo_id}/{e.base}/{e.revision}/{e.patch}"
    if e.synthetic:
        identity = "test-only/" + identity
    return Preview(operation=uuid5(NAMESPACE_URL, identity), target=t, evidence=e)


class Remote(Strict):
    repository_id: int
    branch: str
    commit: str = Field(pattern="^[a-f0-9]{40}$")
    tree: str = Field(pattern="^[a-f0-9]{40}$")
    parent: str = Field(pattern="^[a-f0-9]{40}$")
    base: Literal["main"]
    marker: UUID
    draft: bool
    open: bool


def reconcile(
    p: Preview, expected_commit: str, expected_tree: str, results: list[Remote]
) -> Literal["matched", "investigate"]:
    if len(results) != 1:
        return "investigate"
    r = results[0]
    if (
        r.repository_id == p.target.repo_id
        and r.branch == p.payload()["head"]
        and r.commit == expected_commit
        and r.tree == expected_tree
        and r.parent == p.evidence.base
        and r.marker == p.operation
        and r.draft
        and r.open
    ):
        return "matched"
    return "investigate"


async def preflight(db: AsyncSession, workflow: UUID, reference: UUID) -> Preview:
    w = await detail(db, workflow)
    if w.status != "completed_review_only" or w.stale or w.recovery_required or not w.artifact:
        raise Blocked("workflow")
    row = await db.get(CodeReview, w.artifact)
    if not row:
        raise Blocked("review")
    review, state = await inspect(db, row)
    f = review.facts
    task = w.task
    if (
        state != "current"
        or review.origin != "ollama"
        or review.opinion.assessment != "no_blocking_findings"
        or task.repository != f.repository
        or task.base_sha != f.base
        or task.revision.id != f.revision
        or task.revision.digest != f.task_digest
        or task.number != f.number
        or task.workflow_id != workflow
        or not task.selected_patch
        or task.selected_patch.id != f.proposal_id
        or task.selected_patch.digest != f.proposal_digest
    ):
        raise Blocked("source_binding")
    controls = {c.variant: c for c in f.controls}
    if (
        len(f.controls) != 2
        or set(controls) != {"original", "patched"}
        or any(c.origin != "live" or not c.expected for c in f.controls)
    ):
        raise Blocked("test_evidence")
    counts = controls["patched"].counts
    if not counts or counts[1:] != (0, 0):
        raise Blocked("test_counts")
    summary = Summary(
        kind="review", source=review.id, digest=review.digest(), outcome="review_only"
    )
    if not await db.scalar(
        text("""select true from artifact_references r
 join artifact_exports e on e.id=r.operation and e.object_key=r.object_key
 join artifact_objects o on o.object_key=r.object_key
 where r.id=:ref and e.workflow=:workflow and e.source=:review and e.digest=:digest
 and e.phase='committed' and e.object_key=:key and o.sha256=:hash and o.bucket=:bucket
 and e.representation=:body and e.size=:size and o.media='application/json'"""),
        dict(
            ref=reference,
            workflow=workflow,
            review=review.id,
            digest=review.digest(),
            key=summary.key(),
            hash=summary.key().split("/")[-1][:-5],
            bucket=BUCKET,
            body=summary.data().decode(),
            size=len(summary.data()),
        ),
    ):
        raise Blocked("artifact_binding")
    pin = (
        await db.execute(
            text("""select repository,repo_id,sha from github_connection
 where repository=:repo and status='connected'"""),
            dict(repo=REPO),
        )
    ).one_or_none()
    if not pin:
        raise Blocked("repository_unavailable")
    return prepare(
        Evidence(
            repository=f.repository,
            base=f.base,
            revision=f.revision,
            patch=f.proposal_digest,
            review=review.digest(),
            tests=review.evidence_digest,
            reference=reference,
            passed=counts[0],
        ),
        Target(repository=pin.repository, repo_id=pin.repo_id, base=pin.sha),
    )
