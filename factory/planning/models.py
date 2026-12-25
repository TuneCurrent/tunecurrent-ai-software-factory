"""Only structured selections cross the model boundary. No free-form command fields."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator

from factory.contracts import Digest, Operation, Verification


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, hide_input_in_errors=True)


class Binding(Strict):
    plan_id: UUID
    job_id: UUID
    revision_id: UUID
    revision_number: int = Field(ge=1, le=2147483647)
    task_digest: Digest


class Citation(Strict):
    repository: str = Field(max_length=140)
    base_sha: str = Field(pattern="^[a-f0-9]{40}$")
    path: str = Field(min_length=1, max_length=256)
    start: int = Field(ge=1, le=262144)
    end: int = Field(ge=1, le=262144)
    chunk_id: UUID
    digest: Digest


StepID = Annotated[str, Field(pattern="^S([1-9]|1[0-2])$")]
PathName = Annotated[str, Field(min_length=1, max_length=256)]
Criterion = Annotated[int, Field(ge=1, le=16)]
SourceID = Annotated[int, Field(ge=1, le=4)]


class Step(Strict):
    id: StepID
    operation: Operation
    intent: Literal[
        "trace behavior",
        "inspect contracts",
        "identify dependencies",
        "check edge cases",
        "update implementation",
        "adjust validation",
        "add coverage",
        "revise documentation",
        "verify behavior",
        "check regressions",
        "review scope",
        "review evidence",
    ]
    paths: tuple[PathName, ...] = Field(min_length=1, max_length=32)
    depends_on: tuple[StepID, ...] = Field(max_length=11)
    criteria: tuple[Criterion, ...] = Field(min_length=1, max_length=16)
    verification: tuple[Verification, ...] = Field(min_length=1, max_length=5)
    sources: tuple[SourceID, ...] = Field(max_length=4)


class Draft(Strict):
    summary: Literal[
        "Assess existing behavior",
        "Propose a focused implementation change",
        "Strengthen verification",
        "Review a proposed change",
        "Improve documentation",
    ]
    steps: tuple[Step, ...] = Field(min_length=1, max_length=12)
    assumptions: tuple[
        Literal[
            "Stable interfaces",
            "Existing test coverage",
            "Fixed base revision",
            "Isolated fixtures",
            "Compatible dependencies",
        ],
        ...,
    ] = Field(min_length=1, max_length=5)
    risks: tuple[
        Literal[
            "Regression",
            "Incomplete context",
            "Scope mismatch",
            "Missing tests",
            "Compatibility",
            "Performance",
            "Data integrity",
        ],
        ...,
    ] = Field(min_length=1, max_length=7)
    requires_human_review: StrictBool = Field(json_schema_extra={"const": True})

    @field_validator("requires_human_review")
    @classmethod
    def mandatory(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Review required")
        return value


class Plan(Binding):
    origin: Literal["ollama", "injected_transport"]
    repository: str = Field(max_length=140)
    base_sha: str = Field(pattern="^[a-f0-9]{40}$")
    proposal: Draft
    references: tuple[Citation, ...] = Field(max_length=4)
    execution_not_authorized: Literal[True] = True
