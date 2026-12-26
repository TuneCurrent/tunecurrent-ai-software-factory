import asyncio
import json
import os
import subprocess
import sys
import time
from dataclasses import replace
from pathlib import Path
from typing import Any, cast
from uuid import uuid4

import pytest
from pydantic import ValidationError

from factory.sandbox import docker
from factory.sandbox.docker import (
    LABEL,
    Capture,
    Docker,
    Identity,
    NamespaceRequired,
    Unsafe,
    _attach,
    command,
    create_args,
    scratch,
)
from factory.sandbox.inputs import encode
from factory.sandbox.models import IMAGE, Policy, Workload
from factory.sandbox.runtime import _run
from scripts.repository_demo import fixture
from scripts.sandbox_demo import demo

CID = "a" * 64
P = Policy()
W = Workload.hello


@pytest.mark.parametrize(
    "key,value",
    [
        ("cpu", 0.51),
        ("cpu", float("nan")),
        ("cpu", False),
        ("seconds", 31),
        ("seconds", "1"),
        ("memory_mib", 257),
        ("pids", 65),
        ("output_bytes", 65537),
        ("scratch_mib", 33),
        ("image", "alpine"),
        ("env", {}),
        ("mount", "/var/run/docker.sock"),
        ("network", "host"),
        ("argv", ["anything"]),
        ("privileged", True),
        ("approval", "approved"),
        ("plan", {}),
    ],
)
def test_policy(key: str, value: object) -> None:
    with pytest.raises(ValidationError):
        Policy.model_validate({key: value})


def test_flags() -> None:
    run = uuid4()
    args = create_args(run, W, P)
    assert args[args.index(IMAGE) + 1 :] == command(W, P)
    assert {"--init", "--read-only", "--interactive"} <= set(args)
    for flag, expected in {
        "--name": "tc-fixture-" + run.hex,
        "--label": LABEL + "=" + run.hex,
        "--network": "none",
        "--ipc": "none",
        "--cgroupns": "private",
        "--cap-drop": "ALL",
        "--security-opt": "no-new-privileges",
        "--user": "65532:65532",
        "--pull": "never",
        "--cpus": "0.5",
        "--memory": "256m",
        "--memory-swap": "256m",
        "--pids-limit": "64",
        "--ulimit": "nofile=128:128",
        "--log-driver": "none",
        "--tmpfs": "/scratch:" + scratch(P),
    }.items():
        assert args[args.index(flag) + 1] == expected
    assert not set(args) & {
        "--volume",
        "--mount",
        "--env",
        "--device",
        "--privileged",
        "--userns",
        "--pid",
    }
    assert "unconfined" not in " ".join(args)


def metadata() -> dict[str, Any]:
    return dict(
        Image="image-id",
        Mounts=[],
        State={"Status": "created", "Running": False},
        Config=dict(
            WorkingDir="", Image=IMAGE, User="65532:65532", Cmd=command(W, P), Env=["LANG=C"]
        ),
        HostConfig=dict(
            NetworkMode="none",
            IpcMode="none",
            CgroupnsMode="private",
            PidMode="",
            UsernsMode="",
            Privileged=False,
            ReadonlyRootfs=True,
            Init=True,
            CapDrop=["ALL"],
            NanoCpus=500000000,
            Memory=268435456,
            MemorySwap=268435456,
            PidsLimit=64,
            Tmpfs={"/scratch": scratch(P)},
            Ulimits=[dict(Name="nofile", Soft=128, Hard=128)],
            SecurityOpt=["no-new-privileges"],
            LogConfig={"Type": "none"},
        ),
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("UsernsMode", "host"),
        ("NetworkMode", "bridge"),
        ("PidMode", "host"),
        ("IpcMode", "host"),
        ("Privileged", True),
        ("CapAdd", ["SYS_ADMIN"]),
        ("ReadonlyRootfs", False),
        ("Init", False),
        ("SecurityOpt", ["seccomp=unconfined"]),
        ("Binds", ["/var/run/docker.sock:/socket"]),
        ("Devices", ["dev"]),
        ("MemorySwap", -1),
        ("PidsLimit", 0),
        ("Tmpfs", {}),
        ("NanoCpus", 0),
        ("Image", "alpine"),
        ("Env", ["SECRET"]),
        ("Cmd", ["sh"]),
        ("User", "root"),
    ],
)
def test_inspect_denial(field: str, value: object) -> None:
    engine = Docker()
    engine.image = {"Id": "image-id", "Config": {"Env": ["LANG=C"]}}
    obj = metadata()
    engine.validate(obj, W, P)
    obj["Config" if field in obj["Config"] else "HostConfig"][field] = value
    with pytest.raises(Unsafe):
        engine.validate(obj, W, P)


class Fake(Docker):
    def __init__(self, scenario: str):
        super().__init__()
        self.scenario = scenario
        self.calls: list[str] = []
        self.state = {"Running": False, "Status": "created"}
        self.image = {"Id": "image-id", "Config": {"Env": ["LANG=C"]}}

    def preflight(self) -> None:
        pass

    def call(self, *args: str) -> str:
        self.calls.append(args[0])
        if args[0] == "create":
            self.cmd = list(args[args.index(IMAGE) + 1 :])
            self.name = args[args.index("--name") + 1]
            return CID
        if args[0] == "container":
            obj = metadata()
            obj["Config"]["Cmd"] = self.cmd
            obj["HostConfig"]["Memory"] = obj["HostConfig"]["MemorySwap"] = int(self.cmd[-4])
            obj.update(Id=CID, Name="/" + self.name, State=self.state)
            obj["Config"]["Labels"] = {LABEL: self.name.removeprefix("tc-fixture-")}
            if self.scenario == "identity":
                obj["Name"] = "/other"
            if self.scenario == "unsafe":
                obj["HostConfig"]["Privileged"] = True
            return json.dumps(obj)
        if args[0] == "kill":
            assert args[-1] == CID
            if self.scenario != "no_exit":
                self.state.update(Running=False, Status="exited", ExitCode=137, OOMKilled=False)
        if args[0] == "rm":
            assert args == ("rm", "--force", CID)
        if args[0] == "ps" and self.scenario == "leak":
            return CID
        return ""

    def start(self, cid: str, payload: bytes, p: Policy, c: Capture) -> None:
        assert cid == CID
        self.calls.append("start")
        self.state.update(Running=True, Status="running")
        c.ready = True
        match self.scenario:
            case "timeout" | "no_exit":
                c.timeout = True
            case "flood":
                c.overflow = True
                c.count = p.output_bytes
            case "cancel":
                raise asyncio.CancelledError
            case "interrupt":
                raise KeyboardInterrupt
            case "error":
                raise OSError("PRIVATE")
            case _:
                c.passed = True
                self.state.update(
                    Running=False,
                    Status="exited",
                    OOMKilled=self.scenario == "oom",
                    ExitCode={"oom": 137, "failure": 92}.get(self.scenario, 0),
                )


@pytest.mark.parametrize(
    "scenario,expected",
    [
        ("ok", "completed"),
        ("failure", "failed"),
        ("timeout", "timed_out"),
        ("oom", "out_of_memory"),
        ("flood", "output_limit"),
        ("error", "infrastructure_error"),
        ("leak", "infrastructure_error"),
        ("unsafe", "infrastructure_error"),
        ("identity", "infrastructure_error"),
        ("no_exit", "infrastructure_error"),
    ],
)
def test_lifecycle(scenario: str, expected: str) -> None:
    engine = Fake(scenario)
    r = _run(engine, Workload.process_pressure, P)
    assert r.outcome == expected and r.execution_not_authorized
    assert "PRIVATE" not in r.model_dump_json() and engine.calls.count("start") <= 1
    assert r.truncated == (scenario == "flood")
    if scenario == "identity":
        assert r.cleanup == "identity_mismatch" and "rm" not in engine.calls
    else:
        assert "rm" in engine.calls
    if scenario == "no_exit":
        assert r.kill_requested and not r.termination_observed
    if scenario == "unsafe":
        assert "start" not in engine.calls


@pytest.mark.parametrize(
    "scenario,error", [("cancel", asyncio.CancelledError), ("interrupt", KeyboardInterrupt)]
)
def test_interruption(scenario: str, error: type[BaseException]) -> None:
    engine = Fake(scenario)
    with pytest.raises(error):
        _run(engine, W, P)
    assert engine.calls[-4:] == ["kill", "container", "rm", "ps"]


def test_snapshot(tmp_path: Path) -> None:
    m, key, s, g = fixture(tmp_path.resolve())
    p = Policy(memory_mib=96, output_bytes=1024)
    with m._materialize(key, s, g.paths[:2]) as snap:
        with pytest.raises(ValueError):
            encode(snap, key, s, P)
        for bad in (
            replace(key, digest="f" * 64),
            replace(key, number=2),
            replace(key, revision_id=uuid4()),
            replace(key, job_id=uuid4()),
        ):
            with pytest.raises(ValueError):
                encode(snap, bad, s, p)
        with pytest.raises(ValueError):
            encode(replace(snap, manifest=replace(snap.manifest, base_sha="0" * 40)), key, s, p)
        result = _run(Fake("ok"), Workload.read_only_probe, p, (snap, key, s))
        assert (
            result.outcome == "completed"
            and result.snapshot_id == snap.manifest.snapshot_id
            and "historical" not in result.model_dump_json()
        )
        (snap.path / "README.md").write_text("tamper")
        with pytest.raises(ValueError):
            encode(snap, key, s, p)


def test_no_arbitrary_text() -> None:
    engine = Fake("ok")
    with pytest.raises(ValueError):
        _run(engine, cast(Workload, "hello"), P)
    assert not engine.calls
    with pytest.raises(Identity):
        engine.inspect(uuid4(), "unrelated")


def test_routing(monkeypatch: pytest.MonkeyPatch) -> None:
    for variable in ("DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_CONFIG", "HOME"):
        monkeypatch.setenv(variable, "desktop-linux")
    engine = Docker()
    assert engine.argv == [
        "docker",
        "--host",
        f"unix://{docker.HOME}/.colima/factory-sandbox/docker.sock",
    ]
    assert "desktop-linux" not in engine.env.values()
    with pytest.raises(TypeError):
        Docker(**cast(Any, {"endpoint": "desktop-linux"}))


@pytest.mark.parametrize(
    "old,new,error",
    [
        ("factory-id", "other-id", Identity),
        ("colima-factory-sandbox", "docker-desktop", Identity),
        ("100000.100000", "0.0", Identity),
        ("aarch64", "x86_64", Identity),
        (" 2 ", " 1 ", Identity),
        ("name=seccomp,profile=builtin", "", Unsafe),
        ("name=userns", "", NamespaceRequired),
    ],
)
def test_preflight(
    monkeypatch: pytest.MonkeyPatch, old: str, new: str, error: type[Exception]
) -> None:
    engine = Docker()
    monkeypatch.setattr(docker, "pinned_id", lambda: "factory-id")
    info = (
        "factory-id colima-factory-sandbox /var/lib/docker/100000.100000 linux aarch64 2 "
        "[name=seccomp,profile=builtin name=userns]"
    )
    monkeypatch.setattr(engine, "call", lambda *args: info.replace(old, new))
    with pytest.raises(error):
        engine.preflight()


def test_private_socket(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path.resolve()
    pin = root / "id"
    pin.write_text(str(uuid4()) + "\n")
    pin.chmod(0o600)
    sock = root / "s"
    monkeypatch.setattr(docker, "PIN", pin)
    monkeypatch.setattr(docker, "SOCKET", sock)
    sock.touch(mode=0o600)
    with pytest.raises(Identity):
        docker.pinned_id()
    # No socket bind or live engine required by the offline suite.
    monkeypatch.setattr(Path, "is_socket", lambda self: True)
    assert docker.pinned_id() == pin.read_text().strip()
    for file in (sock, pin):
        file.chmod(0o644)
        with pytest.raises(Identity):
            docker.pinned_id()
        file.chmod(0o600)
    link = root / "alias"
    link.symlink_to(sock)
    monkeypatch.setattr(docker, "SOCKET", link)
    with pytest.raises(Identity):
        docker.pinned_id()


@pytest.mark.parametrize("invalid", ["bad", "x" * 36, "AAAAAAAA-AAAA-AAAA-AAAA-AAAAAAAAAAAA"])
def test_invalid_pin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, invalid: str) -> None:
    root = tmp_path.resolve()
    sock = root / "sock"
    sock.touch(mode=0o600)
    pin = root / "id"
    pin.write_text(invalid + "\n")
    pin.chmod(0o600)
    monkeypatch.setattr(docker, "SOCKET", sock)
    monkeypatch.setattr(docker, "PIN", pin)
    monkeypatch.setattr(Path, "is_socket", lambda self: True)
    with pytest.raises((Identity, ValueError)):
        docker.pinned_id()


@pytest.mark.parametrize("mode", ["flood", "timeout", "pass"])
def test_attach(mode: str) -> None:
    source = """import sys,time
print('READY',flush=True)
assert sys.stdin.buffer.read()==b'[]'
if sys.argv[1]=='timeout': time.sleep(3)
elif sys.argv[1]=='flood': sys.stderr.write('private'*500)
else: print('PASS')
"""
    with subprocess.Popen(
        [sys.executable, "-Ic", source, mode],
        shell=False,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    ) as proc:
        try:
            capture = Capture()
            _attach(proc, b"[]", Policy(output_bytes=128), time.monotonic() + 1, capture)
            assert capture.ready and capture.count <= 128 and "private" not in repr(capture)
            assert capture.timeout == (mode == "timeout") and capture.overflow == (mode == "flood")
            assert capture.passed == (mode == "pass")
        finally:
            if proc.poll() is None:
                proc.kill()


@pytest.mark.sandbox_live
@pytest.mark.skipif(
    os.getenv("FACTORY_SANDBOX_LIVE") != "1", reason="Explicit make sandbox-live only"
)
def test_live() -> None:
    demo()


def test_docker_cli_pipes(monkeypatch: pytest.MonkeyPatch) -> None:
    original = subprocess.Popen
    seen = []

    def substitute(args: list[str], **kwargs: Any) -> subprocess.Popen[bytes]:
        assert kwargs["shell"] is False and set(kwargs["env"]) == {"PATH", "HOME", "LANG"}
        seen.append(args)
        if "start" in args:
            return original(
                [
                    sys.executable,
                    "-Ic",
                    "import sys; print('READY',flush=True); sys.stdin.buffer.read(); print('PASS')",
                ],
                **kwargs,
            )
        return original([sys.executable, "-Ic", "print('bounded')"], **kwargs)

    monkeypatch.setattr(subprocess, "Popen", substitute)
    engine = Docker()
    assert engine.call("info") == "bounded"
    capture = Capture()
    engine.start(CID, b"[]", P, capture)
    assert capture.passed and seen == [engine.argv + ["info"], engine.argv + ["start", "-ai", CID]]


def test_create_error_recovery(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = Fake("ok")
    original = engine.call

    def interrupted(*args: str) -> str:
        output = original(*args)
        if args[0] == "create":
            raise subprocess.TimeoutExpired("private", 1)
        return output

    monkeypatch.setattr(engine, "call", interrupted)
    result = _run(engine, W, P)
    assert result.cleanup == "removed" and result.outcome == "infrastructure_error"
    assert "start" not in engine.calls and "private" not in result.model_dump_json()
