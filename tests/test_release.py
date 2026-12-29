import asyncio
import os
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from test_plans_db import isolated_engine, migrate

from factory.releases import Denied, decide, fence, request
from scripts.release import TARGET, identity


@pytest.mark.parametrize("field", ["sha", "ref", "id", "full_name"])
@pytest.mark.parametrize("side", ["head", "base"])
def test_changed_identity(field: str, side: str) -> None:
    from factory.integrations.publisher import BRANCH

    p: dict[str, Any] = dict(number=1, changed_files=2, commits=1)
    for s, sha, ref in (("head", TARGET.head, BRANCH), ("base", TARGET.base, "main")):
        p[s] = dict(sha=sha, ref=ref, repo=dict(id=TARGET.repo_id, full_name=TARGET.repository))
    identity(p)
    (p[side]["repo"] if field in ("id", "full_name") else p[side])[field] = "other"
    with pytest.raises(Denied):
        identity(p)


@pytest.mark.skipif(os.getenv("FACTORY_INTEGRATION") != "1", reason="make db-test")
def test_gate() -> None:
    async def run() -> None:
        async with isolated_engine() as e:
            async with e.begin() as db:
                await db.run_sync(migrate, "head")
            k = os.urandom(32)
            a = await request(e, k, TARGET)
            d = a.checksum()
            for secret, uid, checksum, state in [
                (k, uuid4(), d, "approved"),
                (os.urandom(32), a.id, d, "approved"),
                (k, a.id, "0" * 64, "approved"),
                (k, a.id, d, "consumed"),
            ]:
                with pytest.raises(Denied):
                    await decide(e, secret, uid, checksum, state)
            await decide(e, k, a.id, d, "approved")
            await decide(e, k, a.id, d, "revoked")
            with pytest.raises(Denied):
                await decide(e, k, a.id, d, "consumed")
            a = await request(e, k, TARGET)
            await decide(e, k, a.id, a.checksum(), "approved")
            outcomes = await asyncio.gather(
                *(decide(e, k, a.id, a.checksum(), "consumed") for _ in range(2)),
                return_exceptions=True,
            )
            assert sum(isinstance(x, Denied) for x in outcomes) == 1
            with pytest.raises(Denied):
                await fence(e, a, k, "reserved", "dispatched", epoch=2)
            await fence(e, a, k, "reserved", "dispatched")
            with pytest.raises(Denied):
                await fence(e, a, k, "reserved", "dispatched")
            await fence(e, a, k, "dispatched", "verified", TARGET.head)

    asyncio.run(run())


@pytest.mark.parametrize(
    "case", ["ambiguous", "crash", "before", "after", "patch", "reference", "checks"]
)
def test_merge_transport(case: str, monkeypatch: pytest.MonkeyPatch) -> None:
    from datetime import UTC, datetime, timedelta
    from unittest.mock import AsyncMock, MagicMock

    import httpx

    from factory.releases import Approval, digest
    from scripts import release

    secret = os.urandom(32)
    now = datetime.now(UTC)
    a = Approval(
        id=uuid4(),
        target=TARGET,
        operator=digest(secret),
        created=now,
        expires=now + timedelta(minutes=30),
    )
    writes = []

    def remote(req: httpx.Request) -> httpx.Response:
        assert req.method == "PUT" and TARGET.head.encode() in req.content
        writes.append(req.method)
        if case == "after":
            raise asyncio.CancelledError
        raise httpx.ReadTimeout("ambiguous")

    async def run() -> None:
        inspection = AsyncMock(side_effect=["abc"] if case == "crash" else ["", "", "abc"])
        monkeypatch.setattr(release, "inspect", inspection)
        monkeypatch.setattr(release, "evidence", AsyncMock())
        decision = AsyncMock()
        protected = AsyncMock()
        monkeypatch.setattr(release, "decide", decision)
        monkeypatch.setattr(release, "fence", protected)
        if case == "before":
            inspection.side_effect = ["", asyncio.CancelledError()]
        if case == "checks":
            inspection.side_effect = Denied()
        async with httpx.AsyncClient(
            base_url="https://api.github.com", transport=httpx.MockTransport(remote)
        ) as h:
            e = MagicMock()
            if case in ("patch", "reference", "checks"):
                target = (
                    TARGET.model_copy(update={case: uuid4() if case == "reference" else "0" * 64})
                    if case != "checks"
                    else TARGET
                )
                with pytest.raises(Denied):
                    await release.merge(
                        e, h, a.model_copy(update={"target": target}), secret, False
                    )
                assert not writes and not decision.called
            elif case in ("before", "after"):
                with pytest.raises(asyncio.CancelledError):
                    await release.merge(e, h, a, secret, False)
                assert len(writes) == int(case == "after")
            else:
                await release.merge(e, h, a, secret, case == "crash")
                assert len(writes) == int(case != "crash")
                assert protected.call_args.args[-2:] == ("verified", "abc")

    asyncio.run(run())


def test_expired_decision() -> None:
    from datetime import UTC, datetime, timedelta
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, MagicMock

    from factory.releases import Approval, digest

    k = os.urandom(32)
    now = datetime.now(UTC)
    a = Approval(
        id=uuid4(), target=TARGET, operator=digest(k), created=now - timedelta(hours=1), expires=now
    )
    row = SimpleNamespace(
        id=a.id,
        body=a.body(),
        digest=a.checksum(),
        kind="merge",
        expires=now,
        state="pending",
        signature=a.sign(k, "pending"),
    )
    e = MagicMock()
    c = e.begin.return_value.__aenter__.return_value
    c.scalar = AsyncMock(return_value=now)
    result = MagicMock()
    result.first.return_value = row
    c.execute = AsyncMock(return_value=result)
    with pytest.raises(Denied):
        asyncio.run(decide(e, k, a.id, a.checksum(), "approved"))
    assert c.execute.call_args.args[1]["state"] == "expired"


def test_key_symlink(tmp_path: "Path", monkeypatch: pytest.MonkeyPatch) -> None:
    from factory.releases import key

    monkeypatch.chdir(tmp_path)
    root = tmp_path / ".factory"
    root.mkdir()
    (root / "release.key").symlink_to(tmp_path / "missing")
    with pytest.raises(OSError):
        key()
