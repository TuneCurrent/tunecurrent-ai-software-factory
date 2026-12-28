import asyncio
import os
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import text
from test_plans_db import isolated_engine, migrate

from factory.integrations.github import REPO, Failure, Reader
from factory.integrations.poll import poll


def reader(head: str = "a", edit: str = "first", repo: int = 1) -> Reader:
    def respond(r: httpx.Request) -> httpx.Response:
        assert r.method == "GET"
        endpoint = r.url.path.split("/")[-1]
        item = dict(
            id=10,
            number=2,
            state="open",
            user=dict(id=3),
            updated_at=edit,
            title="private",
            body="CANARY",
        )
        sha = head * 40
        pull = dict(item, id=11, number=3, head=dict(sha="c" * 40))
        return httpx.Response(
            200,
            json={
                "user": dict(id=2, login="sample"),
                REPO.split("/")[1]: dict(id=repo, full_name=REPO),
                "commits": [dict(sha=sha)],
                sha: dict(sha=sha),
                "issues": [item, dict(pull, pull_request={})],
                "pulls": [pull],
            }[endpoint],
        )

    return Reader(SecretStr("fixture"), httpx.MockTransport(respond))


def test_read_only_snapshot() -> None:
    result = asyncio.run(reader().read(REPO, 1, 2, poll=True))
    assert len(result["records"]) == 2
    assert "CANARY" not in str(result) and "private" not in str(result)
    with pytest.raises(Failure, match="identity"):
        asyncio.run(reader(repo=4).read(REPO, 1, 2, poll=True))


@pytest.mark.skipif(os.getenv("FACTORY_INTEGRATION") != "1", reason="isolated postgres")
def test_restart_and_changes() -> None:
    async def run() -> None:
        async with isolated_engine() as e:
            async with e.begin() as db:
                await db.run_sync(migrate, "head")
                await db.execute(
                    text("""insert into github_connection
    (id,repository,repo_id,account,actor,status,verified,sha,method)
    values(:i,:r,1,'sample',2,'connected',now(),:sha,'fine_grained_pat')"""),
                    dict(i=uuid4(), r=REPO, sha="a" * 40),
                )
            assert (await poll(e, reader()))["accepted"] == 2
            await e.dispose()
            assert (await poll(e, reader()))["accepted"] == 0
            assert (await poll(e, reader("b", "second")))["accepted"] == 2
            async with e.connect() as db:
                assert await db.scalar(text("select count(*) from github_outbox")) == 4
                assert await db.scalar(text("select count(*) from github_deliveries")) == 0
                assert await db.scalar(text("select count(*) from github_candidates")) == 0

    asyncio.run(run())
