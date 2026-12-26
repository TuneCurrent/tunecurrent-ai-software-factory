"""Reproducible synthetic Git input. Only the original fixture enters Git."""

import ast
import subprocess
from pathlib import Path
from uuid import UUID

from factory.contracts import Specification
from factory.patching.models import Changes, PatchError
from factory.patching.validate import unified
from factory.repositories.policy import Grant, Policy
from factory.repositories.workspace import Manager

FILE = "pricing.py"
ORIGINAL = b"def total_price(price: int, quantity: int) -> int:\n    return price + quantity\n"


def fixture(base: Path) -> Manager:
    trusted = base / "sources"
    repo = trusted / "pricing"
    repo.mkdir(parents=True)
    work = base / "work"
    work.mkdir(mode=0o700)
    date = "2001-01-01T00:00:00Z"

    def git(*args: str) -> str:
        return subprocess.check_output(
            ["/usr/bin/git", "-c", "core.hooksPath=/dev/null", *args],
            cwd=repo,
            timeout=5,
            stderr=subprocess.DEVNULL,
            shell=False,
            text=True,
            env={
                "PATH": "/usr/bin:/bin",
                "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_CONFIG_GLOBAL": "/dev/null",
                "GIT_ALLOW_PROTOCOL": "",
                "GIT_AUTHOR_DATE": date,
                "GIT_COMMITTER_DATE": date,
                "GIT_AUTHOR_NAME": "Fixture",
                "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
                "GIT_COMMITTER_NAME": "Fixture",
                "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
            },
        ).strip()

    git("init", "-q", "--template=", "--object-format=sha1")
    (repo / FILE).write_bytes(ORIGINAL)
    git("add", FILE)
    git("commit", "-qm", "Synthetic baseline")
    grant = Grant("example/pricing", repo, git("rev-parse", "HEAD"), (FILE,))
    return Manager(Policy((trusted,), (grant,)), work)


def specification(job: UUID, grant: Grant) -> Specification:
    return Specification.model_validate(
        dict(
            job_id=job,
            repository=grant.repository,
            base_sha=grant.commit,
            paths=[FILE],
            operations=["read_code", "propose_patch"],
            objective="Correct total_price to multiply unit price by quantity instead of adding. "
            "Replace the arithmetic expression only. Reference criteria 1, 2, 3.",
            acceptance_criteria=[
                "The return expression uses multiplication.",
                "Keep the function name and parameters unchanged.",
                "Modify only pricing.py.",
            ],
            verification=["manual_review"],
            resources=dict(duration_seconds=180, memory_mib=128, output_bytes=4096, file_changes=1),
        )
    )


def confirm(changes: Changes, source: dict[str, bytes]) -> None:
    if source != {FILE: ORIGINAL}:
        raise PatchError("unexpected_fixture")
    data, _ = unified(changes.draft.edits[0], ORIGINAL)
    expected = ast.parse(ORIGINAL)
    operations = [n for n in ast.walk(expected) if isinstance(n, ast.BinOp)]
    operations[0].op = ast.Mult()
    if ast.dump(expected) != ast.dump(ast.parse(data)):
        raise PatchError("expected_multiplication_only")
