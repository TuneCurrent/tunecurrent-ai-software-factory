import asyncio
from unittest.mock import AsyncMock

import httpx
import pytest

from factory.operations import record, unavailable


def test_limited_signals() -> None:
    db = AsyncMock()
    with pytest.raises(ValueError):
        asyncio.run(record(db, "random-uuid", True))
    assert not db.execute.called


@pytest.mark.parametrize("name", ["grafana", "jaeger", "collector", "prometheus"])
def test_outage(name: str) -> None:
    async def check() -> None:
        def fail(r: httpx.Request) -> httpx.Response:
            raise httpx.ConnectTimeout("offline")

        async with httpx.AsyncClient(transport=httpx.MockTransport(fail)) as h:
            assert await unavailable(h, name)

    asyncio.run(check())
