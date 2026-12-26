"""Operator input only. Never derive grants from tasks or model responses."""

import os
from dataclasses import dataclass
from pathlib import Path

from factory.contracts import Specification
from factory.retrieval.source import Revision, validate_path


def directory(path: Path) -> None:
    if (
        not path.is_absolute()
        or path == Path("/")
        or path.resolve(strict=True) != path
        or not path.is_dir()
    ):
        raise ValueError("Expected canonical local directory")


def paths_ok(paths: tuple[str, ...]) -> None:
    if not isinstance(paths, tuple) or not 1 <= len(paths) <= 32 or len(set(paths)) != len(paths):
        raise ValueError("Expected 1-32 unique paths")
    Specification.exact_paths(paths)
    seen: dict[str, str] = {}
    for path in paths:
        validate_path(path)
        for part in Path(path).parents:
            if str(part) in paths:
                raise ValueError("File used as directory")
        for prefix in (*Path(path).parents, Path(path)):
            name = str(prefix)
            if seen.setdefault(name.casefold(), name) != name:
                raise ValueError("Ambiguous casing")


@dataclass(frozen=True)
class Grant:
    repository: str
    source: Path
    commit: str
    paths: tuple[str, ...]

    def objects(self) -> Path:
        for path in (self.source, self.source / ".git", self.source / ".git/objects"):
            directory(path)
        objects = self.source / ".git/objects"
        if (objects / "info").is_symlink() or os.path.lexists(objects / "info/alternates"):
            raise ValueError("Alternate stores forbidden")
        return objects


@dataclass(frozen=True)
class Policy:
    roots: tuple[Path, ...] = ()
    grants: tuple[Grant, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.roots, tuple) or not isinstance(self.grants, tuple):
            raise ValueError("Immutable configuration required")
        for root in self.roots:
            directory(root)
        if len(set(self.roots)) != len(self.roots):
            raise ValueError("Duplicate root")
        for i, g in enumerate(self.grants):
            Revision(g.repository, g.commit)
            owner, name = g.repository.split("/")
            if (
                owner.endswith("-")
                or "--" in owner
                or name.lower().endswith((".", ".git"))
                or ".." in name
            ):
                raise ValueError("Ambiguous identity")
            if not any(root in g.source.parents for root in self.roots):
                raise ValueError("Untrusted source")
            g.objects()
            paths_ok(g.paths)
            for prior in self.grants[:i]:
                if prior.repository.casefold() == g.repository.casefold() or prior.source.samefile(
                    g.source
                ):
                    raise ValueError("Conflicting grant")

    def authorize(self, spec: Specification, paths: tuple[str, ...]) -> Grant:
        paths_ok(paths)
        paths_ok(spec.paths)
        for g in self.grants:
            if (
                (g.repository, g.commit) == (spec.repository, spec.base_sha)
                and "read_code" in spec.operations
                and set(paths) <= set(g.paths) & set(spec.paths)
            ):
                return g
        raise ValueError("Repository, commit or paths denied")
