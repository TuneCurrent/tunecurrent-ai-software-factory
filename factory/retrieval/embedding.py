import asyncio
import math
from dataclasses import dataclass, field
from typing import Protocol

import httpx
from pydantic import BaseModel, ConfigDict, ValidationError

from factory.config.settings import Settings
from factory.llm.client import _gate
from factory.retrieval.source import MAX_CHUNK, check_text

MODEL = "all-minilm:22m"
FIXTURE = "fixture:topics-v1"
DIM = 384


@dataclass(frozen=True)
class Embedding:
    model: str
    values: tuple[float, ...] = field(repr=False)

    def __post_init__(self) -> None:
        if (
            self.model not in (MODEL, FIXTURE)
            or not isinstance(self.values, tuple)
            or len(self.values) != DIM
            or not all(
                type(v) in (int, float) and -1e10 <= v <= 1e10 and math.isfinite(v)
                for v in self.values
            )
            or math.hypot(*self.values) < 1e-12
        ):
            raise ValueError("Invalid embedding space or vector")


class Provider(Protocol):
    async def embed(self, text: str) -> Embedding: ...


class EmbeddingError(Exception):
    pass


class _Reply(BaseModel):
    model_config = ConfigDict(strict=True, hide_input_in_errors=True)
    model: str
    embeddings: list[list[float]]


class OllamaEmbedding:
    def __init__(
        self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self.settings = settings
        self.transport = transport

    async def embed(self, text: str) -> Embedding:
        check_text(text)
        if len(text) > MAX_CHUNK:
            raise ValueError("Embedding input too large")
        try:
            async with (
                _gate(self.settings.ollama_queue_timeout),
                asyncio.timeout(30),
                httpx.AsyncClient(
                    base_url=str(self.settings.ollama_url),
                    transport=self.transport,
                    trust_env=False,
                    follow_redirects=False,
                    timeout=httpx.Timeout(20, connect=2),
                    headers={"Accept-Encoding": "identity"},
                ) as client,
                client.stream(
                    "POST", "/api/embed", json={"model": MODEL, "input": text, "truncate": False}
                ) as response,
            ):
                if response.status_code == 404:
                    raise EmbeddingError("Local embedding model missing")
                if (
                    response.status_code != 200
                    or response.headers.get("content-encoding", "identity") != "identity"
                ):
                    raise EmbeddingError("Embedding request rejected")
                body = bytearray()
                async for part in response.aiter_bytes():
                    if len(body) + len(part) > 65536:
                        raise EmbeddingError("Embedding response too large")
                    body.extend(part)
                reply = _Reply.model_validate_json(body)
                if reply.model != MODEL or len(reply.embeddings) != 1:
                    raise EmbeddingError("Unexpected embedding response")
                return Embedding(reply.model, tuple(reply.embeddings[0]))
        except (httpx.HTTPError, TimeoutError, ValidationError, ValueError):
            raise EmbeddingError("Local embedding failed") from None
