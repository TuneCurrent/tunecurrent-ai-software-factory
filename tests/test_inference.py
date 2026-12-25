import asyncio
import json

import httpx
import pytest
from pydantic import ValidationError

from factory.config.settings import Settings
from factory.llm.client import (
    InferenceBusy,
    MalformedResponse,
    ModelMissing,
    OllamaClient,
    OllamaError,
    OllamaTimeout,
    OllamaUnavailable,
)
from factory.llm.models import GenerateRequest, GenerateResponse

REQUEST = GenerateRequest(prompt="private prompt", system="private instruction", num_predict=8)
OK = dict(model="qwen4:latest", response="private answer", done=True, done_reason="stop")


def test_generation(caplog: pytest.LogCaptureFixture) -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert str(request.url) == "http://127.0.0.1:11434/api/generate"
        assert request.extensions["timeout"]["connect"] == 5
        assert request.extensions["timeout"]["read"] == 180
        assert json.loads(request.content) == {
            "model": "qwen4:latest",
            "prompt": REQUEST.prompt,
            "system": REQUEST.system,
            "stream": False,
            "think": False,
            "keep_alive": 300,
            "options": {"num_predict": 8, "temperature": 0, "num_ctx": 4096},
        }
        return httpx.Response(
            200,
            json={
                **OK,
                "eval_count": 4,
                "eval_duration": 500_000_000,
                "total_duration": 2_000_000_000,
                "load_duration": 100,
                "prompt_eval_count": 10,
            },
        )

    async def run() -> None:
        async with OllamaClient(Settings(), transport=httpx.MockTransport(handle)) as client:
            result = await client.generate(REQUEST)
            assert result.response == OK["response"] and result.done_reason == "stop"
            assert result.latency_seconds == 2 and result.tokens_per_second == 8
            assert result.load_duration == 100 and result.prompt_eval_count == 10
            assert "private" not in repr(result) + repr(REQUEST) + caplog.text

    asyncio.run(run())


@pytest.mark.parametrize("patch", [{"eval_duration": 0, "eval_count": 1}, {"eval_duration": 1}, {}])
def test_unavailable_rate(patch: dict[str, int]) -> None:
    assert GenerateResponse.model_validate({**OK, **patch}).tokens_per_second is None


@pytest.mark.parametrize(
    ("failure", "expected"),
    [
        (httpx.ConnectError("private"), OllamaUnavailable),
        (httpx.ReadTimeout("private"), OllamaTimeout),
        (httpx.Response(404, json={"error": "private"}), ModelMissing),
        (httpx.Response(503, text="private"), OllamaUnavailable),
        (httpx.Response(307, headers={"location": "https://example.org"}), OllamaUnavailable),
        (httpx.Response(200, text="private"), MalformedResponse),
        (httpx.Response(200, json={"error": "private"}), MalformedResponse),
        (httpx.Response(200, json={**OK, "response": "x" * 1_048_576}), MalformedResponse),
        *[
            (httpx.Response(200, json={**OK, **bad}), MalformedResponse)
            for bad in list[dict[str, object]](
                [
                    {"done": False},
                    {"done": 1},
                    {"model": "other"},
                    {"response": " "},
                    {"eval_count": "2"},
                    {"eval_duration": -1},
                    {"done_reason": None},
                ]
            )
        ],
        *[
            (
                httpx.Response(200, json={k: v for k, v in OK.items() if k != field}),
                MalformedResponse,
            )
            for field in OK
        ],
    ],
)
def test_failure_then_recovery(
    failure: httpx.Response | httpx.HTTPError, expected: type[OllamaError]
) -> None:
    calls = 0

    def handle(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            if isinstance(failure, httpx.HTTPError):
                raise failure
            return failure
        return httpx.Response(200, json=OK)

    async def run() -> None:
        async with OllamaClient(Settings(), transport=httpx.MockTransport(handle)) as client:
            with pytest.raises(expected) as caught:
                await client.generate(REQUEST)
            assert "private" not in str(caught.value)
            assert calls == 1
            assert (await client.generate(REQUEST)).done

    asyncio.run(run())


@pytest.mark.parametrize(
    "url",
    [
        "https://example.org",
        "http://example.org:11434",
        "http://user:private@127.0.0.1:11434",
        "http://127.0.0.1:11434/?secret",
        "http://127.0.0.1:11434/path",
        "http://127.0.0.1:11434/#secret",
    ],
)
def test_local_only(url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FACTORY_OLLAMA_URL", url)
    with pytest.raises(ValidationError) as error:
        Settings()
    assert "private" not in str(error.value)


def test_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FACTORY_OLLAMA_URL", "http://host.docker.internal:11434")
    settings = Settings(ollama_max_output_tokens=7)
    assert settings.ollama_url.host == "host.docker.internal"

    async def run() -> None:
        async with OllamaClient(
            settings, transport=httpx.MockTransport(lambda _: pytest.fail())
        ) as c:
            with pytest.raises(ValueError):
                await c.generate(REQUEST)

    asyncio.run(run())


@pytest.mark.parametrize("case", ["serialize", "busy", "cancel_waiter", "cancel_active"])
def test_process_gate(case: str) -> None:
    async def run() -> None:
        entered, release = asyncio.Event(), asyncio.Event()
        calls = 0

        async def handle(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            entered.set()
            await release.wait()
            return httpx.Response(200, json=OK)

        def client() -> OllamaClient:
            settings = Settings(ollama_queue_timeout=0.03 if case == "busy" else 1)
            return OllamaClient(settings, transport=httpx.MockTransport(handle))

        async with asyncio.timeout(3), client() as a, client() as b:
            active = asyncio.create_task(a.generate(REQUEST))
            await entered.wait()
            waiter = asyncio.create_task(b.generate(REQUEST))
            await asyncio.sleep(0)
            assert calls == 1
            if case == "busy":
                with pytest.raises(InferenceBusy):
                    await waiter
            if case == "cancel_waiter":
                waiter.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await waiter
            if case == "cancel_active":
                active.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await active
            release.set()
            if case != "cancel_active":
                await active
            if case in ("serialize", "cancel_active"):
                await waiter
            assert (await b.generate(REQUEST)).done
            assert calls == (3 if case in ("serialize", "cancel_active") else 2)

    asyncio.run(run())


def test_probes_without_ollama(monkeypatch: pytest.MonkeyPatch) -> None:
    from factory.api.main import app

    async def offline(self: httpx.AsyncHTTPTransport, request: httpx.Request) -> httpx.Response:
        pytest.fail("Probe attempted outbound HTTP")

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", offline)

    async def run() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            for path in ("/healthz", "/readyz"):
                assert (await client.get(path)).status_code == 200

    asyncio.run(run())
