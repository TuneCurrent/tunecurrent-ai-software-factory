import json
from graphlib import CycleError, TopologicalSorter

from pydantic import ValidationError

from factory.contracts import Specification
from factory.planning.models import Binding, Citation, Draft, Plan, Step
from factory.retrieval.source import Chunk
from factory.retrieval.store import Match


class PlanError(Exception):
    """Only bounded, non-content error messages are safe for the CLI."""


INTENTS = {
    "read_code": {
        "trace behavior",
        "inspect contracts",
        "identify dependencies",
        "check edge cases",
    },
    "propose_patch": {
        "update implementation",
        "adjust validation",
        "add coverage",
        "revise documentation",
    },
    "run_tests": {"verify behavior", "check regressions"},
    "request_review": {"review scope", "review evidence"},
}


def references(spec: Specification, evidence: tuple[Match, ...]) -> tuple[Citation, ...]:
    if len(evidence) > 4:
        raise PlanError("Too many excerpts")
    result = []
    for m in evidence:
        if (m.source.repository, m.source.sha) != (
            spec.repository,
            spec.base_sha,
        ) or m.path not in spec.paths:
            raise PlanError("Evidence outside revision or path scope")
        try:
            chunk = Chunk(m.path, 0, m.start, m.end, m.text)
        except ValueError:
            raise PlanError("Invalid evidence") from None
        if chunk.digest != m.digest or len(m.text.encode()) > 2048:
            raise PlanError("Evidence hash or size mismatch")
        result.append(
            Citation(
                repository=m.source.repository,
                base_sha=m.source.sha,
                path=m.path,
                start=m.start,
                end=m.end,
                chunk_id=m.chunk_id,
                digest=m.digest,
            )
        )
    if len({r.chunk_id for r in result}) != len(result):
        raise PlanError("Duplicate evidence")
    return tuple(result)


def unique(field: str, items: tuple[object, ...]) -> None:
    if len(items) != len(set(items)):
        raise PlanError(f"Duplicate plan entries (duplicate.{field})")


def ordered(draft: Draft, spec: Specification, count: int) -> tuple[Step, ...]:
    unique("assumptions", draft.assumptions)
    unique("risks", draft.risks)
    by_id = {s.id: s for s in draft.steps}
    unique("steps.id", tuple(s.id for s in draft.steps))
    unique(
        "steps.content",
        tuple(
            (s.operation, s.intent, frozenset(s.paths), frozenset(s.criteria)) for s in draft.steps
        ),
    )
    changed: set[str] = set()
    seen: set[int] = set()
    checks: set[str] = set()
    cited: set[int] = set()
    graph: TopologicalSorter[str] = TopologicalSorter()
    for s in draft.steps:
        for field in ("paths", "depends_on", "verification", "criteria", "sources"):
            unique(f"steps.{field}", getattr(s, field))
        if s.operation not in spec.operations:
            raise PlanError("scope.steps.operation")
        if s.intent not in INTENTS[s.operation]:
            raise PlanError("scope.steps.intent")
        if set(s.paths) - set(spec.paths) or set(s.verification) - set(spec.verification):
            raise PlanError("Path or verification outside task scope")
        if set(s.depends_on) - by_id.keys() or s.id in s.depends_on:
            raise PlanError("Unknown or self dependency")
        graph.add(s.id, *s.depends_on)
        if s.operation == "propose_patch":
            changed.update(s.paths)
        seen.update(s.criteria)
        checks.update(s.verification)
        cited.update(s.sources)
    if len(changed) > spec.resources.file_changes:
        raise PlanError("File budget exceeded")
    if seen != set(range(1, len(spec.acceptance_criteria) + 1)) or checks != set(spec.verification):
        raise PlanError("Criteria or verification coverage mismatch")
    if cited != set(range(1, count + 1)):
        raise PlanError("Missing or fabricated citations")
    try:
        graph.prepare()
    except CycleError:
        raise PlanError("Cyclic dependencies") from None
    result: list[Step] = []
    while graph.is_active():
        ready = sorted(graph.get_ready(), key=lambda key: int(key[1:]))
        result.extend(by_id[key] for key in ready)
        graph.done(*ready)
    return tuple(result)


def distinct(pairs: list[tuple[str, object]]) -> dict[str, object]:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise PlanError("Duplicate JSON keys")
    return obj


def validate(
    raw: str,
    binding: Binding,
    spec: Specification,
    evidence: tuple[Match, ...] = (),
    *,
    injected: bool = True,
) -> Plan:
    if binding.job_id != spec.job_id or binding.task_digest != spec.digest():
        raise PlanError("Task binding mismatch")
    if len(raw.encode()) > min(16384, spec.resources.output_bytes):
        raise PlanError("Model output exceeds task or planner budget")
    try:
        json.loads(raw, object_pairs_hook=distinct)
        draft = Draft.model_validate_json(raw)
    except (ValidationError, ValueError, RecursionError):
        raise PlanError("Expected one complete JSON proposal matching the schema") from None
    refs = references(spec, evidence)
    steps = ordered(draft, spec, len(refs))
    result = Plan(
        **binding.model_dump(),
        origin="injected_transport" if injected else "ollama",
        repository=spec.repository,
        base_sha=spec.base_sha,
        proposal=draft.model_copy(update={"steps": steps}),
        references=refs,
    )
    if len(result.model_dump_json().encode()) > 24576:
        raise PlanError("Bound plan too large")
    return result
