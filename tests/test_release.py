import asyncio
import os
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
