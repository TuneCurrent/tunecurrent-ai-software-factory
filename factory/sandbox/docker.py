"""Dedicated local Colima adapter. Never inherit Docker host or proxy options."""

import hashlib
import json
import os
import pwd
import re
import secrets
import selectors
import stat
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID

from factory.sandbox.models import IMAGE, Policy, Workload

LABEL = "org.tunecurrent.synthetic"
GUEST = Path(__file__).with_name("guest.py").read_text()
MIB = 1 << 20
IMAGE_ID = "sha256:4a40660ba99cf34ecfa103ce132f70c5b240c60c1254a94276b3ec3cb58d4c91"
IMAGE_ENV_HASH = "096b7f2c3d2eb90687d22c1246c5a5abf4272137ae239c206ed6be01ae7d8ac3"


class Unsafe(Exception):
    pass


class NamespaceRequired(Unsafe):
    pass


class Identity(Unsafe):
    pass


def _metadata(raw: str) -> dict[str, Any]:
    def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result = dict(pairs)
        if len(result) != len(pairs):
            raise Unsafe
        return result

    if len(raw.encode()) > 131072:
        raise Unsafe
    try:
        value = json.loads(raw, object_pairs_hook=unique)
    except (ValueError, RecursionError):
        raise Unsafe from None
    if not isinstance(value, dict):
        raise Unsafe
    return value


def scratch(p: Policy) -> str:
    return f"rw,noexec,nosuid,nodev,size={p.scratch_mib}m,mode=0700,uid=65532,gid=65532"


def command(w: Workload, p: Policy) -> list[str]:
    return [
        "python",
        "-IBu",
        "-c",
        GUEST,
        w.value,
        str(round(p.cpu * 1000)),
        str(p.memory_mib * MIB),
        str(p.pids),
        str(p.scratch_mib * MIB),
        str(p.seconds),
    ]


def create_args(run: UUID, w: Workload, p: Policy) -> list[str]:
    return [
        "create",
        "--interactive",
        "--name",
        "tc-fixture-" + run.hex,
        "--label",
        LABEL + "=" + run.hex,
        "--platform",
        "linux/arm64",
        "--pull",
        "never",
        "--init",
        "--network",
        "none",
        "--ipc",
        "none",
        "--cgroupns",
        "private",
        "--read-only",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--user",
        "65532:65532",
        "--cpus",
        str(p.cpu),
        "--memory",
        f"{p.memory_mib}m",
        "--memory-swap",
        f"{p.memory_mib}m",
        "--pids-limit",
        str(p.pids),
        "--ulimit",
        "nofile=128:128",
        "--log-driver",
        "none",
        "--tmpfs",
        "/scratch:" + scratch(p),
        IMAGE,
        *command(w, p),
    ]


def check_config(meta: dict[str, Any], w: Workload, p: Policy) -> None:
    host = meta["HostConfig"]
    cfg = meta["Config"]
    expected = {
        "NetworkMode": "none",
        "IpcMode": "none",
        "CgroupnsMode": "private",
        "PidMode": "",
        "UsernsMode": "",
        "Privileged": False,
        "ReadonlyRootfs": True,
        "Init": True,
        "CapDrop": ["ALL"],
        "NanoCpus": round(p.cpu * 1e9),
        "Memory": p.memory_mib * MIB,
        "MemorySwap": p.memory_mib * MIB,
        "PidsLimit": p.pids,
        "Tmpfs": {"/scratch": scratch(p)},
        "Ulimits": [{"Name": "nofile", "Soft": 128, "Hard": 128}],
    }
    if any(type(host.get(k)) is not type(v) or host[k] != v for k, v in expected.items()) or any(
        host.get(k)
        for k in (
            "Binds",
            "VolumesFrom",
            "Devices",
            "DeviceRequests",
            "CapAdd",
            "Mounts",
            "ExtraHosts",
            "GroupAdd",
            "Links",
            "Dns",
            "DnsSearch",
            "DnsOptions",
            "NetworkAliases",
            "PortBindings",
            "PublishAllPorts",
            "Sysctls",
            "DeviceCgroupRules",
        )
    ):
        raise Unsafe
    networks = meta.get("NetworkSettings", {}).get("Networks") or {}
    if set(networks) - {"none"} or any(
        n.get("Aliases") or n.get("Links") for n in networks.values()
    ):
        raise Unsafe
    if (
        host["SecurityOpt"] not in (["no-new-privileges"], ["no-new-privileges=true"])
        or host["LogConfig"]["Type"] != "none"
        or meta["Mounts"]
        or cfg.get("Volumes")
        or cfg["User"] != "65532:65532"
        or cfg["Image"] != IMAGE
        or cfg["Cmd"] != command(w, p)
        or cfg.get("Entrypoint")
        or cfg.get("Tty")
        or cfg.get("Healthcheck")
        or cfg.get("ExposedPorts")
        or cfg.get("WorkingDir") not in ("", "/")
    ):
        raise Unsafe


@dataclass
class Capture:
    ready: bool = False
    passed: bool = False
    count: int = 0
    timeout: bool = False
    overflow: bool = False


def _attach(
    proc: subprocess.Popen[bytes], payload: bytes, p: Policy, end: float, c: Capture
) -> None:
    assert proc.stdout and proc.stdin
    challenge = secrets.token_hex(16).encode() + b"\n"
    ready = b"READY " + challenge
    expected = ready + b"PASS " + challenge
    if proc.stdin.write(challenge) != len(challenge):
        raise Unsafe
    proc.stdin.flush()
    output = bytearray()
    with selectors.DefaultSelector() as selector:
        selector.register(proc.stdout, selectors.EVENT_READ)
        os.set_blocking(proc.stdin.fileno(), False)
        while selector.get_map():
            left = end - time.monotonic()
            if left <= 0 or not (events := selector.select(left)):
                c.timeout = True
                return
            for event, _ in events:
                if event.fileobj is proc.stdin:
                    payload = payload[os.write(event.fd, payload[:4096]) :]
                    if not payload:
                        selector.unregister(proc.stdin)
                        proc.stdin.close()
                    continue
                block = os.read(event.fd, min(8192, p.output_bytes - c.count + 1))
                if not block:
                    selector.unregister(proc.stdout)
                    continue
                if len(block) + c.count > p.output_bytes:
                    c.count = p.output_bytes
                    c.overflow = True
                    return
                output.extend(block)
                c.count += len(block)
                if not c.ready and not ready.startswith(output):
                    raise Unsafe
                if not c.ready and output == ready:
                    c.ready = True
                    selector.register(proc.stdin, selectors.EVENT_WRITE)
    c.passed = output == expected and not payload
    try:
        proc.wait(timeout=max(0, end - time.monotonic()))
    except subprocess.TimeoutExpired:
        c.timeout = True


HOME = Path(pwd.getpwuid(os.getuid()).pw_dir)
PROFILE = HOME / ".colima/factory-sandbox"
SOCKET = PROFILE / "docker.sock"
PIN = PROFILE / "factory-engine-id"


def pinned_id() -> str:
    for path in (SOCKET, PIN):
        info = path.lstat()
        if path.resolve(strict=True) != path or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise Identity
    if not SOCKET.is_socket() or not stat.S_ISREG(info.st_mode) or info.st_size != 37:
        raise Identity
    value = PIN.read_text().strip()
    if str(UUID(value)) != value:
        raise Identity
    return value


class Docker:
    def __init__(self) -> None:
        self.env = {"PATH": os.environ["PATH"], "HOME": str(HOME), "LANG": "C"}

    @property
    def argv(self) -> list[str]:
        return ["docker", "--host", "unix://" + str(SOCKET)]

    def call(self, *args: str) -> str:
        end = time.monotonic() + 8
        with subprocess.Popen(
            [*self.argv, *args],
            env=self.env,
            shell=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        ) as proc:
            assert proc.stdout
            output = bytearray()
            try:
                with selectors.DefaultSelector() as selector:
                    selector.register(proc.stdout, selectors.EVENT_READ)
                    while selector.select(max(0, end - time.monotonic())):
                        block = os.read(proc.stdout.fileno(), 8192)
                        if not block:
                            break
                        output.extend(block)
                        if len(output) > 131072:
                            raise Unsafe
                    else:
                        raise Unsafe
                if proc.wait(timeout=max(0, end - time.monotonic())):
                    raise Unsafe
                return output.decode().strip()
            finally:
                if proc.poll() is None:
                    proc.kill()

    def preflight(self) -> None:
        expected = pinned_id()
        info = self.call(
            "info",
            "--format",
            "{{.ID}} {{.Name}} {{.DockerRootDir}} {{.OSType}} {{.Architecture}} "
            "{{.CgroupVersion}} {{.SecurityOptions}}",
        )
        prefix = f"{expected} colima-factory-sandbox /var/lib/docker/100000.100000 linux aarch64 2 "
        if not info.startswith(prefix):
            raise Identity
        options = info.removeprefix(prefix).strip("[]").split()
        if "name=seccomp,profile=builtin" not in options:
            raise Unsafe
        if "name=userns" not in options:
            raise NamespaceRequired
        self.image = _metadata(self.call("image", "inspect", IMAGE, "--format", "{{json .}}"))
        env = json.dumps(self.image["Config"]["Env"], separators=(",", ":")).encode()
        if (
            self.image["Id"] != IMAGE_ID
            or not isinstance(self.image["RepoDigests"], list)
            or IMAGE not in self.image["RepoDigests"]
            or hashlib.sha256(env).hexdigest() != IMAGE_ENV_HASH
            or self.image["Config"].get("Entrypoint")
            or self.image["Config"].get("Cmd") != ["python3"]
            or self.image["Config"].get("Healthcheck")
            or self.image["Architecture"] != "arm64"
            or self.image["Os"] != "linux"
            or self.image["Config"].get("Volumes")
        ):
            raise Unsafe

    def inspect(self, run: UUID, cid: str) -> dict[str, Any]:
        name = "tc-fixture-" + run.hex
        if cid and not re.fullmatch("[a-f0-9]{64}", cid):
            raise Identity
        meta = _metadata(self.call("container", "inspect", cid or name, "--format", "{{json .}}"))
        if (
            not re.fullmatch("[a-f0-9]{64}", meta["Id"])
            or (cid and meta["Id"] != cid)
            or meta["Name"] != "/" + name
            or meta["Config"]["Labels"].get(LABEL) != run.hex
        ):
            raise Identity
        return meta

    def validate(self, meta: dict[str, Any], w: Workload, p: Policy) -> None:
        check_config(meta, w, p)
        if (
            meta["Image"] != self.image["Id"]
            or meta["Config"]["Env"] != self.image["Config"]["Env"]
            or meta["State"]["Status"] != "created"
        ):
            raise Unsafe

    def start(self, cid: str, payload: bytes, p: Policy, c: Capture) -> None:
        end = time.monotonic() + p.seconds
        with subprocess.Popen(
            [*self.argv, "start", "-ai", cid],
            shell=False,
            env=self.env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        ) as proc:
            try:
                _attach(proc, payload, p, end, c)
            finally:
                if proc.poll() is None:
                    proc.kill()
