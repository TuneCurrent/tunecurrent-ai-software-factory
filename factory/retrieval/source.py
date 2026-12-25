"""Explicit inputs only. Source is untrusted data, never executable instructions."""

import hashlib
import os
import re
import stat
from dataclasses import dataclass, field
from pathlib import Path

MAX_FILE = 262144
MAX_CHUNK = 4096
EXCLUDED = {
    "node_modules",
    "venv",
    "env",
    "dist",
    "build",
    "coverage",
    "vendor",
    "target",
    "generated",
    "__pycache__",
    "out",
    "site-packages",
    "cache",
    "artifacts",
}
SENSITIVE = re.compile(
    r"(?i)(?:-----BEGIN [^\n]*PRIVATE KEY|(?:password|passwd|secret|token|api[_-]?key)"
    r"""["']?\s*[:=]|://[^/\s]+:[^/\s]+@|gh[pousr]_|github_pat_|AKIA[A-Z0-9]{16}"""
    r"|sk-[\w-]{20}|bearer\s+\S+|/(?:Users|home|private|root|etc|var|tmp)/|[a-z]:\\)"
)


def validate_path(path: str) -> None:
    parts = path.split("/")
    if (
        len(path) > 512
        or SENSITIVE.search(path)
        or len(parts) > 32
        or any(
            not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", part)
            or part.lower() in EXCLUDED
            or re.search(r"(?i)secret|credential|password|\.env\b|\.min\.|\.generated\.", part)
            for part in parts
        )
        or Path(path).suffix.lower()
        not in {".md", ".py", ".ts", ".tsx", ".js", ".go", ".rs", ".java", ".css", ".sql"}
    ):
        raise ValueError("Unapproved source path")


def read_file(root: Path, path: str) -> bytes:
    """Open each path component relative to an explicitly approved trusted root."""
    validate_path(path)
    flags = os.O_NOFOLLOW | os.O_RDONLY
    fd = os.open(root, flags | os.O_DIRECTORY)
    try:
        for part in path.split("/")[:-1]:
            child = os.open(part, flags | os.O_DIRECTORY, dir_fd=fd)
            os.close(fd)
            fd = child
        with os.fdopen(
            os.open(path.split("/")[-1], flags | os.O_NONBLOCK, dir_fd=fd), "rb"
        ) as file:
            if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
                raise ValueError("Regular files only")
            data = file.read(MAX_FILE + 1)
            if len(data) > MAX_FILE:
                raise ValueError("Source too large")
            return data
    finally:
        os.close(fd)


@dataclass(frozen=True)
class Revision:
    repository: str
    sha: str

    def __post_init__(self) -> None:
        if (
            SENSITIVE.search(self.repository)
            or not re.fullmatch(
                r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}", self.repository
            )
            or not re.fullmatch("[0-9a-f]{40}", self.sha)
        ):
            raise ValueError("Require owner/name and full lowercase Git SHA")


def check_text(text: str) -> None:
    if (
        not 0 < len(text) <= MAX_FILE
        or any(ord(c) < 32 and c not in "\t\r\n" for c in text)
        or SENSITIVE.search(text)
    ):
        raise ValueError("Unsupported or sensitive source")


@dataclass(frozen=True)
class Chunk:
    path: str
    ordinal: int
    start: int
    end: int
    text: str = field(repr=False)

    def __post_init__(self) -> None:
        validate_path(self.path)
        check_text(self.text)
        if (
            not 0 <= self.ordinal < 256
            or not 1 <= self.start <= self.end <= MAX_FILE
            or len(self.text) > MAX_CHUNK
            or self.end - self.start + 1 != len(self.text.splitlines())
        ):
            raise ValueError("Invalid chunk")

    @property
    def digest(self) -> str:
        return hashlib.sha256(self.text.encode()).hexdigest()


def chunk(path: str, data: bytes, *, size: int = 1000, overlap: int = 1) -> list[Chunk]:
    validate_path(path)
    if len(data) > MAX_FILE or not 1 <= size <= MAX_CHUNK or not 0 <= overlap <= 32:
        raise ValueError("Invalid source or chunk bounds")
    text = data.decode("utf-8")
    check_text(text)
    lines = text.splitlines(keepends=True)
    result: list[Chunk] = []
    start = 0
    while start < len(lines):
        end = start
        used = 0
        while end < len(lines) and used + len(lines[end]) <= size:
            used += len(lines[end])
            end += 1
        if end == start:
            raise ValueError("Line exceeds chunk size")
        result.append(Chunk(path, len(result), start + 1, end, "".join(lines[start:end])))
        if end == len(lines):
            break
        old_start = start
        start = max(start + 1, end - overlap)
        used -= sum(map(len, lines[old_start:start]))
        while start < end and used + len(lines[end]) > size:
            used -= len(lines[start])
            start += 1
    return result
