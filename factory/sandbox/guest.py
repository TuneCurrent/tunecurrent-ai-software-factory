"""Trusted, standalone Python source passed verbatim to the pinned interpreter."""

import base64
import errno
import fcntl
import hashlib
import json
import os
import resource
import signal
import socket
import sys
import time
from pathlib import Path


def require(condition: bool) -> None:
    if not condition:
        raise SystemExit(91)


def check_kernel(cpu: int, memory: int, pids: int, scratch: int) -> None:
    status = dict(line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines())
    require(os.getuid() == os.getgid() == 65532 and int(status["NoNewPrivs"]) == 1)
    require(
        int(status["Seccomp"]) == 2
        and all(
            int(status[key], 16) == 0 for key in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb")
        )
    )
    require(resource.getrlimit(resource.RLIMIT_NOFILE) == (128, 128))
    require(set(os.listdir("/sys/class/net")) == {"lo"})
    cg = Path("/sys/fs/cgroup")
    quota, period = map(int, (cg / "cpu.max").read_text().split())
    require(0 < quota * 1000 <= cpu * period)
    for name, bound in (("memory.max", memory), ("memory.swap.max", 0), ("pids.max", pids)):
        require(int((cg / name).read_text()) == bound)
    fs = os.statvfs("/scratch")
    require(fs.f_blocks * fs.f_frsize == scratch and bool(os.statvfs("/").f_flag & os.ST_RDONLY))
    mount = next(
        line.split()
        for line in Path("/proc/mounts").read_text().splitlines()
        if line.split()[1] == "/scratch"
    )
    require(mount[2] == "tmpfs" and {"noexec", "nosuid", "nodev", "rw"} <= set(mount[3].split(",")))
    for kind in ("uid", "gid"):
        mapping = Path(f"/proc/self/{kind}_map").read_text().splitlines()
        ranges = [tuple(map(int, line.split())) for line in mapping]
        if ranges != [(0, 100000, 65536)]:
            raise SystemExit(90)
        require(any(start <= 65532 < start + size for start, _, size in ranges))


def input_area() -> list[int]:
    files: list[int] = []
    if sys.platform != "linux":
        raise SystemExit(91)
    for _, digest, encoded in json.loads(sys.stdin.buffer.read(1500001)):
        data = base64.b64decode(encoded, validate=True)
        fd = os.memfd_create("verified-input", os.MFD_ALLOW_SEALING)
        require(os.write(fd, data) == len(data))
        fcntl.fcntl(
            fd,
            fcntl.F_ADD_SEALS,
            fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL,
        )
        require(hashlib.sha256(os.pread(fd, len(data), 0)).hexdigest() == digest)
        files.append(fd)
    return files


def fixture(name: str, files: list[int], pids: int, scratch: int) -> None:
    if name == "hello":
        return
    if name == "cpu_spin":
        while True:
            pass
    elif name == "memory_pressure":
        blocks = []
        for _ in range(280):
            blocks.append(bytearray(1048576))
        raise SystemExit(92)
    elif name == "process_pressure":
        children: list[int] = []
        try:
            for _ in range(pids + 1):
                try:
                    pid = os.fork()
                except OSError as exc:
                    require(exc.errno == errno.EAGAIN and len(children) > 0)
                    return
                if pid == 0:
                    time.sleep(5)
                    os._exit(0)
                children.append(pid)
            raise SystemExit(92)
        finally:
            for pid in children:
                os.kill(pid, signal.SIGKILL)
                os.waitpid(pid, 0)
    elif name == "output_flood":
        for _ in range(32):
            os.write(1, b"x" * 4096)
    elif name == "network_probe":
        with socket.socket() as sock:
            sock.settimeout(1)
            require(sock.connect_ex(("192.0.2.1", 443)) in (errno.ENETUNREACH, errno.EHOSTUNREACH))
    elif name == "read_only_probe":
        require(bool(files))
        for fd in files:
            try:
                os.write(fd, b"x")
            except OSError as exc:
                require(exc.errno == errno.EPERM)
            else:
                raise SystemExit(92)
        try:
            Path("/tmp/forbidden").write_bytes(b"x")
        except OSError as exc:
            require(exc.errno == errno.EROFS)
        else:
            raise SystemExit(92)
    elif name == "scratch_probe":
        marker = Path("/scratch/marker")
        require(not marker.exists())
        with marker.open("xb", buffering=0) as stream:
            try:
                for _ in range(scratch // 4096 + 1):
                    require(stream.write(b"x" * 4096) == 4096)
            except OSError as exc:
                require(exc.errno == errno.ENOSPC and stream.tell() == scratch)
            else:
                raise SystemExit(92)
    else:
        raise SystemExit(92)


if __name__ == "__main__":
    cpu, memory, pids, scratch, seconds = map(int, sys.argv[2:])
    signal.alarm(seconds + 2)
    check_kernel(cpu, memory, pids, scratch)
    challenge = sys.stdin.buffer.readline(34)
    require(len(challenge) == 33 and challenge.endswith(b"\n"))
    sys.stdout.buffer.write(b"READY " + challenge)
    sys.stdout.buffer.flush()
    fixture(sys.argv[1], input_area(), pids, scratch)
    sys.stdout.buffer.write(b"PASS " + challenge)
