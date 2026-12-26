"""Only the operator CLI selects a fixture. No command or environment fields."""

import hashlib
from datetime import datetime
from enum import StrEnum
from typing import Final, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from factory.contracts import Budget, Digest

IMAGE: Final = "python@sha256:3ed2b2d6f92e4b4fce1ae0ea0e6759f05799626387ec288962e947565ab7d3dc"


class Strict(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid", hide_input_in_errors=True)


class Workload(StrEnum):
    hello = "hello"
    cpu_spin = "cpu_spin"
    memory_pressure = "memory_pressure"
    process_pressure = "process_pressure"
    output_flood = "output_flood"
    network_probe = "network_probe"
    read_only_probe = "read_only_probe"
    scratch_probe = "scratch_probe"


class Policy(Strict):
    cpu: float = Field(default=0.5, ge=0.1, le=0.5, multiple_of=0.01)
    memory_mib: int = Field(default=256, ge=64, le=256)
    pids: int = Field(default=64, ge=8, le=64)
    seconds: int = Field(default=30, ge=1, le=30)
    output_bytes: int = Field(default=65536, ge=128, le=65536)
    scratch_mib: int = Field(default=32, ge=1, le=32)

    def check_budget(self, budget: Budget) -> None:
        if (
            self.memory_mib > budget.memory_mib
            or self.seconds > budget.duration_seconds
            or self.output_bytes > budget.output_bytes
        ):
            raise ValueError("Task upper bound exceeded")

    def fingerprint(self) -> str:
        return hashlib.sha256(("day11-v1:" + self.model_dump_json()).encode()).hexdigest()


type Outcome = Literal[
    "completed", "failed", "timed_out", "out_of_memory", "output_limit", "infrastructure_error"
]


class Result(Strict):
    run_id: UUID
    workload: Workload
    snapshot_id: UUID | None
    image: Literal[
        "python@sha256:3ed2b2d6f92e4b4fce1ae0ea0e6759f05799626387ec288962e947565ab7d3dc"
    ] = IMAGE
    policy_fingerprint: Digest
    started_at: datetime
    ended_at: datetime
    duration: float = Field(ge=0, allow_inf_nan=False)
    exit_code: int | None = Field(ge=0, le=255)
    outcome: Outcome
    summary: Literal[
        "fixture_passed",
        "fixture_failed",
        "user_namespace_required",
        "isolation_failed",
        "runtime_error",
        "deadline",
        "output_capped",
        "oom_killed",
    ]
    captured_bytes: int = Field(ge=0, le=65536)
    truncated: bool
    config_verified: bool
    kernel_verified: bool
    kill_requested: bool
    termination_observed: bool
    cleanup: Literal["removed", "unverified", "identity_mismatch"]
    execution_not_authorized: Literal[True] = True
