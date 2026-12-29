import asyncio
import json
import os
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker
from test_plans_db import isolated_engine, migrate

from factory.integrations import music
from factory.integrations import publisher as api
from factory.integrations.github import REPO
from factory.integrations.publication import Blocked
from scripts import artifacts, publish
from scripts.music_validation import BASE


@pytest.mark.parametrize(
    "lost",
    [
        "none",
        "tree",
        "commit",
        "branch",
        "draft",
        "diverged",
        "cancel",
        "denied",
        "gateway",
        "dangling",
        "wrong_blob",
        "truncated",
    ],
)
def test_recovery(lost: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(api, "files", lambda: {"test.py": "example"})
    phase = "reserved"
    writes: list[str] = []

    async def guard(stage: str) -> None:
        nonlocal phase
        if lost == "cancel":
            raise Blocked("cancelled")
        phase = stage

    def handle(r: httpx.Request) -> httpx.Response:
        assert r.url.host == "api.github.com" and r.url.path.startswith(api.ROOT)
        path = r.url.path[len(api.ROOT) :]
        if r.method == "POST":
            assert (
                path
                == dict(
                    tree="/git/trees", commit="/git/commits", branch="/git/refs", draft="/pulls"
                )[phase]
            )
            if lost == "gateway":
                return httpx.Response(502)
            if lost == "denied":
                return httpx.Response(403, json={"message": "private"})
            writes.append(phase)
            if phase == "draft":
                assert json.loads(r.content)["draft"] is True
            if phase == lost:
                raise httpx.ReadTimeout("lost")
            return httpx.Response(
                201,
                json=dict(
                    sha=music.TREE if phase == "tree" else api.COMMIT,
                    ref="refs/" + api.REF,
                    tree=dict(sha=music.TREE),
                    parents=[dict(sha=BASE)],
                ),
            )
        assert r.method == "GET"
        repo = dict(id=music.RID, full_name=REPO, default_branch="main")
        head = dict(repo=repo, sha=api.COMMIT, ref=api.BRANCH)
        base = dict(repo=repo, sha=BASE, ref="main")
        if path == "/git/trees/" + music.TREE:
            assert r.url.params["recursive"] == "1"
        result = {
            "": repo,
            "/git/ref/heads/main": dict(object=base),
            "/git/commits/" + BASE: dict(tree=dict(sha=music.PARENT_TREE)),
            "/git/ref/" + api.REF: dict(ref="refs/" + api.REF, object=head)
            if "branch" in writes
            else None,
            "/git/trees/" + music.TREE: dict(
                sha=music.TREE,
                truncated=lost == "truncated",
                tree=[
                    dict(
                        path="app/services/audio_validation.py",
                        sha="bad"
                        if lost == "wrong_blob"
                        else "d839dbd465012738e8eb12f491428e3b40f84c28",
                        type="blob",
                        mode="100644",
                    ),
                    dict(
                        path="tests/unit/test_audio_validation.py",
                        sha="7c386feca092946c5485ebc9a992f56786568312",
                        type="blob",
                        mode="100644",
                    ),
                ],
            )
            if "tree" in writes
            else None,
            "/git/commits/" + api.COMMIT: dict(
                sha=api.COMMIT, tree=dict(sha=music.TREE), parents=[base]
            )
            if "commit" in writes and (lost != "dangling" or "branch" in writes)
            else None,
            "/pulls": [
                dict(
                    number=7,
                    title=music.BODY["title"],
                    draft=lost != "diverged",
                    state="open",
                    head=head,
                    base=base,
                    body=music.BODY["body"],
                )
            ]
            if "draft" in writes
            else [],
        }[path]
        return httpx.Response(404 if result is None else 200, json=result)

    remote = api.Publisher(SecretStr("test"), httpx.MockTransport(handle))
    if lost == "gateway":
        with pytest.raises(Blocked, match="remote_uncertain_post_502"):
            asyncio.run(remote.publish(guard, phase))
        return
    if lost == "denied":
        with pytest.raises(Blocked, match="forbidden_403_contents_write"):
            asyncio.run(remote.publish(guard, phase))
        assert not writes
        return
    if lost in api.STAGES:
        with pytest.raises(httpx.ReadTimeout):
            asyncio.run(remote.publish(guard, phase))
    if lost in ("diverged", "cancel", "wrong_blob", "truncated"):
        with pytest.raises(Blocked):
            asyncio.run(remote.publish(guard, phase))
        if lost == "cancel":
            assert not writes
    else:
        assert asyncio.run(remote.publish(guard, phase)) == 7
        assert writes == list(api.STAGES)


@pytest.mark.skipif(os.getenv("FACTORY_INTEGRATION") != "1", reason="disposable postgres")
def test_publication_lease(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(music, "files", lambda: {})
    monkeypatch.setattr(artifacts, "verify", lambda *_: True)
    monkeypatch.setattr(artifacts, "put", lambda *_: "created")

    async def run() -> None:
        async with isolated_engine() as e:
            async with e.begin() as db:
                await db.run_sync(migrate, "head")
                await db.execute(
                    text("""insert into github_connection
    (id,repository,repo_id,account,actor,status,verified,sha,method)
    values(:i,:r,:rid,'sample',2,'connected',now(),:sha,'fine_grained_pat')"""),
                    dict(i=uuid4(), r=REPO, rid=music.RID, sha=BASE),
                )
            with pytest.raises(Blocked):
                await publish.reserve(e)
            await artifacts.export(async_sessionmaker(e), None, music.EXPORT, music_review=True)
            assert await publish.reserve(e) == (1, "reserved")
            await publish.advance(e, 1, "reserved", "branch")
            with pytest.raises(Blocked):
                await publish.reserve(e)
            async with e.begin() as db:
                await db.execute(
                    text("update draft_publications set expires=now()-interval '1 second'")
                )
            assert await publish.reserve(e) == (2, "branch")
            with pytest.raises(Blocked):
                await publish.advance(e, 1, "branch", "draft")
            await publish.operate(e, "cancel", music.BINDING)
            with pytest.raises(Blocked):
                await publish.advance(e, 2, "branch", "draft")
            with pytest.raises(Blocked):
                await publish.reserve(e)

    asyncio.run(run())


def test_deny_unapproved(monkeypatch: pytest.MonkeyPatch) -> None:
    from unittest.mock import create_autospec

    from sqlalchemy.ext.asyncio import AsyncEngine

    monkeypatch.setattr(publish, "files", lambda: {})
    for action in ("export", "publish", "cancel"):
        with pytest.raises(Blocked, match="approval_required"):
            asyncio.run(publish.operate(create_autospec(AsyncEngine), action, "other"))


def test_credentials_distinct(monkeypatch: pytest.MonkeyPatch) -> None:
    value = SecretStr("github_pat_" + "x" * 80)
    monkeypatch.setattr(api, "config", lambda: value)
    monkeypatch.setattr(api, "protected", lambda _: {"FACTORY_GITHUB_PUBLICATION_TOKEN": value})
    with pytest.raises(Blocked, match="publication_credential"):
        api.credential()


def test_commit_identity() -> None:
    import subprocess

    assert (
        subprocess.check_output(["git", "hash-object", "-t", "commit", "--stdin"], input=api.RAW)
        .decode()
        .strip()
        == api.COMMIT
    )


def test_existing_pat_explicit_only(monkeypatch: pytest.MonkeyPatch) -> None:
    token = SecretStr("fixture")
    monkeypatch.setattr(api, "config", lambda: token)
    monkeypatch.setattr(api, "protected", lambda _: {})
    with pytest.raises(KeyError):
        api.credential()
    assert api.credential(use_existing=True) is token
