"""Synchronous operator-only lifecycle. No job, approval or planner entry point."""

import subprocess
import time
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from factory.contracts import Specification
from factory.repositories.workspace import Snapshot, TaskKey
from factory.sandbox.docker import Capture, Docker, Identity, Unsafe, create_args
from factory.sandbox.inputs import encode
from factory.sandbox.models import Policy, Result, Workload

ERRORS = (
    Unsafe,
    subprocess.SubprocessError,
    OSError,
    KeyError,
    TypeError,
    ValueError,
    AttributeError,
)


def _run(
    engine: Docker,
    work: Workload,
    policy: Policy,
    fixture: tuple[Snapshot, TaskKey, Specification] | None = None,
) -> Result:
    if type(work) is not Workload or type(policy) is not Policy:
        raise ValueError("Fixed synthetic fixtures only")
    p = Policy.model_validate(policy.model_dump())
    if (work == Workload.read_only_probe) != (fixture is not None):
        raise ValueError("Input only for the fixed read probe")
    data = encode(*fixture, p) if fixture else b"[]"
    run = uuid4()
    started = datetime.now(UTC)
    start = time.monotonic()
    capture = Capture()
    cid = ""
    state: dict[str, Any] = {}
    configured = kill = observed = failed = attempted = False
    cleanup = "unverified"
    try:
        engine.preflight()
        attempted = True
        cid = engine.call(*create_args(run, work, p))
        if not cid:
            raise Identity
        meta = engine.inspect(run, cid)
        engine.validate(meta, work, p)
        configured = True
        engine.start(cid, data, p, capture)
    except ERRORS:
        failed = True
    finally:
        if attempted:
            try:
                meta = engine.inspect(run, cid)
                cid = meta["Id"]
                state = meta["State"]
                if state["Running"] is True:
                    kill = True
                    try:
                        engine.call("kill", "--signal", "KILL", cid)
                    except ERRORS:
                        failed = True
                    state = engine.inspect(run, cid)["State"]
                observed = state["Running"] is False and state["Status"] == "exited"
                if engine.call("rm", "--force", cid) != cid:
                    raise Unsafe
                if not engine.call("ps", "-aq", "--no-trunc", "--filter", "id=" + cid):
                    cleanup = "removed"
            except Identity:
                cleanup = "identity_mismatch"
            except ERRORS:
                failed = True
        if fixture and data != encode(*fixture, p):
            raise Unsafe
    code = state.get("ExitCode") if isinstance(state, dict) else None
    if not observed or type(code) is not int or not 0 <= code <= 255:
        code = None
    outcome, summary = "infrastructure_error", "runtime_error"
    if (
        not failed
        and configured
        and cleanup == "removed"
        and code is not None
        and type(state.get("OOMKilled")) is bool
        and not state.get("Error")
    ):
        if capture.timeout:
            outcome, summary = "timed_out", "deadline"
        elif capture.overflow:
            outcome, summary = "output_limit", "output_capped"
        elif not capture.ready:
            summary = "user_namespace_required" if code == 90 else "isolation_failed"
        elif state["OOMKilled"]:
            outcome, summary = "out_of_memory", "oom_killed"
        elif code == 0 and capture.passed and not kill:
            outcome, summary = "completed", "fixture_passed"
        else:
            outcome, summary = "failed", "fixture_failed"
    return Result.model_validate(
        dict(
            run_id=run,
            workload=work,
            snapshot_id=fixture[0].manifest.snapshot_id if fixture else None,
            policy_fingerprint=p.fingerprint(),
            started_at=started,
            ended_at=datetime.now(UTC),
            duration=time.monotonic() - start,
            exit_code=code,
            outcome=outcome,
            summary=summary,
            captured_bytes=capture.count,
            truncated=capture.overflow,
            config_verified=configured,
            kernel_verified=capture.ready,
            kill_requested=kill,
            termination_observed=observed,
            cleanup=cleanup,
        )
    )
