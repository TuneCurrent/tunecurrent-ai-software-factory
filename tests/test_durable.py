import json
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from langgraph.types import Interrupt

from factory.workflows.checkpoint import Codec, validate
from factory.workflows.operator import CommandRecord, authenticate
from factory.workflows.state import Decision, State, gate
from scripts.workflow import pricing


def state() -> State:
    now = datetime.now(UTC)
    return State(task=pricing(), created=now, updated=now)


@pytest.mark.parametrize(
    "value",
    [
        "private-canary",
        {"raw": "prompt"},
        {"payload": "invalid"},
        {"permit": True},
        ["authorize"],
        {"constructor": "call"},
        ["bad", "bad"],
        "x" * 33000,
    ],
)
def test_unsafe_channel(value: object) -> None:
    with pytest.raises(ValueError):
        Codec().dumps_typed(value)


@pytest.mark.parametrize("tag", ["pickle", "msgpack", "constructor", "interrupt1", "json2"])
def test_unknown_control(tag: str) -> None:
    with pytest.raises((ValueError, TypeError)):
        Codec().loads_typed((tag, b"null"))


@pytest.mark.parametrize(
    "field",
    [
        "execution_not_authorized",
        "requires_human_review",
        "merge_not_authorized",
        "deployment_not_authorized",
        "unknown",
        "version",
    ],
)
def test_no_authority(field: str) -> None:
    record = state().model_dump(mode="json")
    record[field] = False
    with pytest.raises(ValueError):
        validate(json.dumps(record))


def test_identity() -> None:
    s = state().record("validate_task", "verified")
    d = s.model_dump(mode="json")
    d["history"][0]["operation"] = str(uuid4())
    with pytest.raises(ValueError):
        validate(json.dumps(d))


def test_signed_command() -> None:
    g = gate(state(), "await_plan_review")
    d = Decision(gate=g, interrupt_id="f" * 32, action="continue")
    c = CommandRecord(id=uuid4(), checkpoint=uuid4(), decision=d)
    k = b"1" * 32
    assert c.sign(k) != c.model_copy(update={"checkpoint": uuid4()}).sign(k)
    assert c.sign(k) != c.sign(b"2" * 32)
    item = (Interrupt(value=g.model_dump(mode="json"), id=d.interrupt_id),)
    assert Codec().loads_typed(Codec().dumps_typed(item)) == item


def test_owner_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    root = tmp_path / ".factory"
    root.mkdir(mode=0o700)
    assert authenticate(True) == authenticate()
    with pytest.raises(FileExistsError):
        authenticate(True)
    (root / "workflow.key").chmod(0o644)
    with pytest.raises(PermissionError):
        authenticate()
