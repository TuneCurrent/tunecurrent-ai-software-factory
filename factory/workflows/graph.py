"""A single channel replaces a complete, validated snapshot on each sequential step."""

import asyncio
from datetime import UTC, datetime
from typing import Any, Protocol, TypedDict

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from langsmith import tracing_context
from sqlalchemy.exc import SQLAlchemyError

from factory.jobs import MissingRecord
from factory.llm.client import MalformedResponse, OllamaError, OllamaTimeout
from factory.patching.models import PatchError
from factory.planning.validate import PlanError
from factory.reviewing.evidence import Integrity
from factory.sandbox.docker import Unsafe
from factory.workflows.state import (
    GATES,
    STAGES,
    Code,
    Decision,
    Gate,
    Input,
    Result,
    Stage,
    State,
    Status,
    gate,
)


class Channel(TypedDict):
    payload: str


class Stages(Protocol):
    async def check(self, s: State) -> None: ...
    async def perform(self, s: State, name: Stage) -> tuple[State, Result]: ...
    async def evidence(self, s: State, decision: Decision) -> State | None: ...


class Stale(Exception):
    pass


class Uncertain(Exception):
    pass


def failure(e: BaseException) -> tuple[Status, Code]:
    if isinstance(e, Stale):
        return "stale", "stale_task"
    if isinstance(e, Uncertain):
        return "waiting_for_operator_investigation", "cleanup_unknown"
    if isinstance(e, asyncio.CancelledError):
        return "cancelled", "cancelled"
    if isinstance(e, (TimeoutError, OllamaTimeout)):
        return "failed", "timeout"
    if isinstance(e, MalformedResponse):
        return "rejected", "invalid_response"
    if isinstance(e, OllamaError):
        return "failed", "inference_unavailable"
    if isinstance(e, (SQLAlchemyError, ConnectionError)):
        return "failed", "database"
    if isinstance(e, (ValueError, Integrity, PatchError, PlanError, MissingRecord, Unsafe)):
        return "rejected", "integrity"
    return "failed", "stage_error"


def channel(s: State) -> Channel:
    return {"payload": s.model_dump_json()}


def compile_graph(stages: Stages, saver: BaseCheckpointSaver[Any]) -> Any:
    graph = StateGraph(Channel)

    def node(name: Stage) -> Any:
        async def invoke(data: Channel) -> Channel:
            s = State.model_validate_json(data["payload"])
            # interrupt() restarts this function. Nothing before it mutates any store.
            answer = interrupt(gate(s, name).model_dump(mode="json")) if name in GATES else None
            iid = None
            try:
                s = s.change(status="running", error=None)
                await stages.check(s)
                if answer is not None:
                    d = Decision.model_validate_json(answer)
                    if d.gate != gate(State.model_validate_json(data["payload"]), name):
                        raise Integrity
                    iid = d.interrupt_id
                    if d.action == "stop":
                        s = s.change(status="cancelled", error="operator_stopped")
                        result: Result = "stopped"
                    elif name == "await_test_evidence":
                        supplied = await stages.evidence(s, d)
                        if supplied is None:
                            s = s.change(
                                status="waiting_for_test_evidence", error="missing_evidence"
                            )
                            result = "missing"
                        else:
                            s, result = supplied, "supplied"
                    else:
                        result = "acknowledged"
                else:
                    from factory.telemetry import span

                    with span("workflow.stage"):
                        s, result = await stages.perform(s, name)
                if s.task != State.model_validate_json(data["payload"]).task:
                    raise Integrity
                if name == "finalize_advisory_review":
                    if not (
                        s.review
                        and s.evidence_digest
                        and s.original
                        and s.patched
                        and s.patch
                        and s.assessment
                    ):
                        raise Integrity
                    s = s.change(status="completed_review_only")
                return channel(s.record(name, result, iid))
            except (Exception, asyncio.CancelledError) as exc:
                status, code = failure(exc)
                return channel(s.change(status=status, error=code).record(name, "stopped", iid))

        return invoke

    def route(data: Channel) -> str:
        s = State.model_validate_json(data["payload"])
        if s.status == "waiting_for_test_evidence":
            return s.stage if s.history[-1].attempt < 3 else END
        if s.status != "running":
            return END
        return STAGES[STAGES.index(s.stage) + 1]

    for name in STAGES:
        graph.add_node(name, node(name))
    graph.add_edge(START, STAGES[0])
    for i, name in enumerate(STAGES):
        destinations = [END, *STAGES[i + 1 : i + 2]]
        if name == "await_test_evidence":
            destinations.append(name)
        graph.add_conditional_edges(name, route, destinations)
    return graph.compile(checkpointer=saver)


class Registry:
    """Owned by one event loop. No waiting thread is ever silently evicted."""

    def __init__(self, stages: Stages) -> None:
        self.saver = InMemorySaver()
        self.graph = compile_graph(stages, self.saver)
        self.entries: dict[str, tuple[State, Gate | None, str | None]] = {}
        self.busy: set[str] = set()

    async def start(self, t: Input) -> State:
        key = str(t.workflow_id)
        if key in self.entries or len(self.entries) >= 16:
            raise ValueError("registry")
        now = datetime.now(UTC)
        s = State(task=t, created=now, updated=now)
        self.entries[key] = (s, None, None)
        return await self._drive(key, channel(s))

    async def resume(self, d: Decision) -> State:
        d = Decision.model_validate_json(d.model_dump_json())
        key = str(d.gate.workflow)
        entry = self.entries.get(key)
        if not entry or entry[1:] != (d.gate, d.interrupt_id):
            raise ValueError("resume")
        return await self._drive(key, Command(resume={d.interrupt_id: d.model_dump_json()}))

    async def _drive(self, key: str, value: object) -> State:
        if key in self.busy:
            raise ValueError("busy")
        self.busy.add(key)
        prior = self.entries[key][0]
        self.entries[key] = (prior, None, None)
        try:
            with tracing_context(enabled=False, parent=False):
                result = await self.graph.ainvoke(
                    value, config={"configurable": {"thread_id": key}, "recursion_limit": 16}
                )
            s = State.model_validate_json(result["payload"])
            paused = result.get("__interrupt__", ())
            if paused:
                (item,) = paused
                g = Gate.model_validate_json(__import__("json").dumps(item.value))
                s = s.change(stage=g.stage, status=GATES[g.stage])
                self.entries[key] = (s, g, item.id)
            else:
                self.entries[key] = (s, None, None)
            return s
        finally:
            self.busy.remove(key)

    def release(self, key: str) -> None:
        if key in self.busy or key not in self.entries or self.entries[key][1]:
            raise ValueError("active")
        self.saver.delete_thread(key)
        del self.entries[key]
