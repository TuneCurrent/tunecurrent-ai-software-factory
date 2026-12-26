"""Isolated local fixture. No operator repositories or credentials."""

import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from factory.contracts import Specification
from factory.repositories.policy import Grant, Policy
from factory.repositories.workspace import Manager, TaskKey


def git(source: Path, *args: str) -> str:
    return subprocess.check_output(
        [
            "/usr/bin/git",
            "-c",
            "core.hooksPath=/dev/null",
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=fixture@example.invalid",
            *args,
        ],
        cwd=source,
        env={
            "PATH": "/usr/bin:/bin",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_ALLOW_PROTOCOL": "",
        },
        timeout=5,
        text=True,
        shell=False,
    ).strip()


def fixture(base: Path) -> tuple[Manager, TaskKey, Specification, Grant]:
    source = base / "trusted" / "fixture"
    source.mkdir(parents=True)
    root = base / "work"
    root.mkdir(mode=0o700)
    git(source, "init", "-q", "--template=")
    (source / "src").mkdir()
    paths = ("src/demo.py", "README.md", "escape.py")
    for path in (*paths[:2], "other.py"):
        (source / path).write_text("historical\n")
    (source / "escape.py").symlink_to("../../outside.py")
    git(source, "add", ".")
    git(source, "commit", "-qm", "first")
    sha = git(source, "rev-parse", "HEAD")
    (source / "README.md").write_text("second")
    git(source, "commit", "-qam", "second")
    (source / "README.md").write_text("dirty")
    grant = Grant("example/demo", source, sha, paths)
    manager = Manager(Policy((source.parent,), (grant,)), root)
    spec = Specification.model_validate(
        dict(
            job_id=uuid4(),
            repository=grant.repository,
            base_sha=sha,
            paths=paths,
            operations=["read_code"],
            objective="Inspect fixture",
            acceptance_criteria=["Read historical content"],
            verification=["manual_review"],
            resources=dict(duration_seconds=30, memory_mib=128, output_bytes=1024, file_changes=0),
        )
    )
    return manager, TaskKey(spec.job_id, uuid4(), 1, spec.digest()), spec, grant


def main() -> None:
    with TemporaryDirectory() as tmp:
        manager, key, spec, grant = fixture(Path(tmp).resolve())
        for policy, paths in [
            (Policy(), ("README.md",)),
            (manager.policy, ("other.py",)),
            (manager.policy, ("escape.py",)),
        ]:
            try:
                with Manager(policy, manager.root)._materialize(key, spec, paths):
                    raise AssertionError("Unexpected access")
            except ValueError:
                pass
        try:
            Specification.model_validate({**spec.model_dump(), "base_sha": "HEAD"})
        except ValueError:
            pass
        else:
            raise AssertionError("Accepted HEAD")
        with manager._materialize(key, spec, grant.paths[:2]) as snap:
            assert all(snap.read(p) == b"historical\n" for p in grant.paths[:2])
            assert (grant.source / "README.md").read_text() == "dirty"
            print(snap.manifest)
        assert not snap.path.exists()
        print("Default denial, path, SHA and symlink checks, historical reads and cleanup passed")


if __name__ == "__main__":
    main()
