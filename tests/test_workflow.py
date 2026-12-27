import asyncio
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import ValidationError

from factory.llm.client import MalformedResponse, OllamaTimeout
from factory.reviewing.evidence import Integrity
from factory.workflows.graph import Registry, Stale, Uncertain
from factory.workflows.state import STAGES, Decision, Input, Ref, Result, Stage, State
from scripts.workflow import Demo, pricing


def fresh() -> Input:
    return Input.model_validate({**pricing().model_dump(), "mode": "fresh", "selected_patch": None})


def decide(reg: Registry, s: State, stop: bool = False) -> Decision:
    _, gate, iid = reg.entries[str(s.task.workflow_id)]
    assert gate and iid
    if not stop and gate.stage == "await_test_evidence":
        return Decision(
            gate=gate, interrupt_id=iid, action="supply", original=uuid4(), patched=uuid4()
        )
    return Decision(gate=gate, interrupt_id=iid, action="stop" if stop else "continue")


class Counted(Demo):
    def __init__(self) -> None:
        self.calls: list[Stage] = []

    async def perform(self, s: State, name: Stage) -> tuple[State, Result]:
        self.calls.append(name)
        return await super().perform(s, name)


def test_real_graph() -> None:
    async def run() -> None:
        stages = Counted()
        reg = Registry(stages)
        t = fresh()
        s = await reg.start(t)
        assert s.status == "waiting_for_plan_review" and stages.calls == list(STAGES[:2])
        assert State.model_validate_json(s.model_dump_json()) == s
        with pytest.raises(ValueError):
            await reg.start(t)
        with pytest.raises(ValueError):
            reg.release(str(t.workflow_id))
        first = decide(reg, s)
        s = await reg.resume(first)
        assert s.status == "waiting_for_patch_review"
        with pytest.raises(ValueError):
            await reg.resume(first)
        s = await reg.resume(decide(reg, s))
        assert s.status == "waiting_for_test_evidence" and not s.review
        assert stages.calls.count("resolve_plan") == stages.calls.count("resolve_patch") == 1
        s = await reg.resume(decide(reg, s))
        assert s.status == "completed_review_only" and s.review
        assert tuple(x.stage for x in s.history) == STAGES
        assert len({x.operation for x in s.history}) == 9
        assert all(x.attempt == 1 for x in s.history)
        assert len([x for x in s.history if x.interrupt_id]) == 3
        assert s.review.id == s.operation("resolve_review")
        assert s.execution_not_authorized and s.merge_not_authorized and s.deployment_not_authorized
        reg.release(str(t.workflow_id))
        assert not reg.entries and not reg.saver.storage

    asyncio.run(run())


@pytest.mark.parametrize(
    "field", ["workflow", "revision", "binding", "stage", "artifact", "interrupt_id"]
)
def test_mismatch(field: str) -> None:
    async def run() -> None:
        reg = Registry(Demo())
        s = await reg.start(fresh())
        d = decide(reg, s)
        forged = d.model_dump()
        if field == "interrupt_id":
            forged[field] = "0" * 32
        else:
            forged["gate"][field] = {
                "workflow": uuid4(),
                "revision": Ref(id=uuid4(), digest="0" * 64),
                "artifact": None,
                "stage": "await_patch_review",
                "binding": "1" * 64,
            }[field]
        with pytest.raises(ValueError):
            await reg.resume(Decision.model_validate(forged))
        assert (await reg.resume(decide(reg, s, True))).status == "cancelled"

    asyncio.run(run())


@pytest.mark.parametrize(
    "field",
    [
        "approval",
        "execution_authorized",
        "permit",
        "source",
        "diff",
        "prompt",
        "response",
        "deployment",
        "command",
        "merge",
        "session",
        "credentials",
    ],
)
def test_untrusted(field: str) -> None:
    with pytest.raises(ValidationError):
        Input.model_validate({**pricing().model_dump(), field: True})


@pytest.mark.parametrize(
    "exc,status,code",
    [
        (Stale(), "stale", "stale_task"),
        (Uncertain(), "waiting_for_operator_investigation", "cleanup_unknown"),
        (Integrity(), "rejected", "integrity"),
        (OllamaTimeout(), "failed", "timeout"),
        (MalformedResponse(), "rejected", "invalid_response"),
        (ConnectionError(), "failed", "database"),
        (asyncio.CancelledError(), "cancelled", "cancelled"),
    ],
)
def test_failure(exc: BaseException, status: str, code: str) -> None:
    class Broken(Demo):
        async def check(self, s: State) -> None:
            if s.plan:
                raise exc

    async def run() -> None:
        reg = Registry(Broken())
        s = await reg.start(fresh())
        s = await reg.resume(decide(reg, s))
        assert (s.status, s.error) == (status, code) and not s.patch

    asyncio.run(run())


def test_isolation() -> None:
    async def run() -> None:
        reg = Registry(Demo())
        states = await asyncio.gather(*(reg.start(fresh()) for _ in range(16)))
        assert len(reg.entries) == 16 and len({s.plan for s in states}) == 16
        with pytest.raises(ValueError):
            await reg.start(fresh())
        first = decide(reg, states[0])
        with pytest.raises(ValueError):
            await Registry(Demo()).resume(first)
        result = await asyncio.gather(reg.resume(first), reg.resume(first), return_exceptions=True)
        assert sum(isinstance(x, ValueError) for x in result) == 1
        assert reg.entries[str(states[1].task.workflow_id)][0] == states[1]

    asyncio.run(run())


def test_missing() -> None:
    class Empty(Demo):
        async def evidence(self, s: State, decision: Decision) -> None:
            return None

    async def run() -> None:
        reg = Registry(Empty())
        s = await reg.start(fresh())
        for _ in range(2):
            s = await reg.resume(decide(reg, s))
        d = decide(reg, s)
        s = await reg.resume(d)
        assert s.error == "missing_evidence" and not s.review
        assert decide(reg, s).interrupt_id != d.interrupt_id
        with pytest.raises(ValueError):
            await reg.resume(d)

    asyncio.run(run())


def test_canary(canary: tuple[str, list[str]]) -> None:
    marker, surfaces = canary

    class Secret(Demo):
        async def check(self, s: State) -> None:
            raise ValueError(marker)

    async def run() -> None:
        reg = Registry(Secret())
        s = await reg.start(fresh())
        surfaces.extend((s.model_dump_json(), repr(reg.saver.storage)))
        assert s.status == "rejected"

    asyncio.run(run())


@pytest.mark.parametrize(
    "case", ["unknown", "authority", "duplicate", "wrong_stage", "merge", "deploy"]
)
def test_decision_contract(case: str) -> None:
    async def run() -> None:
        reg = Registry(Demo())
        s = await reg.start(fresh())
        raw = decide(reg, s).model_dump()
        if case == "unknown":
            raw["model"] = "continue"
        elif case == "authority":
            raw["execution_authorized"] = True
        elif case in ("duplicate", "wrong_stage"):
            uid = uuid4()
            raw.update(
                action="supply", original=uid, patched=uid if case == "duplicate" else uuid4()
            )
        else:
            raw["action"] = case
        with pytest.raises(ValidationError):
            Decision.model_validate(raw)
        assert reg.entries[str(s.task.workflow_id)][0] == s

    asyncio.run(run())


def test_graph_topology() -> None:
    from langgraph.graph import END, START

    graph = Registry(Demo()).graph.get_graph()
    assert set(graph.nodes) == {START, END, *STAGES}
    edges = {(e.source, e.target) for e in graph.edges}
    assert (START, STAGES[0]) in edges and (STAGES[-1], END) in edges
    assert all((a, b) in edges for a, b in zip(STAGES, STAGES[1:], strict=False))
    assert all((stage, END) in edges for stage in STAGES)


def test_manual_evidence_bound() -> None:
    class Missing(Demo):
        async def evidence(self, s: State, decision: Decision) -> None:
            return None

    async def run() -> None:
        reg = Registry(Missing())
        s = await reg.start(fresh())
        for _ in range(5):
            s = await reg.resume(decide(reg, s))
        assert not s.review and s.error == "missing_evidence" and len(s.history) == 6
        assert s.history[-1].attempt == 3 and reg.entries[str(s.task.workflow_id)][1] is None

    asyncio.run(run())


@pytest.mark.parametrize("case", ["valid", "symlink", "oversize", "authority", "tamper", "mode"])
def test_snapshot_report(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str) -> None:
    from factory.api import workflows

    p = tmp_path / "report"
    monkeypatch.setattr(workflows, "REPORT", p)
    assert workflows.read_report() is None
    s = asyncio.run(Registry(Demo()).start(fresh()))
    raw = s.model_dump_json()
    if case == "oversize":
        raw += " " * 17000
    if case == "authority":
        raw = raw[:-1] + ',"approved":true}'
    if case == "tamper":
        raw = raw.replace(str(s.history[0].operation), str(uuid4()))
    p.write_text(raw)
    p.chmod(0o644 if case == "mode" else 0o600)
    if case == "symlink":
        p.symlink_to(p.rename(tmp_path / "other"))
    if case == "valid":
        assert workflows.read_report() == s
    else:
        with pytest.raises((ValidationError, OSError, Integrity)):
            workflows.read_report()
