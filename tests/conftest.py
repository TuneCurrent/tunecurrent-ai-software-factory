"""Synthetic data only. Marker values are never pytest parameters or artifact names."""

import secrets
from collections.abc import Iterator

import pytest


@pytest.fixture
def canary(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> Iterator[tuple[str, list[str]]]:
    marker = secrets.token_hex(24)
    surfaces: list[str] = []
    yield marker, surfaces
    surfaces.extend(capsys.readouterr())
    surfaces.extend((caplog.text, repr([record.__dict__ for record in caplog.records])))
    caplog.clear()
    leaks = sum(marker in item for item in surfaces)
    if leaks:
        pytest.fail(f"Unauthorized canary surfaces: {leaks}", pytrace=False)
