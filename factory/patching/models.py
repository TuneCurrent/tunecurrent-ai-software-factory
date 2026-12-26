"""Closed model draft and separately constructed server records."""

import hashlib
import json
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field

from factory.contracts import Digest, Number
from factory.llm.models import Metric
from factory.planning.models import Strict
from factory.repositories.workspace import TaskKey


class PatchError(Exception):
    """Fixed, non-content diagnostics only."""


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Edit(Strict):
    path: str = Field(min_length=1, max_length=256)
    old: str = Field(min_length=1, max_length=1024, repr=False)
    new: str = Field(min_length=1, max_length=1024, repr=False)


class Draft(Strict):
    summary: Literal["Correct calculation", "Adjust validation", "Update logic"]
    criteria: tuple[Annotated[int, Field(ge=1, le=16)], ...] = Field(min_length=1, max_length=16)
    edits: tuple[Edit, ...] = Field(min_length=1, max_length=4)


class Metrics(Strict):
    wall_seconds: float = Field(ge=0, allow_inf_nan=False)
    load_ns: Metric | None
    prompt_eval_ns: Metric | None
    eval_ns: Metric | None
    prompt_tokens: Metric | None
    output_tokens: Metric | None
    tokens_per_second: float | None = Field(ge=0, allow_inf_nan=False)


class FileChange(Strict):
    path: str = Field(min_length=1, max_length=256)
    original: Digest
    proposed: Digest


class Changes(Strict):
    draft: Draft
    files: tuple[FileChange, ...] = Field(min_length=1, max_length=4)
    diff: str = Field(min_length=1, max_length=32768, repr=False)
    diff_hash: Digest
    added: int = Field(ge=1, le=200)
    removed: int = Field(ge=1, le=200)


class Proposal(Changes):
    proposal_id: UUID
    job_id: UUID
    revision_id: UUID
    revision_number: Number
    task_digest: Digest
    repository: str = Field(min_length=3, max_length=140)
    base_sha: str = Field(pattern="^[0-9a-f]{40}$")
    snapshot_id: UUID
    sources: tuple[tuple[str, Digest], ...] = Field(min_length=1, max_length=4)
    origin: Literal["mock", "ollama"]
    model: Literal["qwen4:latest"] = "qwen4:latest"
    model_digest: Digest | None
    metrics: Metrics
    created_at: datetime
    review_status: Literal["proposed"] = "proposed"
    execution_not_authorized: Literal[True] = True
    requires_human_review: Literal[True] = True

    def key(self) -> TaskKey:
        return TaskKey(self.job_id, self.revision_id, self.revision_number, self.task_digest)

    def canonical(self) -> str:
        return json.dumps(
            self.model_dump(mode="json"),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )

    def digest(self) -> str:
        return sha(self.canonical().encode())
