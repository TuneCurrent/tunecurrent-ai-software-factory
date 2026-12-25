import asyncio
from datetime import datetime, timedelta

import httpx
import pytest

from factory.api.main import app

VERSION = httpx.Response(200, json={"version": "0.40.21"})
EXACT = httpx.Response(200, json={"models": [{"name": "qwen4:latest"}]})


@pytest.mark.parametrize(
    ("first", "second", "state"),
    [
        (VERSION, EXACT, "available"),
        (
            VERSION,
            httpx.Response(
                200, json={"models": [{"name": "qwen4:latest2"}, {"name": "other/qwen4:latest"}]}
            ),
            "missing_model",
        ),
        (VERSION, httpx.Response(200, json={"models": []}), "missing_model"),
        (httpx.ConnectError("private"), None, "unavailable"),
        (httpx.ConnectTimeout("private"), None, "timeout"),
        (VERSION, httpx.ReadTimeout("private"), "timeout"),
        (httpx.Response(302, headers={"location": "https://example.org"}), None, "error"),
        (httpx.Response(503, text="private"), None, "error"),
        (httpx.Response(200, json={}), None, "error"),
        (httpx.Response(200, json={"version": "private"}), None, "error"),
        (VERSION, httpx.Response(200, text="private"), "error"),
        (VERSION, httpx.Response(200, json={}), "error"),
        (VERSION, httpx.Response(200, json={"models": [{"name": 42}]}), "error"),
        (VERSION, httpx.Response(200, json={"models": {}}), "error"),
        (VERSION, httpx.Response(200, content=b"x" * 1_048_577), "error"),
    ],
)
def test_metadata(
    first: httpx.Response | httpx.HTTPError,
    second: httpx.Response | httpx.HTTPError | None,
    state: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    paths = []

    async def handle(self: httpx.AsyncHTTPTransport, request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        assert request.method == "GET"
        assert request.extensions["timeout"]["connect"] == 2
        assert request.extensions["timeout"]["read"] == 5
        item = first if len(paths) == 1 else second
        if isinstance(item, httpx.HTTPError):
            raise item
        assert item is not None
        return httpx.Response(item.status_code, headers=item.headers, content=item.content)

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", handle)

    async def run() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            result = await client.get("/api/system/model-status")
            assert result.status_code == 200 and result.headers["cache-control"] == "no-store"
            data = result.json()
            assert datetime.fromisoformat(data.pop("checked_at")).utcoffset() == timedelta(0)
            if first is VERSION:
                assert data.pop("version") == "0.40.21"
            assert data == {"provider": "ollama", "model": "qwen4:latest", "availability": state}
            for path in ("/healthz", "/readyz"):
                assert (await client.get(path)).status_code == 200
            assert paths == ["/api/version"] + ([] if second is None else ["/api/tags"])

    asyncio.run(run())
