"""Only the two audited pricing byte strings may cross this boundary."""

import base64
import json
import threading
from collections.abc import Callable
from typing import Any, Literal
from uuid import UUID

from factory.patching.models import sha
from factory.patching.synthetic import FILE, ORIGINAL
from factory.sandbox.docker import GUEST, IMAGE_ID, Capture, Docker, Unsafe, command, create_args
from factory.sandbox.models import IMAGE, Policy, Strict, Workload
from factory.sandbox.runtime import ERRORS

LIMITS = Policy(seconds=10, memory_mib=128, pids=16, scratch_mib=4, output_bytes=4096)
PATCH_HASH = "cf2254ac0704c434876407a986582181b232948ae8e7ce7a79bd9534dcb86d5d"
CASES = ((10, 3, 30), (7, 4, 28), (0, 5, 0), (9, 0, 0), (5, 1, 5))
WORK = Workload.read_only_probe
# Reuse the audited kernel probes and sealed transfer, never dispatch the fixture runner.
HARNESS = (
    GUEST.split("def fixture(", 1)[0]
    + f"""
cpu,memory,pids,scratch,seconds=map(int,sys.argv[2:])
signal.alarm(seconds+2)
check_kernel(cpu,memory,pids,scratch)
challenge=sys.stdin.buffer.readline(34)
require(len(challenge)==33 and challenge.endswith(b"\\n"))
sys.stdout.buffer.write(b"READY "+challenge)
sys.stdout.buffer.flush()
fd,=input_area()
data=os.pread(fd,1025,0)
require(hashlib.sha256(data).hexdigest()==sys.argv[1])
require(sys.argv[1] in {(sha(ORIGINAL), PATCH_HASH)!r})
namespace={{}}
exec(compile(data,"pricing.py","exec"),namespace)
failed=sum(namespace["total_price"](a,b)!=expected for a,b,expected in {CASES!r})
sys.stdout.buffer.write(b"PASS "+challenge)
sys.stdout.buffer.flush()
raise SystemExit(10+failed)
"""
)


def definition() -> dict[str, object]:
    return dict(
        name="pricing-v1",
        policy="bounded-v1",
        image=IMAGE,
        image_id=IMAGE_ID,
        harness=sha(HARNESS.encode()),
        argv=["python", "-IBu", "-c", "<harness>", "<source-sha>", *command(WORK, LIMITS)[5:]],
        cwd="/",
        environment="pinned image only",
        artifacts="none",
        limits=LIMITS.model_dump(),
        cases=CASES,
    )


def transfer(data: bytes) -> bytes:
    if sha(data) not in (sha(ORIGINAL), PATCH_HASH) or len(data) > 1024:
        raise Unsafe
    return json.dumps([[FILE, sha(data), base64.b64encode(data).decode("ascii")]]).encode()


class Outcome(Strict):
    status: Literal[
        "passed",
        "failed",
        "timeout",
        "oom",
        "overflow",
        "infrastructure_error",
        "cancelled",
        "cleanup_uncertain",
        "rejected",
    ]
    cleanup: Literal["removed", "not_created", "unknown"]
    code: int | None = None
    captured: int = 0
    truncated: bool = False
    verified: bool = False

    def counts(self) -> tuple[int, int, int] | None:
        if self.status in ("passed", "failed") and self.code is not None:
            return (15 - self.code, self.code - 10, 0)
        return None


def classify(c: Capture, state: dict[str, Any], killed: bool) -> Outcome:
    code = state.get("ExitCode")
    if (
        state.get("Status") != "exited"
        or state.get("Running") is not False
        or type(code) is not int
        or not 0 <= code <= 255
        or type(state.get("OOMKilled")) is not bool
        or state.get("Error") != ""
    ):
        return Outcome(status="infrastructure_error", cleanup="removed")
    status = "infrastructure_error"
    if c.timeout:
        status = "timeout"
    elif c.overflow:
        status = "overflow"
    elif state["OOMKilled"]:
        status = "oom"
    elif not killed and c.ready and c.passed and c.count == 77 and 10 <= code <= 15:
        status = "passed" if code == 10 else "failed"
    return Outcome.model_validate(
        dict(
            status=status,
            cleanup="removed",
            code=code,
            captured=c.count,
            truncated=c.overflow,
            verified=c.ready,
        )
    )


def validate_container(engine: Docker, meta: dict[str, Any], argv: list[str]) -> None:
    cfg = meta["Config"]
    if cfg["Cmd"] != argv or meta["Path"] != argv[0] or meta["Args"] != argv[1:]:
        raise Unsafe
    # The command was checked separately. Apply all Day 11 non-command checks unchanged.
    engine.validate({**meta, "Config": {**cfg, "Cmd": command(WORK, LIMITS)}}, WORK, LIMITS)


def execute(
    run: UUID, data: bytes, stop: threading.Event, authorized: Callable[[], bool]
) -> Outcome:
    payload = transfer(data)
    engine = Docker()
    c = Capture()
    cid = ""
    attempted = failed = killed = False
    cleanup: Literal["not_created", "removed", "unknown"] = "not_created"
    state: dict[str, Any] = {}
    argv = command(WORK, LIMITS)
    argv[3:5] = [HARNESS, sha(data)]
    try:
        engine.preflight()
        if engine.call("ps", "-aq") or stop.is_set() or not authorized():
            raise Unsafe
        attempted = True
        cleanup = "unknown"
        cid = engine.call(*create_args(run, WORK, LIMITS)[: -len(argv)], *argv)
        if not cid:
            raise Unsafe
        validate_container(engine, engine.inspect(run, cid), argv)
        if stop.is_set() or not authorized():
            raise Unsafe
        done = threading.Event()

        def interrupt() -> None:
            while not done.wait(0.05):
                if stop.is_set():
                    try:
                        if engine.inspect(run, cid)["State"]["Running"] is True:
                            engine.call("kill", "--signal", "KILL", cid)
                            return
                    except ERRORS:
                        return

        watcher = threading.Thread(target=interrupt)
        watcher.start()
        try:
            engine.start(cid, payload, LIMITS, c)
        finally:
            done.set()
            watcher.join()
        if stop.is_set():
            failed = True
    except ERRORS:
        failed = True
    finally:
        if attempted:
            try:
                meta = engine.inspect(run, cid)
                cid = meta["Id"]
                state = meta["State"]
                if state["Running"] is True:
                    killed = True
                    engine.call("kill", "--signal", "KILL", cid)
                    state = engine.inspect(run, cid)["State"]
                if engine.call("rm", "--force", cid) == cid and not engine.call(
                    "ps", "-aq", "--no-trunc", "--filter", "id=" + cid
                ):
                    cleanup = "removed"
            except ERRORS:
                failed = True
    if cleanup == "unknown":
        return Outcome(status="cleanup_uncertain", cleanup="unknown")
    if failed:
        return Outcome(status="infrastructure_error", cleanup=cleanup)
    return classify(c, state, killed)
