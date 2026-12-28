import pytest

from factory.sandbox.docker import Unsafe
from scripts.music_validation import AFTER, BEFORE, CASES, HARNESS, diff, exercise, patched


def test_reject_unverified_before_daemon_access() -> None:
    for action in (patched, exercise):
        with pytest.raises(Unsafe):
            action(b"unexpected")


def test_music_harness_pins() -> None:
    assert BEFORE != AFTER and BEFORE in HARNESS and AFTER in HARNESS
    assert len(CASES) == 8
    assert sum(expected is not None for *_, expected in CASES) == 3
    compile(HARNESS, "guest", "exec")


def test_patch_paths() -> None:
    patch = diff("app/example.py", b"old\n", b"new\n")
    assert patch.startswith("--- a/app/example.py\n+++ b/app/example.py\n")
    assert patch.endswith("-old\n+new\n")
