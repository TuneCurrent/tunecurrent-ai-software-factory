"""Local review only. No apply, execute, approve or publish operation."""

import argparse
import asyncio
import json
import os
import pwd
import subprocess
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

import httpx
from asyncpg import PostgresError  # type: ignore[import-untyped]
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import async_sessionmaker

from factory.config.settings import Settings
from factory.contracts import Submission
from factory.database import engine_for
from factory.jobs import InvalidTransition, Jobs, MissingRecord
from factory.llm.client import OllamaClient, OllamaError
from factory.patching.models import PatchError, Proposal
from factory.patching.service import Sessions, Trace, generate, review
from factory.patching.synthetic import FILE, ORIGINAL, fixture, specification
from factory.repositories.policy import Grant, Policy
from factory.repositories.workspace import Manager, TaskKey
from factory.tasks import Tasks


def operator() -> Manager:
    path = Path(pwd.getpwuid(os.getuid()).pw_dir) / ".config/tunecurrent/patch.toml"
    if (
        path.resolve(strict=True) != path
        or not path.is_file()
        or path.stat().st_uid != os.getuid()
        or path.stat().st_mode & 0o077
    ):
        raise PatchError("operator_config")
    cfg = tomllib.loads(path.read_text())
    grants = tuple(
        Grant(g["repository"], Path(g["source"]), g["commit"], tuple(g["paths"]))
        for g in cfg["grants"]
    )
    return Manager(Policy(tuple(Path(r) for r in cfg["roots"]), grants), Path(cfg["workspace"]))


async def new_task(sessions: Sessions, manager: Manager) -> TaskKey:
    grant = manager.policy.grants[0]
    async with sessions.begin() as db:
        job = await Jobs(db).create("Synthetic patch smoke", "Review only", grant.repository)
        spec = specification(job.id, grant)
        row, _ = await Tasks(db).submit(job.id, Submission(expected_revision=0, specification=spec))
        return TaskKey(job.id, row.id, row.number, row.digest)


def mock(request: httpx.Request) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "model": "qwen4:latest",
            "done": True,
            "done_reason": "stop",
            "response": json.dumps(
                dict(
                    summary="Correct calculation",
                    criteria=[1, 2, 3],
                    edits=[dict(path=FILE, old="price + quantity", new="price * quantity")],
                )
            ),
        },
    )


def display(proposal: Proposal, current: bool, show_diff: bool) -> str:
    result = proposal.model_dump(mode="json", exclude={"draft", "diff"})
    result.update(
        proposal_digest=proposal.digest(),
        changed_files=len(proposal.files),
        summary=proposal.draft.summary,
        criteria=proposal.draft.criteria,
        validated=True,
        provenance_verified=True,
        syntax_valid=True,
        persisted=True,
        tested=False,
        task_status="current" if current else "stale",
        application_authorized=False,
    )
    text = json.dumps(result, ensure_ascii=True, sort_keys=True)
    if show_diff:
        text += "\n" + "".join(
            line.encode("unicode_escape").decode("ascii") + "\n"
            for line in proposal.diff.split("\n")[:-1]
        )
    return text


async def run(args: argparse.Namespace, trace: Trace) -> None:
    cfg = Settings()
    engine = engine_for(cfg)
    sessions = async_sessionmaker(engine)
    try:
        with TemporaryDirectory() as tmp:
            smoke = args.action == "smoke"
            manager = (
                fixture(Path(tmp).resolve())
                if smoke or getattr(args, "synthetic", False)
                else operator()
            )
            if args.action == "review":
                saved, current = await review(sessions, manager, args.proposal_id)
                print(display(saved, current, args.diff))
                return
            key = (
                await new_task(sessions, manager)
                if smoke
                else TaskKey(args.job, args.revision, args.number, args.digest)
            )
            uid = uuid4() if smoke else args.proposal_id
            transport = httpx.MockTransport(mock) if smoke and args.mock else None
            async with OllamaClient(cfg, transport=transport) as client:
                proposal = await generate(
                    sessions,
                    manager,
                    key,
                    uid,
                    client,
                    cfg.ollama_max_output_tokens,
                    trace,
                    synthetic=smoke,
                )
            saved, current = await review(sessions, manager, uid)
            if saved != proposal:
                raise PatchError("readback_failed")
            if smoke:
                grant = manager.policy.grants[0]
                if (grant.source / FILE).read_bytes() != ORIGINAL or list(manager.root.iterdir()):
                    raise PatchError("fixture_changed")
            print(display(saved, current, False))
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    smoke = actions.add_parser("smoke")
    mode = smoke.add_mutually_exclusive_group(required=True)
    mode.add_argument("--mock", action="store_true")
    mode.add_argument("--live", action="store_true")
    smoke.add_argument("--persist", action="store_true", required=True)
    create = actions.add_parser("generate")
    for name in ("job", "revision", "proposal-id"):
        create.add_argument("--" + name, type=UUID, required=True)
    create.add_argument("--number", type=int, required=True)
    create.add_argument("--digest", required=True)
    show = actions.add_parser("review")
    show.add_argument("proposal_id", type=UUID)
    show.add_argument("--synthetic", action="store_true")
    show.add_argument("--diff", action="store_true")
    args = parser.parse_args()
    trace = Trace()
    try:
        asyncio.run(run(args, trace))
        return
    except (PatchError, OllamaError) as exc:
        error = str(exc)
    except (
        SQLAlchemyError,
        PostgresError,
        ValueError,
        KeyError,
        TypeError,
        OSError,
        MissingRecord,
        InvalidTransition,
        subprocess.SubprocessError,
    ):
        error = "check_operator_policy_database_and_task_binding"
    raise SystemExit(
        json.dumps(
            dict(
                error=error,
                metrics=trace.metrics.model_dump() if trace.metrics else None,
                validated=trace.validated,
                persisted=trace.persisted,
            )
        )
    )


if __name__ == "__main__":
    main()
