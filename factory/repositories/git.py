"""Read raw Git objects with no source config, index, refs or checkout."""

import hashlib
import os
import re
import select
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from factory.repositories.policy import Grant
from factory.retrieval.source import MAX_FILE, check_text

MAX_TOTAL = 1048576


def _read(meta: Path, objects: Path, oid: str, kind: str, deadline: float) -> bytes:
    if not re.fullmatch("[0-9a-f]{40}", oid):
        raise ValueError("Invalid object ID")
    env = {
        "PATH": "/usr/bin:/bin",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_ALLOW_PROTOCOL": "",
        "GIT_NO_LAZY_FETCH": "1",
        "GIT_NO_REPLACE_OBJECTS": "1",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_OBJECT_DIRECTORY": str(objects),
        "GIT_DIR": str(meta),
    }
    end = min(deadline, time.monotonic() + 3)
    with subprocess.Popen(
        ["/usr/bin/git", "cat-file", "--batch"],
        cwd=meta,
        env=env,
        shell=False,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ) as proc:
        assert proc.stdin and proc.stdout
        try:
            proc.stdin.write(oid.encode() + b"\n")
            proc.stdin.close()
            buf = bytearray()
            while True:
                wait = end - time.monotonic()
                if wait <= 0 or not select.select([proc.stdout], [], [], wait)[0]:
                    raise TimeoutError("Git object deadline")
                block = os.read(proc.stdout.fileno(), 65536)
                if not block:
                    break
                buf.extend(block)
                if len(buf) > MAX_FILE + 128:
                    raise ValueError("Oversize Git object")
            if proc.wait(timeout=max(0, end - time.monotonic())):
                raise ValueError("Git read failed")
        finally:
            if proc.poll() is None:
                proc.kill()
    header, _, payload = bytes(buf).partition(b"\n")
    data = payload[:-1]
    label = f"{kind} {len(data)}".encode()
    if (
        header != oid.encode() + b" " + label
        or not payload.endswith(b"\n")
        or len(data) > MAX_FILE
        or hashlib.sha1(label + b"\0" + data, usedforsecurity=False).hexdigest() != oid
    ):
        raise ValueError("Missing, corrupt or wrong Git object")
    return data


def _entry(tree: bytes, name: str) -> tuple[bytes, str]:
    matches = []
    pos = 0
    while pos < len(tree):
        end = tree.index(b"\0", pos)
        mode, leaf = tree[pos:end].split(b" ", 1)
        if leaf == name.encode():
            matches.append((mode, tree[end + 1 : end + 21].hex()))
        pos = end + 21
    if pos != len(tree) or len(matches) != 1:
        raise ValueError("Missing or ambiguous tree entry")
    return matches[0]


def _files(grant: Grant, paths: tuple[str, ...]) -> dict[str, bytes]:
    objects = grant.objects()
    deadline = time.monotonic() + 15
    with TemporaryDirectory() as temp:
        meta = Path(temp)
        (meta / "refs").mkdir()
        (meta / "HEAD").write_text("ref: refs/heads/unused\n")
        commit = _read(meta, objects, grant.commit, "commit", deadline)
        first = commit.partition(b"\n")[0]
        if not re.fullmatch(rb"tree [0-9a-f]{40}", first):
            raise ValueError("Invalid commit")
        result = {}
        total = 0
        for path in paths:
            tree = first[5:].decode()
            parts = path.split("/")
            for index, part in enumerate(parts):
                mode, tree = _entry(_read(meta, objects, tree, "tree", deadline), part)
                if mode != (b"100644" if index == len(parts) - 1 else b"40000"):
                    raise ValueError("Unsupported Git mode")
            data = _read(meta, objects, tree, "blob", deadline)
            total += len(data)
            if total > MAX_TOTAL:
                raise ValueError("Snapshot too large")
            check_text(data.decode())
            result[path] = data
        return result
