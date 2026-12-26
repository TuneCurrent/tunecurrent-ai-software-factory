"""No proposal or guest interpreter runs in this suite."""

import ast
import json
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from test_sandbox import CID, Fake

from factory.models.test_jobs import Execution
from factory.patching.models import sha
from factory.patching.synthetic import ORIGINAL
from factory.sandbox.docker import Capture, Unsafe, scratch
from factory.sandbox.models import Policy
from factory.testing import jobs, runtime


@pytest.mark.parametrize(
    "case",
    [
        "absent",
        "symlink",
        "world",
        "directory",
        "expired",
        "wrong_job",
        "wrong_binding",
        "extra",
        "trailing",
        "duplicate",
        "oversize",
        "hardlink",
        "revoked",
        "ok",
    ],
)
def test_operator(case: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path.resolve()
    root.chmod(0o700)
    monkeypatch.setattr(jobs, "ROOT", root)
    row = Execution(id=uuid4(), binding="1" * 64)
    path = root / f"{row.id}.json"
    permit = jobs.Permit(
        authorization=uuid4(),
        job=uuid4() if case == "wrong_job" else row.id,
        binding="0" * 64 if case == "wrong_binding" else row.binding,
        expires=datetime.now(UTC) + timedelta(seconds=-10 if case == "expired" else 60),
    )
    raw = permit.model_dump_json()
    if case == "extra":
        raw = raw[:-1] + ',"argv":["sh"]}'
    if case == "duplicate":
        raw = '{"job":"invalid",' + raw[1:]
    if case == "trailing":
        raw += "{}"
    if case == "oversize":
        raw += " " * 4097
    if case != "absent":
        path.write_text(raw)
        path.chmod(0o644 if case == "world" else 0o600)
    if case == "directory":
        root.chmod(0o755)
    if case == "hardlink":
        (root / "link").hardlink_to(path)
    if case == "symlink":
        path.symlink_to(path.rename(root / "other"))
    if case == "revoked":
        assert jobs.operator(row) == permit
        path.unlink()
    if case == "ok":
        assert jobs.operator(row) == permit
    else:
        with pytest.raises((OSError, ValueError, Unsafe)):
            jobs.operator(row)


class Simulated(Fake):
    def preflight(self) -> None:
        if self.scenario == "unavailable":
            raise Unsafe

    def call(self, *args: str) -> str:
        if args == ("ps", "-aq"):
            return CID if self.scenario == "occupied" else ""
        if args[0] == "rm" and self.scenario == "lost":
            raise OSError
        result = super().call(*args)
        if args[0] != "container":
            return result
        obj = json.loads(result)
        obj.update(Path=self.cmd[0], Args=self.cmd[1:])
        obj["State"]["Error"] = ""
        obj["HostConfig"].update(PidsLimit=16, Tmpfs={"/scratch": scratch(runtime.LIMITS)})
        if self.scenario == "substitution":
            obj["Args"][2] = "untrusted"
        return json.dumps(obj)

    def start(self, cid: str, payload: bytes, p: Policy, c: Capture) -> None:
        assert payload == runtime.transfer(ORIGINAL)
        assert self.cmd[3] == runtime.HARNESS and self.cmd[4] == sha(ORIGINAL)
        super().start(cid, payload, p, c)
        if c.passed:
            c.count = 77
        if self.scenario == "forged":
            c.passed = False
        if self.scenario == "not_ready":
            c.ready = False
        if self.scenario == "malformed":
            self.state["ExitCode"] = True
        elif self.state.get("ExitCode") == 0:
            self.state["ExitCode"] = 10 if self.scenario != "fail" else 15


@pytest.mark.parametrize(
    "case,status",
    [
        ("ok", "passed"),
        ("fail", "failed"),
        ("oom", "oom"),
        ("timeout", "timeout"),
        ("flood", "overflow"),
        ("identity", "cleanup_uncertain"),
        ("leak", "cleanup_uncertain"),
        ("lost", "cleanup_uncertain"),
        *[
            (k, "infrastructure_error")
            for k in (
                "unsafe",
                "substitution",
                "unavailable",
                "malformed",
                "error",
                "occupied",
                "not_ready",
                "forged",
                "no_exit",
                "failure",
            )
        ],
    ],
)
def test_adapter(monkeypatch: pytest.MonkeyPatch, case: str, status: str) -> None:
    fake = Simulated(case)
    monkeypatch.setattr(runtime, "Docker", lambda: fake)
    result = runtime.execute(uuid4(), ORIGINAL, threading.Event(), lambda: True)
    assert result.status == status and "PRIVATE" not in result.model_dump_json()
    if case in ("identity", "unsafe", "substitution", "unavailable", "occupied"):
        assert "start" not in fake.calls
    if case == "identity":
        assert "rm" not in fake.calls
    if case == "flood":
        assert result.truncated and result.captured == 4096
    if case == "timeout":
        assert "kill" in fake.calls and result.cleanup == "removed"


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"\xff",
        ORIGINAL + b" ",
        b"x" * 1025,
        b"../pricing.py",
        b"PASS\n",
        ORIGINAL + b"\n# extra",
    ],
)
def test_transfer(data: bytes) -> None:
    with pytest.raises(Unsafe):
        runtime.transfer(data)


def test_definition() -> None:
    ast.parse(runtime.HARNESS)
    assert runtime.CASES == ((10, 3, 30), (7, 4, 28), (0, 5, 0), (9, 0, 0), (5, 1, 5))
    assert runtime.definition()["artifacts"] == "none"
    assert [
        sum((a + b) != n for a, b, n in runtime.CASES),
        sum((a * b) != n for a, b, n in runtime.CASES),
    ] == [5, 0]


@pytest.mark.parametrize(
    "case",
    [
        "hash",
        "grant",
        "job",
        "binding",
        "unknown",
        "code",
        "truncated",
        "not_verified",
        "bytes",
        "status",
        "artifact",
        "malformed",
    ],
)
def test_result_tampering(case: str) -> None:
    uid = uuid4()
    grant = jobs.Permit(
        job=uid,
        authorization=uuid4(),
        binding="f" * 64,
        expires=datetime.now(UTC) + timedelta(minutes=1),
    )
    row = Execution(
        id=uid,
        binding=grant.binding,
        permit_id=grant.authorization,
        permit=grant.model_dump_json(),
        phase="running",
    )
    jobs.seal(
        row,
        datetime.now(UTC),
        runtime.Outcome(status="passed", cleanup="removed", verified=True, captured=77, code=10),
    )
    assert jobs.review(row)["counts"] == (5, 0, 0)
    raw = json.loads(row.evidence or "")
    if case == "grant":
        row.permit_id = uuid4()
    if case == "job":
        raw["job"] = str(uuid4())
    if case == "binding":
        raw["binding"] = "0" * 64
    raw["result"].update(
        {
            "unknown": {"cleanup": "unknown"},
            "code": {"code": 11},
            "truncated": {"truncated": True},
            "not_verified": {"verified": False},
            "bytes": {"captured": 4097},
            "status": {"status": "failed"},
            "artifact": {"file": "private"},
        }.get(case, {})
    )
    row.evidence = "{" if case == "malformed" else json.dumps(raw, separators=(",", ":"))
    row.checksum = "0" * 64 if case == "hash" else sha(row.evidence.encode())
    with pytest.raises((Unsafe, ValueError)):
        jobs.review(row)


@pytest.mark.parametrize("when", [1, 2])
def test_denial_at_launch(monkeypatch: pytest.MonkeyPatch, when: int) -> None:
    fake = Simulated("ok")
    monkeypatch.setattr(runtime, "Docker", lambda: fake)
    checks = iter([True] * (when - 1) + [False])
    result = runtime.execute(uuid4(), ORIGINAL, threading.Event(), lambda: next(checks))
    assert result.status == "infrastructure_error" and "start" not in fake.calls
    assert ("rm" in fake.calls) == (when == 2)


def test_cancel_during_attach(monkeypatch: pytest.MonkeyPatch) -> None:
    stop = threading.Event()

    class Running(Simulated):
        def start(self, cid: str, payload: bytes, p: Policy, c: Capture) -> None:
            self.state.update(Running=True, Status="running")
            stop.set()
            for _ in range(100):
                if "kill" in self.calls:
                    return
                threading.Event().wait(0.01)
            pytest.fail("cancellation did not interrupt the running container")

    fake = Running("ok")
    monkeypatch.setattr(runtime, "Docker", lambda: fake)
    result = runtime.execute(uuid4(), ORIGINAL, stop, lambda: True)
    assert result.cleanup == "removed" and result.status != "passed"


def test_cli_denies_untrusted_arguments(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from scripts.bounded import main

    monkeypatch.setattr("sys.argv", ["bounded", "run", "private"])
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 2 and "private" not in capsys.readouterr().err
    monkeypatch.setattr("sys.argv", ["bounded", "run", str(uuid4())])
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 2


@pytest.mark.parametrize(
    "field",
    [
        "proposal_id",
        "snapshot_id",
        "revision_id",
        "base_sha",
        "task_digest",
        "diff",
        "variant",
        "fixture",
        "policy",
    ],
)
def test_permit_binding(field: str, monkeypatch: pytest.MonkeyPatch) -> None:
    from test_patching import SOURCE, proposal

    saved = proposal(SOURCE)
    before = jobs.binding(saved, "original")
    variant = "original"
    if field == "variant":
        variant = "patched"
    elif field == "fixture":
        monkeypatch.setattr(runtime, "HARNESS", runtime.HARNESS + "\n")
    elif field == "policy":
        monkeypatch.setattr(runtime, "LIMITS", Policy(seconds=1))
    else:
        saved = saved.model_copy(update={field: uuid4() if field.endswith("_id") else "changed"})
    assert jobs.binding(saved, variant) != before


@pytest.mark.parametrize("case", ["unexpected", "symlink", "partial", "preimage", "diff"])
def test_disposable_failure(case: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import asyncio
    from typing import cast
    from uuid import UUID

    from sqlalchemy.ext.asyncio import AsyncSession
    from test_patching import SOURCE, proposal

    from factory.contracts import Specification
    from factory.jobs import Jobs
    from factory.patching.models import PatchError
    from factory.patching.synthetic import FILE, fixture, specification
    from factory.repositories.workspace import Snapshot, TaskKey

    manager = fixture(tmp_path.resolve())
    p = proposal(SOURCE)
    spec = specification(p.job_id, manager.policy.grants[0])
    p = p.model_copy(update={"task_digest": spec.digest(), "base_sha": spec.base_sha})
    if case == "diff":
        p = p.model_copy(update={"diff": "forged"})

    async def current(db: AsyncSession, key: TaskKey) -> Specification:
        return spec

    async def lock(self: Jobs, uid: UUID, *, lock: bool) -> None:
        assert lock

    monkeypatch.setattr(Jobs, "get", lock)
    monkeypatch.setattr(jobs, "current", current)
    monkeypatch.setattr(jobs, "fixture", lambda base: manager)
    original = Snapshot.read

    def injected(self: Snapshot, path: str) -> bytes:
        target = self.path / FILE
        if case == "unexpected":
            (self.path / "extra").touch()
        if case == "symlink":
            target.unlink()
            target.symlink_to(manager.policy.grants[0].source / FILE)
        if case == "partial":
            raise OSError
        if case == "preimage":
            target.write_bytes(b"changed")
        return original(self, path)

    monkeypatch.setattr(Snapshot, "read", injected)
    with pytest.raises((OSError, Unsafe, ValueError, PatchError)):
        asyncio.run(jobs.materialize(cast(AsyncSession, object()), p, "patched"))
    assert not list(manager.root.iterdir())
    assert (manager.policy.grants[0].source / FILE).read_bytes() == ORIGINAL
