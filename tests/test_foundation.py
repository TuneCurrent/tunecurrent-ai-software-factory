import asyncio
from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError

from factory.api.main import app
from factory.config.settings import Settings


@pytest.mark.parametrize(("path", "status"), [("/healthz", "ok"), ("/readyz", "ready")])
def test_probe(path: str, status: str) -> None:
    async def request() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.get(path)

    response = asyncio.run(request())
    assert response.status_code == 200
    assert response.json() == {"status": status}


def test_environment_overrides_dotenv(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text("FACTORY_APP_NAME=File\nFACTORY_REDIS_HOST=cache\n")
    monkeypatch.setenv("FACTORY_APP_NAME", "Environment")
    monkeypatch.delenv("FACTORY_REDIS_HOST", raising=False)
    settings = Settings()
    assert settings.app_name == "Environment"
    assert settings.redis_host == "cache"


@pytest.mark.parametrize("value", ["0", "2", "many"])
def test_single_inference_limit(value: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FACTORY_INFERENCE_CONCURRENCY", value)
    with pytest.raises(ValidationError, match="inference_concurrency"):
        Settings()


def test_invalid_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FACTORY_OLLAMA_URL", "file:///tmp/model")
    with pytest.raises(ValidationError, match="ollama_url"):
        Settings()
