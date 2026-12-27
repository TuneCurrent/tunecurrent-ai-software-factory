"""Local operator verification is independent of graph and checkpoint data."""

import hmac
import os
import stat
from pathlib import Path
from typing import Literal
from uuid import UUID

from factory.planning.models import Strict
from factory.workflows.state import Decision


class CommandRecord(Strict):
    version: Literal["command-v1"] = "command-v1"
    id: UUID
    checkpoint: UUID
    decision: Decision

    def sign(self, key: bytes) -> str:
        return hmac.digest(key, self.model_dump_json().encode(), "sha256").hex()


def authenticate(init: bool = False) -> bytes:
    root = Path(".factory")
    if root.is_symlink() or root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o022:
        raise PermissionError
    p = root / "workflow.key"
    if init:
        with os.fdopen(os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as out:
            out.write(os.urandom(32))
    with os.fdopen(os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        info = os.fstat(f.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_mode & 0o777 != 0o600
            or info.st_nlink != 1
            or info.st_size != 32
        ):
            raise PermissionError
        return f.read(33)
