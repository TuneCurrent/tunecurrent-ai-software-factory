"""Data contracts only. Nothing here grants runtime authority."""

import hashlib
import json
import re
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator

from factory.retrieval.source import Revision, check_text

type Operation = Literal["read_code", "propose_patch", "run_tests", "request_review"]
type Verification = Literal["lint", "typecheck", "unit_tests", "integration_tests", "manual_review"]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Number = Annotated[StrictInt, Field(ge=1, le=2147483647)]
Criterion = Annotated[str, Field(min_length=1, max_length=500, pattern=r"\S")]


class Approval(StrEnum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"
    revoked = "revoked"
    superseded = "superseded"


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class Budget(Input):
    duration_seconds: StrictInt = Field(ge=1, le=3600)
    memory_mib: StrictInt = Field(ge=64, le=4096)
    output_bytes: StrictInt = Field(ge=1, le=1048576)
    file_changes: StrictInt = Field(ge=0, le=32)


class Specification(Input):
    job_id: UUID
    objective: str = Field(min_length=1, max_length=2000, pattern=r"\S")
    acceptance_criteria: tuple[Criterion, ...] = Field(min_length=1, max_length=16)
    repository: str = Field(max_length=140)
    base_sha: str = Field(pattern=r"^[0-9a-f]{40}$")
    paths: tuple[str, ...] = Field(min_length=1, max_length=32)
    operations: tuple[Operation, ...] = Field(min_length=1, max_length=4)
    resources: Budget
    verification: tuple[Verification, ...] = Field(min_length=1, max_length=5)
    approval_policy: Literal["human_required"] = "human_required"

    @field_validator("paths")
    @classmethod
    def exact_paths(cls, paths: tuple[str, ...]) -> tuple[str, ...]:
        for path in paths:
            parts = path.split("/")
            if (
                len(path) > 256
                or len(parts) > 24
                or any(
                    not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}", part)
                    or part.endswith(".")
                    or part.lower() in {"node_modules", "venv", "secrets", "credentials"}
                    or re.search(r"(?i)\.env\b|\.(pem|key)$|credential|secret", part)
                    for part in parts
                )
            ):
                raise ValueError("Expected literal relative file paths")
            check_text(path)
        return paths

    def model_post_init(self, context: object) -> None:
        Revision(self.repository, self.base_sha)
        owner, name = self.repository.split("/")
        if owner.endswith("-") or "--" in owner or name.endswith("."):
            raise ValueError("Invalid repository")
        check_text(self.repository)
        for text in (self.objective, *self.acceptance_criteria):
            check_text(text)
        for items in (self.paths, self.operations, self.verification):
            if len(set(items)) != len(items):
                raise ValueError("Duplicate list entry")
        if self.resources.file_changes > len(self.paths):
            raise ValueError("File budget exceeds scope")

    def canonical(self) -> str:
        return json.dumps(
            self.model_dump(mode="json"),
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )

    def digest(self) -> str:
        return hashlib.sha256(self.canonical().encode("utf-8")).hexdigest()


class Submission(Input):
    expected_revision: StrictInt = Field(ge=0, le=2147483646)
    specification: Specification


class Decision(Input):
    expected_revision: Number
    revision_id: UUID
    digest: Digest
    decision: Literal["approved", "rejected", "revoked"]
    actor_label: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_.-]{0,47}$")

    @field_validator("actor_label")
    @classmethod
    def label(cls, value: str) -> str:
        check_text(value)
        return value


class Assessment(Input):
    current: bool
    digest_matches: bool
    operation_permitted: bool
    approved: bool
    execution_not_authorized: Literal[True] = True


def assess(
    spec: Specification,
    *,
    job_id: UUID,
    current_id: UUID,
    revision_id: UUID,
    digest: str,
    state: Approval,
    operation: str,
) -> Assessment:
    current = job_id == spec.job_id and revision_id == current_id
    matches = spec.digest() == digest
    permitted = operation in spec.operations
    return Assessment(
        current=current,
        digest_matches=matches,
        operation_permitted=permitted,
        approved=current and matches and permitted and state == Approval.approved,
    )
