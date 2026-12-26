"""Synchronous local manager. Trusted caller retains the manifest outside the workspace."""

import hashlib
import os
import shutil
import stat
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from factory.contracts import Approval, Specification
from factory.jobs import Jobs
from factory.repositories.git import _files
from factory.repositories.policy import Policy, directory, paths_ok
from factory.retrieval.source import MAX_FILE
from factory.tasks import Tasks, checked_spec

DIR = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY


@dataclass(frozen=True)
class TaskKey:
    job_id: UUID
    revision_id: UUID
    number: int
    digest: str

    def __post_init__(self) -> None:
        if type(self.number) is not int or self.number < 1:
            raise ValueError("Invalid task revision number")


@dataclass(frozen=True)
class Manifest:
    snapshot_id: UUID
    task: TaskKey
    repository: str
    base_sha: str
    files: tuple[tuple[str, str], ...]
    execution_not_authorized: Literal[True] = True


@contextmanager
def _parent(root: int, path: str, create: bool) -> Iterator[int]:
    fd = os.dup(root)
    try:
        for part in path.split("/")[:-1]:
            if create:
                try:
                    os.mkdir(part, 0o700, dir_fd=fd)
                except FileExistsError:
                    pass
            child = os.open(part, DIR, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


@dataclass(frozen=True)
class Snapshot:
    root: Path
    manifest: Manifest
    identity: tuple[int, int]

    def require_active(self) -> None:
        if _active.get(self.manifest.snapshot_id) is not self:
            raise ValueError("Unrecognized or expired snapshot")

    @property
    def path(self) -> Path:
        return self.root / self.manifest.snapshot_id.hex

    def read(self, path: str) -> bytes:
        paths_ok((path,))
        expected = dict(self.manifest.files).get(path)
        if not expected:
            raise ValueError("Outside manifest")
        directory(self.root)
        owner = os.open(self.root, DIR)
        try:
            fd = os.open(self.manifest.snapshot_id.hex, DIR, dir_fd=owner)
        finally:
            os.close(owner)
        try:
            opened = os.fstat(fd)
            if (opened.st_dev, opened.st_ino) != self.identity:
                raise ValueError("Workspace replaced")
            with _parent(fd, path, False) as parent:
                flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
                with os.fdopen(os.open(Path(path).name, flags, dir_fd=parent), "rb") as stream:
                    info = os.fstat(stream.fileno())
                    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                        raise ValueError("Unexpected file type or links")
                    data = stream.read(MAX_FILE + 1)
                    if hashlib.sha256(data).hexdigest() != expected:
                        raise ValueError("Snapshot integrity failure")
                    return data
        finally:
            os.close(fd)


# Process-local capability. Only the issuing context can register a live snapshot.
_active: dict[UUID, Snapshot] = {}


@dataclass(frozen=True)
class Manager:
    policy: Policy
    root: Path

    @contextmanager
    def _materialize(
        self, key: TaskKey, spec: Specification, paths: tuple[str, ...]
    ) -> Iterator[Snapshot]:
        if key.job_id != spec.job_id or key.digest != spec.digest():
            raise ValueError("Task mismatch")
        grant = self.policy.authorize(spec, paths)
        directory(self.root)
        if any(
            any(self.root.samefile(p) for p in (r, *r.parents))
            or any(r.samefile(p) for p in self.root.parents)
            for r in self.policy.roots
        ):
            raise ValueError("Overlapping roots")
        files = _files(grant, paths)
        manifest = Manifest(
            uuid4(),
            key,
            spec.repository,
            spec.base_sha,
            tuple((p, hashlib.sha256(data).hexdigest()) for p, data in sorted(files.items())),
        )
        owner = os.open(self.root, DIR)
        try:
            info = os.fstat(owner)
            if (
                info.st_uid != os.getuid()
                or info.st_mode & 0o077
                or not shutil.rmtree.avoids_symlink_attacks
            ):
                raise ValueError("Private workspace root required")
            name = manifest.snapshot_id.hex
            os.mkdir(name, 0o700, dir_fd=owner)
            created = os.stat(name, dir_fd=owner, follow_symlinks=False)
            snapshot = Snapshot(self.root, manifest, (created.st_dev, created.st_ino))
            try:
                fd = os.open(name, DIR, dir_fd=owner)
                try:
                    for path, data in files.items():
                        with _parent(fd, path, True) as parent:
                            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
                            out = os.open(Path(path).name, flags, 0o600, dir_fd=parent)
                            with os.fdopen(out, "wb") as stream:
                                stream.write(data)
                        snapshot.read(path)
                finally:
                    os.close(fd)
                if _active.setdefault(manifest.snapshot_id, snapshot) is not snapshot:
                    raise ValueError("Snapshot collision")
                try:
                    yield snapshot
                finally:
                    del _active[manifest.snapshot_id]
            finally:
                remaining = os.stat(name, dir_fd=owner, follow_symlinks=False)
                if not os.path.samestat(created, remaining):
                    raise ValueError("Refusing cleanup of replaced workspace")
                shutil.rmtree(name, dir_fd=owner)
        finally:
            os.close(owner)

    @asynccontextmanager
    async def checkout(
        self, sessions: async_sessionmaker[AsyncSession], key: TaskKey, paths: tuple[str, ...]
    ) -> AsyncIterator[Snapshot]:
        async def current(lock: bool) -> Specification:
            async with sessions.begin() as db:
                if lock:
                    await Jobs(db).get(key.job_id, lock=True)
                rows = await Tasks(db).revisions(key.job_id, 1, 0)
                if rows:
                    row, state = rows[0]
                    if (row.id, row.number, row.digest) == (
                        key.revision_id,
                        key.number,
                        key.digest,
                    ) and state.state in (Approval.pending, Approval.approved):
                        return checked_spec(row)
                raise ValueError("Stale or inactive task")

        spec = await current(False)
        with self._materialize(key, spec, paths) as snapshot:
            if await current(True) != spec:
                raise ValueError("Stale task")
            yield snapshot
