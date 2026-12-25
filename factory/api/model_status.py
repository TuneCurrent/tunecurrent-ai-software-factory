import asyncio
from datetime import UTC, datetime
from typing import Literal

import httpx
from pydantic import BaseModel, Field

from factory.config.settings import Settings

type Availability = Literal["available", "unavailable", "missing_model", "timeout", "error"]


class ModelStatus(BaseModel):
    provider: Literal["ollama"] = "ollama"
    model: Literal["qwen4:latest"] = "qwen4:latest"
    availability: Availability
    checked_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    version: str | None = None


class Version(BaseModel):
    version: str = Field(pattern=r"^[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}$")


class Tag(BaseModel):
    name: str = Field(pattern=r"\S")


class Inventory(BaseModel):
    models: list[Tag]


async def _read(client: httpx.AsyncClient, path: str) -> bytearray:
    async with client.stream("GET", path) as response:
        if (
            response.status_code != 200
            or response.headers.get("content-encoding", "identity") != "identity"
        ):
            raise ValueError
        body = bytearray()
        async for chunk in response.aiter_bytes():
            if len(body) + len(chunk) > 1_048_576:
                raise ValueError
            body.extend(chunk)
        return body


async def inspect_model(settings: Settings) -> ModelStatus:
    version = None
    state: Availability
    try:
        async with (
            asyncio.timeout(7),
            httpx.AsyncClient(
                base_url=str(settings.ollama_url),
                timeout=httpx.Timeout(5, connect=2),
                follow_redirects=False,
                trust_env=False,
                headers={"Accept-Encoding": "identity"},
            ) as client,
        ):
            version = Version.model_validate_json(await _read(client, "/api/version")).version
            tags = Inventory.model_validate_json(await _read(client, "/api/tags"))
            installed = any(tag.name == settings.ollama_model for tag in tags.models)
            state = "available" if installed else "missing_model"
    except (TimeoutError, httpx.TimeoutException):
        state = "timeout"
    except httpx.NetworkError:
        state = "unavailable"
    except (httpx.HTTPError, ValueError):
        state = "error"
    return ModelStatus(availability=state, version=version, model=settings.ollama_model)
