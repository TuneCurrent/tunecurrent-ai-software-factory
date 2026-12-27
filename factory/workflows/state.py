"""Only identifiers, digests and bounded enums cross the checkpoint boundary."""

from datetime import UTC, datetime
from typing import Literal, Self, get_args
from uuid import UUID, uuid5

from pydantic import Field, model_validator

from factory.contracts import Digest
from factory.patching.models import sha
from factory.planning.models import Strict

type Stage = Literal[
    "validate_task",
    "resolve_plan",
    "await_plan_review",
    "resolve_patch",
    "await_patch_review",
    "await_test_evidence",
    "verify_test_evidence",
    "resolve_review",
    "finalize_advisory_review",
]
STAGES: tuple[Stage, ...] = get_args(Stage.__value__)
type Status = Literal[
    "created",
    "running",
    "waiting_for_plan_review",
    "waiting_for_patch_review",
    "waiting_for_test_evidence",
    "waiting_for_operator_investigation",
    "stale",
    "rejected",
    "failed",
    "cancelled",
    "completed_review_only",
]
type Code = Literal[
    "integrity",
    "stale_task",
    "database",
    "timeout",
    "cancelled",
    "cleanup_unknown",
    "missing_evidence",
    "operator_stopped",
    "invalid_response",
    "stage_error",
    "inference_unavailable",
]
type Result = Literal[
    "verified", "generated", "reused", "absent", "acknowledged", "supplied", "missing", "stopped"
]
GATES: dict[Stage, Status] = {
    "await_plan_review": "waiting_for_plan_review",
    "await_patch_review": "waiting_for_patch_review",
    "await_test_evidence": "waiting_for_test_evidence",
}


class Ref(Strict):
    id: UUID
    digest: Digest


class Input(Strict):
    workflow_id: UUID
    job_id: UUID
    revision: Ref
    number: int = Field(ge=1, le=2147483647)
    repository: Literal["example/pricing"]
    base_sha: str = Field(pattern="^[0-9a-f]{40}$")
    mode: Literal["fresh", "reuse"]
    selected_patch: Ref | None = None
    selected_review: Ref | None = None

    @model_validator(mode="after")
    def selection(self) -> Self:
        if (self.mode == "reuse") != (self.selected_patch is not None) or (
            self.selected_review and self.mode != "reuse"
        ):
            raise ValueError("selection")
        return self


class Step(Strict):
    stage: Stage
    operation: UUID
    result: Result
    attempt: int = Field(ge=1, le=3)
    interrupt_id: str | None = Field(default=None, pattern="^[a-f0-9]{32}$")


class State(Strict):
    version: Literal["workflow-v1"] = "workflow-v1"
    task: Input
    stage: Stage = "validate_task"
    status: Status = "created"
    error: Code | None = None
    plan: Ref | None = None
    patch: Ref | None = None
    snapshot: UUID | None = None
    original: Ref | None = None
    patched: Ref | None = None
    review: Ref | None = None
    evidence_digest: Digest | None = None
    assessment: (
        Literal["no_blocking_findings", "changes_recommended", "insufficient_evidence"] | None
    ) = None
    history: tuple[Step, ...] = Field(default=(), max_length=9)
    created: datetime
    updated: datetime
    execution_not_authorized: Literal[True] = True
    merge_not_authorized: Literal[True] = True
    deployment_not_authorized: Literal[True] = True
    requires_human_review: Literal[True] = True

    def operation(self, stage: Stage) -> UUID:
        t = self.task
        return uuid5(t.workflow_id, f"{self.version}/{t.revision.id}/{t.revision.digest}/{stage}")

    def change(self, **changes: object) -> Self:
        return self.model_validate({**self.model_dump(), **changes})

    def record(self, name: Stage, result: Result, interrupt_id: str | None = None) -> Self:
        old = {x.stage: x for x in self.history}
        step = Step(
            stage=name,
            operation=self.operation(name),
            result=result,
            attempt=old[name].attempt + 1 if name in old else 1,
            interrupt_id=interrupt_id,
        )
        old[name] = step
        return self.change(stage=name, history=tuple(old.values()), updated=datetime.now(UTC))


class Gate(Strict):
    workflow: UUID
    stage: Stage
    revision: Ref
    artifact: Ref | None
    binding: Digest
    execution_not_authorized: Literal[True] = True


def gate(s: State, name: Stage) -> Gate:
    return Gate(
        workflow=s.task.workflow_id,
        stage=name,
        revision=s.task.revision,
        artifact=s.plan if name == "await_plan_review" else s.patch,
        binding=sha(s.model_dump_json().encode()),
    )


class Decision(Strict):
    gate: Gate
    interrupt_id: str = Field(pattern="^[0-9a-f]{32}$")
    action: Literal["continue", "stop", "supply"]
    original: UUID | None = None
    patched: UUID | None = None

    @model_validator(mode="after")
    def exact(self) -> Self:
        if self.action == "supply":
            if (
                self.gate.stage != "await_test_evidence"
                or not self.original
                or not self.patched
                or self.original == self.patched
            ):
                raise ValueError("evidence")
        elif (
            self.original
            or self.patched
            or (self.gate.stage == "await_test_evidence" and self.action == "continue")
        ):
            raise ValueError("decision")
        return self
