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
