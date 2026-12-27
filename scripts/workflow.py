"""Interactive local workflow owner. Never accept decisions from a model or HTTP."""

import argparse
import asyncio
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import async_sessionmaker

from factory.config.settings import Settings
from factory.database import engine_for
from factory.llm.client import OllamaClient
from factory.models.reviews import CodeReview
from factory.patching.synthetic import fixture
from factory.reviewing.service import inspect
from factory.workflows.graph import Registry
from factory.workflows.nodes import Factory
from factory.workflows.state import Decision, Input, Ref, Result, Stage, State


def pricing() -> Input:
    return Input(
        workflow_id=uuid4(),
        job_id=UUID("5f1cafd6-99c3-4f59-8a72-094d0cd6bb4b"),
        revision=Ref(
            id=UUID("7290aef7-c357-4419-aea3-360f244c707c"),
            digest="869bd29e405779e329af7446d392626352aee3aabdbc6518226beb5e75b97f1d",
        ),
        number=1,
        repository="example/pricing",
        base_sha="c8632403bf6a1f9fd0d5f466a601f356b3f6c2a9",
        mode="reuse",
        selected_patch=Ref(
            id=UUID("85d666e3-a782-472d-abda-01ce01331830"),
            digest="5fbfeaf4277c144a9c158ee0fae4b194d0ea3c44a0559d7cf54f0858f2654f70",
        ),
    )


class Demo:
    """Synthetic stage responses only. No clients, database, grants or dispatch."""

    async def check(self, s: State) -> None:
        pass

    async def perform(self, s: State, name: Stage) -> tuple[State, Result]:
        ref = Ref(id=s.operation(name), digest="d" * 64)
        if name == "resolve_plan":
            return s.change(plan=ref), "generated"
        if name == "resolve_patch":
            return s.change(patch=ref, snapshot=s.operation(name)), "generated"
        if name == "resolve_review":
            return s.change(review=ref, assessment="insufficient_evidence"), "generated"
        return s, "verified"

    async def evidence(self, s: State, decision: Decision) -> State | None:
        if not decision.original or not decision.patched:
            return None
        return s.change(
            original=Ref(id=decision.original, digest="1" * 64),
            patched=Ref(id=decision.patched, digest="2" * 64),
            evidence_digest="3" * 64,
        )


def export(s: State) -> None:
    root = Path(".factory")
    if root.is_symlink():
        raise ValueError
    root.mkdir(mode=0o700, exist_ok=True)
    with NamedTemporaryFile(dir=root, delete=False) as f:
        f.write(s.model_dump_json().encode())
    os.replace(f.name, root / "workflow-report.json")


async def interactive(reg: Registry, t: Input, live: bool) -> State:
    key = str(t.workflow_id)
    s = await reg.start(t)
    while True:
        print(s.model_dump_json(), flush=True)
        if live:
            export(s)
        _, g, iid = reg.entries[key]
        if not g or not iid:
            return s
        print("Interrupt", iid, g.stage, "execution denied", flush=True)
        try:
            prompt = (
                "supply ORIGINAL_UUID PATCHED_UUID"
                if g.stage == "await_test_evidence"
                else "continue"
            )
            args = input(f"Enter {prompt} or stop: ").split()
        except EOFError:
            return s
        if args == ["stop"]:
            d = Decision(gate=g, interrupt_id=iid, action="stop")
        elif args == ["continue"] and g.stage != "await_test_evidence":
            d = Decision(gate=g, interrupt_id=iid, action="continue")
        elif len(args) == 3 and args[0] == "supply" and g.stage == "await_test_evidence":
            try:
                d = Decision(
                    gate=g,
                    interrupt_id=iid,
                    action="supply",
                    original=UUID(args[1]),
                    patched=UUID(args[2]),
                )
            except ValueError:
                continue
        else:
            continue
        s = await reg.resume(d)


async def run(args: argparse.Namespace) -> None:
    t = pricing()
    if args.mode == "demo":
        print("SIMULATION ONLY. EOF ends this process and discards paused state.")
        t = Input.model_validate({**t.model_dump(), "mode": "fresh", "selected_patch": None})
        await interactive(Registry(Demo()), t, False)
        return
    if args.reuse_review:
        t = Input.model_validate(
            {
                **t.model_dump(),
                "selected_review": Ref(id=UUID(args.reuse_review[0]), digest=args.reuse_review[1]),
            }
        )
    cfg = Settings()
    engine = engine_for(cfg)
    sessions = async_sessionmaker(engine)
    try:
        with TemporaryDirectory() as tmp:
            async with OllamaClient(cfg) as client:
                factory = Factory(
                    sessions, fixture(Path(tmp).resolve()), client, cfg.ollama_max_output_tokens
                )
                s = await interactive(Registry(factory), t, True)
                if not s.review or s.status != "completed_review_only":
                    raise SystemExit(1)
                async with sessions.begin() as db:
                    row = await db.get(CodeReview, s.review.id)
                    if row is None:
                        raise ValueError
                    r, state = await inspect(db, row)
                    if state != "current" or r.digest() != s.review.digest:
                        raise ValueError
                    print(
                        json.dumps(
                            dict(
                                model=r.model,
                                digest=r.model_digest,
                                metrics=r.metrics.model_dump(),
                                validated=True,
                                persisted=True,
                            )
                        )
                    )
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["demo", "live"])
    parser.add_argument("--reuse-review", nargs=2, metavar=("UUID", "DIGEST"))
    try:
        asyncio.run(run(parser.parse_args()))
    except Exception:
        raise SystemExit("Workflow unavailable") from None
