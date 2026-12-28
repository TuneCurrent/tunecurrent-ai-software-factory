"""Local operator rehearsal at one reviewed music repository revision."""

import base64
import difflib
import json
import os
import subprocess
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from factory.sandbox.docker import GUEST, IMAGE_ID, Capture, Docker, Unsafe, command, create_args
from factory.testing.runtime import LIMITS, WORK, classify, validate_container
from scripts.music_pytest import RUNNER, UPDATED, bundle, suite

BASE = "4a21b24bd90325d6456c9571d9a11a7d0e23a968"
SOURCE = "app/services/audio_validation.py"
TEST = "tests/unit/test_audio_validation.py"
BEFORE = "6ff435b2e09491ed49eb873b1bafb40c2fec94abd6f00b9831bf63d14a45afbc"
AFTER = "0466a6292bb913d240a1c6968756632ba3591db15e9b6a8333caa344efdedaf9"
TEST_HASH = "52ba2daa4dcdc33e43c7910f35d863d349b0cea97bc107b4537e6cd1b4fb928a"
CASES = (
    ("song.WAV", "Audio/WAV", 1024, ".wav"),
    ("song.mp3", "AUDIO/MPEG", 1, ".mp3"),
    ("song.wav", "audio/wav", 1024, ".wav"),
    ("song.wav", "audio/mpeg", 1, None),
    ("song.wav", "audio/wav", 0, None),
    ("song.wav", "audio/wav", 1025, None),
    ("song.wav", "audio/wav\r\n", 1, None),
    ("song.exe", "audio/wav", 1, None),
)
HARNESS = (
    GUEST.split("def fixture(", 1)[0]
    + f"""
from types import SimpleNamespace
cpu,memory,pids,scratch,seconds=map(int,sys.argv[2:])
signal.alarm(seconds+2)
check_kernel(cpu,memory,pids,scratch)
challenge=sys.stdin.buffer.readline(34)
require(len(challenge)==33 and challenge.endswith(b"\\n"))
sys.stdout.buffer.write(b"READY "+challenge)
sys.stdout.buffer.flush()
fd,test_fd,tool_fd=input_area()
data=os.pread(fd,2049,0)
require(hashlib.sha256(data).hexdigest()==sys.argv[1])
require(sys.argv[1] in {(BEFORE, AFTER)!r})
sys.modules["app.core.config"]=SimpleNamespace(
 get_settings=lambda:SimpleNamespace(max_audio_size_bytes=1024))
ns={{}}
exec(compile(data,"audio_validation.py","exec"),ns)
failed=0
for name,mime,size,expected in {CASES!r}:
 try:
  result=ns["validate_audio_upload"](name,mime,size)
 except ns["AudioValidationError"]:
  failed+=expected is not None
 else:
  failed+=expected is None or result!=expected
{suite()}
sys.stdout.buffer.write(b"PASS "+challenge)
sys.stdout.buffer.flush()
raise SystemExit(10+failed)
"""
)


def digest(data: bytes) -> str:
    return sha256(data).hexdigest()


def read(path: str, expected: str) -> bytes:
    repo = Path.cwd().parent / "tunecurrent-ai-music-feedback"
    data = subprocess.check_output(
        ["git", "--no-replace-objects", "-C", str(repo), "cat-file", "blob", BASE + ":" + path],
        timeout=5,
    )
    if digest(data) != expected:
        raise Unsafe
    return data


def patched(data: bytes) -> bytes:
    if digest(data) != BEFORE:
        raise Unsafe
    result = data.replace(
        b"if content_type not in ALLOWED_AUDIO_TYPES[extension]:",
        b"if (\n        not content_type.isascii()\n"
        b"        or content_type.lower() not in ALLOWED_AUDIO_TYPES[extension]\n    ):",
    )
    if digest(result) != AFTER:
        raise Unsafe
    return result


def exercise(data: bytes, tests: bytes, tools: bytes) -> int:
    if digest(data) not in (BEFORE, AFTER) or digest(tests) != UPDATED or digest(tools) != RUNNER:
        raise Unsafe
    engine = Docker()
    engine.preflight()
    if engine.call("ps", "-aq"):
        raise Unsafe
    run = uuid4()
    argv = command(WORK, LIMITS)
    argv[3:5] = [HARNESS, digest(data)]
    capture = Capture()
    payload = json.dumps(
        [
            [name, digest(content), base64.b64encode(content).decode()]
            for name, content in ((SOURCE, data), (TEST, tests), ("runner.zip", tools))
        ]
    ).encode()
    if len(payload) > 1500000:
        raise Unsafe
    cid = ""
    try:
        cid = engine.call(*create_args(run, WORK, LIMITS)[: -len(argv)], *argv)
        if not cid:
            raise Unsafe
        validate_container(engine, engine.inspect(run, cid), argv)
        engine.start(cid, payload, LIMITS, capture)
        state = engine.inspect(run, cid)["State"]
    finally:
        meta = engine.inspect(run, cid)
        cid = meta["Id"]
        if engine.call("rm", "--force", cid) != cid or engine.call(
            "ps", "-aq", "--filter", "id=" + cid
        ):
            raise Unsafe
    # Check transport and kernel independently of the pricing suite's five-case count.
    if state["ExitCode"] not in range(10, 11 + len(CASES)):
        raise Unsafe(state["ExitCode"], capture.count)
    if classify(capture, state, False).status not in ("passed", "failed"):
        raise Unsafe
    return int(state["ExitCode"]) - 10


def diff(path: str, a: bytes, b: bytes) -> str:
    return "".join(
        difflib.unified_diff(
            a.decode().splitlines(True),
            b.decode().splitlines(True),
            fromfile="a/" + path,
            tofile="b/" + path,
        )
    )


def main() -> None:
    original = read(SOURCE, BEFORE)
    candidate = patched(original)
    tests = read(TEST, TEST_HASH)
    lines = tests.splitlines(keepends=True)
    lines[11:11] = [
        b'        ("song.WAV", "Audio/WAV"),\n',
        b'        ("song.mp3", "AUDIO/MPEG"),\n',
    ]
    updated = b"".join(lines)
    patch = (diff(SOURCE, original, candidate) + diff(TEST, tests, updated)).encode()
    if digest(patch) != "6edb837c2dc68db4b5986ec43ed4f3c719be58889fd7cb348b905814b8c7e04d":
        raise Unsafe
    tools = bundle()
    results = [exercise(data, updated, tools) for data in (original, candidate)]
    if results != [2, 0]:
        raise Unsafe
    directory = Path(".factory/day23")
    directory.mkdir(mode=0o700, exist_ok=True)
    path = directory / (digest(patch) + ".patch")
    try:
        with path.open("xb") as f:
            f.write(patch)
    except FileExistsError:
        if path.is_symlink() or path.read_bytes() != patch:
            raise Unsafe from None
    report = dict(
        schema="music-validation-v1",
        repository="TuneCurrent/tunecurrent-ai-music-feedback",
        base=BASE,
        patch=digest(patch),
        original=BEFORE,
        candidate=AFTER,
        tests=UPDATED,
        harness=digest(HARNESS.encode()),
        runner=RUNNER,
        image=IMAGE_ID,
        completed=datetime.now(UTC).isoformat(),
        settings="fixed 1024-byte limit",
        controls=[
            dict(
                variant=variant,
                direct=dict(passed=len(CASES) - failed, failed=failed),
                pytest=dict(passed=12 - failed, failed=failed),
            )
            for variant, failed in zip(("original", "patched"), results, strict=True)
        ],
        publication_authorized=False,
    )
    encoded = json.dumps(report, sort_keys=True, indent=2).encode()
    receipt = directory / (digest(encoded) + ".json")
    with receipt.open("xb") as f:
        f.write(encoded)
    print(receipt)


if __name__ == "__main__":
    os.umask(0o077)
    main()
