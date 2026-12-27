"""Pricing-only adapters. No execution, mutation of approvals or permit interface."""

from sqlalchemy import select

from factory.llm.client import OllamaClient
from factory.models.patches import PatchRow
from factory.models.plans import Proposal as PlanRow
from factory.models.reviews import CodeReview
from factory.models.test_jobs import Execution
from factory.patching import service as patches
from factory.patching.models import PatchError, sha
from factory.patching.synthetic import specification
from factory.planning import service as plans
from factory.planning.models import Binding
from factory.planning.validate import ordered
from factory.repositories.workspace import Manager, TaskKey
from factory.reviewing import service as reviews
from factory.reviewing.evidence import Facts, Integrity, aggregate
from factory.workflows.graph import Stale, Uncertain
from factory.workflows.state import Decision, Ref, Result, Stage, State


def key(s: State) -> TaskKey:
    t = s.task
    return TaskKey(t.job_id, t.revision.id, t.number, t.revision.digest)


class Factory:
    def __init__(
        self, sessions: patches.Sessions, manager: Manager, client: OllamaClient, limit: int
    ):
        self.sessions = sessions
        self.manager = manager
        self.client = client
        self.limit = limit

    async def check(self, s: State) -> None:
        async with self.sessions.begin() as db:
            try:
                spec = await patches.current(db, key(s))
            except PatchError as exc:
                if str(exc) == "stale_task":
                    raise Stale from None
                raise
            grant = self.manager.policy.authorize(spec, spec.paths)
            if (
                spec != specification(s.task.job_id, grant)
                or spec.repository != s.task.repository
                or spec.base_sha != s.task.base_sha
            ):
                raise Integrity
            with self.manager._materialize(key(s), spec, spec.paths) as snap:
                patches.read(snap, key(s), spec)
            if s.plan:
                row = await db.get(PlanRow, s.plan.id)
                if not row or sha(row.content.encode()) != s.plan.digest:
                    raise Integrity
                checked = await plans.review(db, row.id)
                plan = checked.plan
                if (
                    checked.status not in ("proposed", "accepted_for_review")
                    or plan.references
                    or (
                        plan.plan_id,
                        plan.job_id,
                        plan.revision_id,
                        plan.revision_number,
                        plan.task_digest,
                        plan.repository,
                        plan.base_sha,
                    )
                    != (
                        row.id,
                        s.task.job_id,
                        s.task.revision.id,
                        s.task.number,
                        s.task.revision.digest,
                        s.task.repository,
                        s.task.base_sha,
                    )
                    or row.content != plan.model_dump_json()
                    or ordered(plan.proposal, spec, 0) != plan.proposal.steps
                ):
                    raise Integrity
        if s.patch:
            await self.facts(s)

    async def facts(self, s: State) -> Facts:
        if not s.patch:
            raise Integrity
        async with self.sessions.begin() as db:
            f, p, status = await aggregate(db, s.patch.id)
        if status == "stale":
            raise Stale
        if (
            status != "current"
            or p.key() != key(s)
            or s.patch.digest != p.digest()
            or (
                s.snapshot != p.snapshot_id
                or s.task.selected_patch
                and s.task.selected_patch != s.patch
            )
        ):
            raise Integrity
        if any(c.result.cleanup == "unknown" for c in f.controls):
            raise Uncertain
        if s.evidence_digest and s.evidence_digest != f.digest():
            raise Integrity
        if s.original or s.patched:
            if len(f.controls) != 2:
                raise Integrity
            for variant, ref in (("original", s.original), ("patched", s.patched)):
                if not ref or not any(
                    c.id == ref.id
                    and c.checksum == ref.digest
                    and c.variant == variant
                    and c.expected
                    and c.result.cleanup == "removed"
                    and (
                        c.origin == "live"
                        or self.client.injected_transport
                        and c.origin == "simulated"
                    )
                    for c in f.controls
                ):
                    raise Integrity
        return f

    async def evidence(self, s: State, decision: Decision) -> State | None:
        f = await self.facts(s)
        found = {c.id: c for c in f.controls}
        refs = []
        for uid in (decision.original, decision.patched):
            if uid not in found:
                async with self.sessions.begin() as db:
                    row = await db.get(Execution, uid)
                    if row and row.proposal != f.proposal_id:
                        raise Integrity
                return None
            refs.append(Ref(id=uid, digest=found[uid].checksum))
        result = s.change(original=refs[0], patched=refs[1], evidence_digest=f.digest())
        await self.facts(result)
        return result

    async def resolve_plan(self, s: State) -> tuple[State, Result]:
        uid = s.operation("resolve_plan")
        async with self.sessions.begin() as db:
            row = await db.get(PlanRow, uid)
            if row is None:
                row = await db.scalar(
                    select(PlanRow)
                    .where(
                        PlanRow.revision_id == s.task.revision.id,
                        PlanRow.review_status != "rejected",
                    )
                    .order_by(PlanRow.created_at.desc(), PlanRow.id)
                    .limit(1)
                )
            ref = Ref(id=row.id, digest=sha(row.content.encode())) if row else None
        outcome: Result = "reused"
        if not ref:
            if s.task.mode == "reuse":
                return s, "absent"
            binding = Binding(
                plan_id=uid,
                job_id=s.task.job_id,
                revision_id=s.task.revision.id,
                revision_number=s.task.number,
                task_digest=s.task.revision.digest,
            )
            plan = await plans.propose(self.sessions, self.client, binding, self.limit)
            ref = Ref(id=uid, digest=sha(plan.model_dump_json().encode()))
            outcome = "generated"
        updated = s.change(plan=ref)
        await self.check(updated)
        return updated, outcome

    async def resolve_patch(self, s: State) -> tuple[State, Result]:
        selected = s.task.selected_patch
        uid = selected.id if selected else s.operation("resolve_patch")
        async with self.sessions.begin() as db:
            exists = await db.get(PatchRow, uid) is not None
        if not exists:
            if selected or not s.plan:
                raise Integrity
            await patches.generate(
                self.sessions,
                self.manager,
                key(s),
                uid,
                self.client,
                self.limit,
                patches.Trace(),
                synthetic=True,
            )
        p, fresh = await patches.review(self.sessions, self.manager, uid)
        if not fresh:
            raise Stale
        updated = s.change(patch=Ref(id=uid, digest=p.digest()), snapshot=p.snapshot_id)
        await self.facts(updated)
        return updated, "reused" if exists else "generated"

    async def resolve_review(self, s: State, final: bool) -> tuple[State, Result]:
        if not s.patch or not s.original or not s.patched or not s.evidence_digest:
            raise Integrity
        f = await self.facts(s)
        selected = s.task.selected_review
        uid = selected.id if selected else s.operation("resolve_review")
        async with self.sessions.begin() as db:
            exists = await db.get(CodeReview, uid) is not None
        if not exists:
            if selected or final:
                raise Integrity
            await reviews.generate(self.sessions, self.client, s.patch.id, uid, self.limit)
        async with self.sessions.begin() as db:
            row = await db.get(CodeReview, uid)
            if row is None:
                raise Integrity
            r, state = await reviews.inspect(db, row)
        ref = Ref(id=uid, digest=r.digest())
        if state != "current":
            raise Stale
        if (
            r.facts != f
            or r.evidence_digest != s.evidence_digest
            or selected
            and ref != selected
            or final
            and s.review != ref
            or (r.origin == "mock") != self.client.injected_transport
        ):
            raise Integrity
        return s.change(review=ref, assessment=r.opinion.assessment), (
            "verified" if final else "reused" if exists else "generated"
        )

    async def perform(self, s: State, name: Stage) -> tuple[State, Result]:
        if name == "resolve_plan":
            return await self.resolve_plan(s)
        if name == "resolve_patch":
            return await self.resolve_patch(s)
        if name in ("resolve_review", "finalize_advisory_review"):
            return await self.resolve_review(s, name == "finalize_advisory_review")
        if name == "verify_test_evidence":
            await self.facts(s)
        return s, "verified"
