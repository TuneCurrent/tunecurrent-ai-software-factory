import pytest

from factory.sandbox.docker import Unsafe
from scripts.music_validation import AFTER, BEFORE, CASES, HARNESS, diff, exercise, patched


def test_reject_unverified_before_daemon_access() -> None:
    with pytest.raises(Unsafe):
        patched(b"unexpected")
    with pytest.raises(Unsafe):
        exercise(b"unexpected", b"", b"")


def test_music_harness_pins() -> None:
    assert BEFORE != AFTER and BEFORE in HARNESS and AFTER in HARNESS
    assert len(CASES) == 8
    assert sum(expected is not None for *_, expected in CASES) == 3
    compile(HARNESS, "guest", "exec")


def test_patch_paths() -> None:
    patch = diff("app/example.py", b"old\n", b"new\n")
    assert patch.startswith("--- a/app/example.py\n+++ b/app/example.py\n")
    assert patch.endswith("-old\n+new\n")


def test_runner_pins_and_output_gate() -> None:
    from scripts.music_pytest import RUNNER, UPDATED

    assert RUNNER in HARNESS and UPDATED in HARNESS
    assert "PYTEST_DISABLE_PLUGIN_AUTOLOAD" in HARNESS
    assert "results.passed+failed==12" in HARNESS
    assert HARNESS.index("pytest.main") < HARNESS.index('write(b"PASS ')


def test_bad_test_bundle_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    from scripts import music_validation as music
    from scripts.music_pytest import UPDATED

    pins = {b"validator": BEFORE, b"tests": UPDATED}
    monkeypatch.setattr(music, "digest", lambda data: pins.get(data, "invalid"))
    with pytest.raises(Unsafe):
        exercise(b"validator", b"tests", b"changed")
    with pytest.raises(Unsafe):
        exercise(b"validator", b"changed", b"runner")
