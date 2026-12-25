import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

Text = Annotated[str, StringConstraints(min_length=1, pattern=r"\S")]
Metric = Annotated[int, Field(ge=0, le=2**63 - 1)]


class GenerateRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True, hide_input_in_errors=True)
    prompt: Text = Field(max_length=65536, repr=False)
    system: Text | None = Field(default=None, max_length=8192, repr=False)
    temperature: float = Field(default=0.0, ge=0, le=2)
    num_predict: int | None = Field(default=None, ge=1, le=4096)
    num_ctx: int = Field(default=4096, ge=512, le=32768)
    keep_alive: int = Field(default=300, ge=0, le=900)

    format: dict[str, object] | None = Field(default=None, repr=False)

    @field_validator("format")
    @classmethod
    def bounded_schema(cls, value: dict[str, object] | None) -> dict[str, object] | None:
        if value is not None:
            encoded = json.dumps(value, allow_nan=False)
            if value.get("type") != "object" or len(encoded) > 16384:
                raise ValueError("Expected a bounded object schema")
        return value


class GenerateResponse(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, hide_input_in_errors=True)
    model: Literal["qwen4:latest"]
    response: Text = Field(repr=False)
    done: bool
    done_reason: Literal["stop", "length"]
    total_duration: Metric | None = None
    load_duration: Metric | None = None
    prompt_eval_count: Metric | None = None
    prompt_eval_duration: Metric | None = None
    eval_count: Metric | None = None
    eval_duration: Metric | None = None
    error: None = None

    @field_validator("done")
    @classmethod
    def complete(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Incomplete generation")
        return value

    @property
    def tokens_per_second(self) -> float | None:
        if self.eval_count and self.eval_duration:
            return self.eval_count * 1e9 / self.eval_duration
        return None

    @property
    def latency_seconds(self) -> float | None:
        return self.total_duration / 1e9 if self.total_duration else None
