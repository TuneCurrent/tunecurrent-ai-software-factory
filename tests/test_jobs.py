import asyncio
from itertools import product
from unittest.mock import patch
from uuid import uuid4

import httpx
import pytest

from factory.api.main import app
from factory.jobs import InvalidTransition, validate_transition
from factory.models.jobs import State


@pytest.mark.parametrize(("current", "target"), list(product(State, repeat=2)))
def test_lifecycle(current: State, target: State) -> None:
    if (current == State.queued and target in {State.running, State.cancelled}) or (
        current == State.running and target in {State.completed, State.failed, State.cancelled}
    ):
        validate_transition(current, target)
    else:
        with pytest.raises(InvalidTransition):
            validate_transition(current, target)


def test_offline_and_invalid() -> None:
    async def run() -> None:
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://localhost"
            ) as client,
        ):
            with patch(
                "sqlalchemy.ext.asyncio.AsyncSession.scalars",
                side_effect=ConnectionRefusedError("private"),
            ):
                response = await client.get("/api/jobs")
                assert response.status_code == 503
                assert response.json() == {"detail": "Database unavailable"}
                for path in ("/healthz", "/readyz"):
                    assert (await client.get(path)).status_code == 200
            for path in ("/api/jobs/bad", "/api/jobs?limit=101", "/api/jobs?offset=-1"):
                assert (await client.get(path)).status_code == 422
            for body in (
                {},
                {"title": " ", "description": "x"},
                {"title": "x", "description": "d" * 4001},
                {"title": "a", "description": "b", "status": "running"},
            ):
                assert (await client.post("/api/jobs", json=body)).status_code == 422
            for body in (
                {"status": "unknown"},
                {"status": "failed", "error_code": "raw message"},
                {"status": "running", "error_code": "INVALID"},
            ):
                assert (
                    await client.post(f"/api/runs/{uuid4()}/transitions", json=body)
                ).status_code == 422

    asyncio.run(run())
