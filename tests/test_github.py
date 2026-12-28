import asyncio

import httpx
import pytest
from pydantic import SecretStr

from factory.integrations.github import REPO, URL, Failure, Reader


@pytest.mark.parametrize("status", [200, 301, 401, 403, 404, 429, 500, 502])
def test_scope(status: int) -> None:
    calls = []

    def send(r: httpx.Request) -> httpx.Response:
        calls.append(r.url)
        assert r.method == "GET" and str(r.url).startswith(URL + "/")
        assert r.headers["authorization"] == "Bearer fixture"
        return httpx.Response(
            status,
            json=[
                {"id": 1, "login": "sample"},
                {"id": 2, "full_name": REPO},
                [{"sha": "a" * 40}],
                {"sha": "a" * 40},
                [],
                [],
            ][len(calls) - 1],
        )

    reader = Reader(SecretStr("fixture"), httpx.MockTransport(send))
    with pytest.raises(Failure):
        asyncio.run(reader.read("example/unapproved"))
    assert not calls and "fixture" not in repr(reader)
    if status == 200:
        assert asyncio.run(reader.read(REPO, 2, 1))["repo_id"] == 2
    else:
        with pytest.raises(Failure):
            asyncio.run(reader.read(REPO))
        assert len(calls) == 1
        assert reader.disabled == (status == 401)


@pytest.mark.parametrize("case", ["missing", "classic", "endpoint", "rotation", "shared"])
def test_configuration(case: str, monkeypatch: pytest.MonkeyPatch) -> None:
    from factory.integrations import github

    token = "github_pat_" + "a" * 80
    values = {
        "TOKEN": token,
        "API_URL": URL,
        "OWNER": REPO.split("/")[0],
        "REPOSITORY": REPO.split("/")[1],
        "WEBHOOK_SECRET": "b" * 48,
    }
    if case == "missing":
        values.pop("TOKEN")
    if case == "classic":
        values["TOKEN"] = "ghp_fixture"
    if case == "endpoint":
        values["API_URL"] = "http://localhost"
    if case == "shared":
        values["WEBHOOK_SECRET"] = token
    monkeypatch.setattr(
        github,
        "protected",
        lambda name: {"FACTORY_GITHUB_" + k: SecretStr(v) for k, v in values.items()},
    )
    if case == "rotation":
        values.pop("WEBHOOK_SECRET")
        old = github.config()
        values["TOKEN"] = "github_pat_" + "c" * 80
        new = github.config()
        assert old != new and token not in repr(old)
    else:
        with pytest.raises(Failure):
            github.config()
