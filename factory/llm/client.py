import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from threading import BoundedSemaphore
from types import TracebackType
from typing import Self

import httpx
from pydantic import ValidationError

from factory.config.settings import Settings
from factory.llm.models import GenerateRequest, GenerateResponse


class OllamaError(Exception):
    """Sanitized inference failure."""


class OllamaUnavailable(OllamaError):
    pass


class OllamaTimeout(OllamaError):
    pass


class MalformedResponse(OllamaError):
    pass


class ModelMissing(OllamaError):
    pass


class InferenceBusy(OllamaError):
    pass


# Shared across clients, threads and event loops. Never block the loop or leave
# a cancelled executor job waiting to acquire the permit.
_slot = BoundedSemaphore(1)


@asynccontextmanager
async def _gate(seconds: float) -> AsyncIterator[None]:
    try:
        async with asyncio.timeout(seconds):
            while not _slot.acquire(blocking=False):
                await asyncio.sleep(0.01)
    except TimeoutError:
        raise InferenceBusy("Inference queue timed out") from None
    try:
        yield
    finally:
        _slot.release()


class OllamaClient:
    def __init__(self, settings: Settings, *, transport: httpx.AsyncBaseTransport | None = None):
        self.injected_transport = transport is not None
        self._queue = settings.ollama_queue_timeout
        self._limit = settings.ollama_max_output_tokens
        self._model = settings.ollama_model
        self._http = httpx.AsyncClient(
            base_url=str(settings.ollama_url),
            transport=transport or httpx.AsyncHTTPTransport(retries=0, trust_env=False),
            timeout=httpx.Timeout(
                settings.ollama_connect_timeout, read=settings.ollama_read_timeout
            ),
            follow_redirects=False,
            trust_env=False,
            headers={"Accept-Encoding": "identity"},
        )

    async def __aenter__(self) -> Self:
        await self._http.__aenter__()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self._http.aclose()

    async def generate(self, request: GenerateRequest) -> GenerateResponse:
        tokens = request.num_predict or min(128, self._limit)
        if tokens > self._limit or tokens >= request.num_ctx:
            raise ValueError("Output exceeds configured or context budget")
        payload = request.model_dump(
            include={"prompt", "system", "keep_alive", "format"}, exclude_none=True
        )
        payload.update(
            model=self._model,
            stream=False,
            think=False,
            options={
                "temperature": request.temperature,
                "num_predict": tokens,
                "num_ctx": request.num_ctx,
            },
        )
        async with _gate(self._queue):
            try:
                async with self._http.stream("POST", "/api/generate", json=payload) as result:
                    if result.status_code == 404:
                        raise ModelMissing("Configured model unavailable")
                    if result.status_code != 200:
                        raise OllamaUnavailable("Generation rejected")
                    if result.headers.get("content-encoding", "identity") != "identity":
                        raise MalformedResponse("Unexpected encoding")
                    body = bytearray()
                    async for chunk in result.aiter_bytes():
                        if len(body) + len(chunk) > 1_048_576:
                            raise MalformedResponse("Response too large")
                        body.extend(chunk)
                    return GenerateResponse.model_validate_json(body)
            except httpx.TimeoutException:
                raise OllamaTimeout("Ollama request timed out") from None
            except httpx.HTTPError:
                raise OllamaUnavailable("Ollama unavailable") from None
            except ValidationError:
                raise MalformedResponse("Invalid generation response") from None
