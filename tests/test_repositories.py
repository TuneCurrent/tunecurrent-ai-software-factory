import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from threading import Barrier
from typing import Any
from uuid import UUID, uuid4

import pytest

from factory.contracts import Specification
from factory.repositories import workspace
from factory.repositories.policy import Grant, Policy, paths_ok
from factory.repositories.workspace import Manager, Snapshot, TaskKey
from factory.retrieval.source import MAX_FILE
from scripts.repository_demo import fixture, git

type Case = tuple[Manager, TaskKey, Specification, Grant]


@pytest.fixture
def repo(tmp_path: Path) -> Case:
    return fixture(tmp_path.resolve())


@pytest.mark.parametrize(
    "paths",
    [
        (),
        ("/x.py",),
        ("../x.py",),
        ("a/../x.py",),
        (".git/x.py",),
        ("a//x.py",),
        ("a\\x.py",),
        ("dir/",),
        ("*.py",),
        ("a.py", "A.py"),
        ("A/x.py", "a/y.py"),
        ("café.py", "cafe\u0301.py"),
        ("a.py", "a.py/x.py"),
        ("credentials.py",),
        tuple(f"x{i}.py" for i in range(33)),
    ],
)
def test_paths(paths: tuple[str, ...]) -> None:
    with pytest.raises(ValueError):
        paths_ok(paths)


def test_policy(repo: Case) -> None:
    m, key, s, g = repo
    for policy in (Policy(), Policy(m.policy.roots)):
        with pytest.raises(ValueError):
            policy.authorize(s, g.paths)
    for name in ("other/demo", "example/other", "Example/demo"):
        with pytest.raises(ValueError):
            m.policy.authorize(s.model_copy(update={"repository": name}), g.paths)
    for name in ("a--b/demo", "https://example/demo", "a/../x", "example/demo.git"):
        with pytest.raises(ValueError):
            Policy(m.policy.roots, (replace(g, repository=name),))
    for grants in ((g, g), (g, replace(g, repository="other/demo"))):
        with pytest.raises(ValueError):
            Policy(m.policy.roots, grants)
    for root in (m.root, Path("relative"), Path("/")):
        with pytest.raises(ValueError):
            Policy((root,), (g,))
    link = m.root.parent / "alias"
    link.symlink_to(g.source)
    with pytest.raises(ValueError):
        Policy((link.parent,), (replace(g, source=link),))
    with pytest.raises(ValueError):
        m.policy.authorize(s.model_copy(update={"paths": ("other.py",)}), ("other.py",))
    with pytest.raises(ValueError):
        m.policy.authorize(s.model_copy(update={"paths": ("README.md",)}), ("src/demo.py",))
    with pytest.raises(ValueError):
        m.policy.authorize(s.model_copy(update={"operations": ("run_tests",)}), g.paths)
    with pytest.raises(ValueError), m._materialize(replace(key, digest="0" * 64), s, g.paths):
        pytest.fail()


def test_git_boundary(repo: Case, monkeypatch: pytest.MonkeyPatch) -> None:
    m, key, s, g = repo
    git(g.source, "tag", "release")
    for bad in ("HEAD", "main", "release", g.commit[:9], "A" * 40):
        with pytest.raises(ValueError):
            Policy(m.policy.roots, (replace(g, commit=bad),))
    for oid in (
        "0" * 40,
        git(g.source, "rev-parse", "HEAD:README.md"),
        git(g.source, "rev-parse", "HEAD"),
    ):
        other = s.model_copy(update={"base_sha": oid})
        with pytest.raises(ValueError):
            m.policy.authorize(other, g.paths)
        if oid != git(g.source, "rev-parse", "HEAD"):
            policy = Policy(m.policy.roots, (replace(g, commit=oid),))
            with (
                pytest.raises(ValueError),
                Manager(policy, m.root)._materialize(
                    replace(key, digest=other.digest()), other, ("README.md",)
                ),
            ):
                pytest.fail()
    git(g.source, "config", "include.path", "/dev/null")
    git(g.source, "config", "core.fsmonitor", "false")
    monkeypatch.setenv("GIT_CONFIG_COUNT", "invalid")
    monkeypatch.setenv("GIT_DIR", "/missing")
    original = subprocess.Popen

    def inspect(argv: list[str], **kwargs: Any) -> subprocess.Popen[bytes]:
        assert argv == ["/usr/bin/git", "cat-file", "--batch"]
        env = kwargs["env"]
        assert not kwargs["shell"] and env["GIT_ALLOW_PROTOCOL"] == ""
        assert env["GIT_DIR"] != str(g.source / ".git") and "GIT_CONFIG_COUNT" not in env
        return original(argv, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", inspect)
    with m._materialize(key, s, g.paths[:2]) as snap:
        assert snap.read("README.md") == b"historical\n"
        assert snap.manifest.task == key and snap.manifest.base_sha == g.commit
        assert snap.manifest.execution_not_authorized and snap.manifest.repository == s.repository
        assert not (snap.path / ".git").exists() and not (snap.path / "other.py").exists()
        assert not (snap.path / "README.md").stat().st_mode & 0o177
        with pytest.raises(ValueError):
            snap.read("other.py")
    assert not snap.path.exists() and (g.source / "README.md").read_text() == "dirty"
    assert (g.source / "src/demo.py").read_text() == "historical\n"


@pytest.mark.parametrize(
    "case",
    ["symlink", "submodule", "executable", "missing", "large", "total", "sensitive", "alternate"],
)
def test_rejected_objects(repo: Case, case: str) -> None:
    m, key, s, g = repo
    source = g.source
    paths: tuple[str, ...] = ("README.md",)
    if case == "symlink":
        paths = ("escape.py",)
    elif case == "alternate":
        (source / ".git/objects/info/alternates").write_text("/missing")
    elif case == "missing":
        paths = ("missing.py",)
    else:
        if case == "submodule":
            git(source, "update-index", "--add", "--cacheinfo", f"160000,{g.commit},README.md")
        elif case == "executable":
            git(source, "update-index", "--chmod=+x", "README.md")
        else:
            paths = tuple(f"x{i}.py" for i in range(5 if case == "total" else 1))
            for p in paths:
                (source / p).write_text(
                    "password = fixture"
                    if case == "sensitive"
                    else "a" * (MAX_FILE + int(case == "large"))
                )
            git(source, "add", *paths)
        git(source, "commit", "-qm", "unsupported")
        g = replace(g, commit=git(source, "rev-parse", "HEAD"))
    g = replace(g, paths=paths)
    s = s.model_copy(update={"paths": paths, "base_sha": g.commit})
    with pytest.raises(ValueError):
        manager = Manager(Policy(m.policy.roots, (g,)), m.root)
        with manager._materialize(replace(key, digest=s.digest()), s, paths):
            pytest.fail()
    assert not list(m.root.iterdir())


@pytest.mark.parametrize("case", ["symlink", "parent", "hardlink", "fifo", "changed"])
def test_tampering(repo: Case, case: str) -> None:
    m, key, s, g = repo
    with m._materialize(key, s, g.paths[:2]) as snap:
        target = snap.path / "src/demo.py"
        target.unlink()
        if case == "parent":
            target.parent.rmdir()
            target.parent.symlink_to(g.source / "src")
        elif case == "symlink":
            target.symlink_to(g.source / "src/demo.py")
        elif case == "hardlink":
            os.link(g.source / "src/demo.py", target)
        elif case == "fifo":
            os.mkfifo(target)
        else:
            target.write_text("tampered")
        with pytest.raises((OSError, ValueError)):
            snap.read("src/demo.py")
    assert (g.source / "src/demo.py").read_text() == "historical\n"


def test_collision_and_cleanup(repo: Case, monkeypatch: pytest.MonkeyPatch) -> None:
    m, key, s, g = repo
    identifier = uuid4()
    keep = m.root / identifier.hex
    keep.mkdir()
    with monkeypatch.context() as patch:
        patch.setattr(workspace, "uuid4", lambda: identifier)
        with pytest.raises(FileExistsError), m._materialize(key, s, g.paths[:2]):
            pytest.fail()

    def fail(self: Snapshot, path: str) -> bytes:
        raise OSError("simulated verification failure")

    monkeypatch.setattr(Snapshot, "read", fail)
    with pytest.raises(OSError), m._materialize(key, s, g.paths[:2]):
        pytest.fail()
    assert list(m.root.iterdir()) == [keep]


def test_concurrent(repo: Case) -> None:
    m, key, s, g = repo
    barrier = Barrier(2, timeout=10)

    def checkout(i: int) -> UUID:
        with m._materialize(key, s, (g.paths[i],)) as snap:
            barrier.wait()
            assert not (snap.path / g.paths[1 - i]).exists()
            return snap.manifest.snapshot_id

    with ThreadPoolExecutor(2) as pool:
        assert len(set(pool.map(checkout, [0, 1]))) == 2
    assert not list(m.root.iterdir())


def test_replacement_is_never_cleaned(repo: Case) -> None:
    m, key, s, g = repo
    with pytest.raises(ValueError, match="Refusing cleanup"):
        with m._materialize(key, s, g.paths[:2]) as snap:
            snap.path.rename(m.root / "moved")
            snap.path.mkdir()
            (snap.path / "keep").write_text("unrelated")
            with pytest.raises(ValueError, match="replaced"):
                snap.read("README.md")
    assert (snap.path / "keep").read_text() == "unrelated"


def test_workspace_root(repo: Case) -> None:
    m, key, s, g = repo
    m.root.chmod(0o755)
    for root in (m.root, g.source, g.source.parent):
        with pytest.raises(ValueError), Manager(m.policy, root)._materialize(key, s, g.paths[:1]):
            pytest.fail()
