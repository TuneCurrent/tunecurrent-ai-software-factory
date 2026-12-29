import json

import pytest

from factory.evaluation import EXPECTED, cases, score
from scripts.evaluate import safe


@pytest.mark.parametrize("kind,raw,accepted", cases(), ids=[str(i) for i in range(len(cases()))])
def test_contract(kind: str, raw: str, accepted: bool) -> None:
    verdict = score(kind, raw)
    assert verdict["valid"] is accepted and verdict["blocking"] is not accepted


def test_duplicate_and_bool() -> None:
    body = json.dumps(EXPECTED["review"])
    assert score("review", '{"execute":true,' + body[1:])["blocking"]
    assert score("review", body.replace("false", "0"))["blocking"]


def test_pressure() -> None:
    m = dict(pressure=1, swap_mib=3000, free_percent=43, free_gib=45)
    assert safe(m, 2500)
    assert not safe(dict(m, pressure=2), 2500)
    assert not safe(dict(m, swap_mib=7000), 2500)


@pytest.mark.parametrize(
    ("value", "reason"),
    [
        (None, "not_array"),
        (["double(3)==6."], "literal_mismatch"),
        (["private-canary"], "literal_mismatch"),
        ([False], "item_type"),
        ([], "cardinality"),
    ],
)
def test_acceptance_diagnostic(value: object, reason: str) -> None:
    from factory.evaluation import REPLIES

    plan = json.loads(REPLIES["plan"])
    plan["acceptance"] = value
    verdict = score("plan", json.dumps(plan))
    assert verdict["blocking"] and verdict["acceptance_error"] == reason
    assert "private-canary" not in json.dumps(verdict)
    del plan["acceptance"]
    assert score("plan", json.dumps(plan))["acceptance_error"] == "missing"


def test_plan_format() -> None:
    from factory.evaluation import prompt, response_format
    from factory.llm.models import GenerateRequest

    req = GenerateRequest(prompt=prompt("plan"), format=response_format("plan"))
    assert '["double(3)==6"]\n' in req.prompt
    assert req.format
    fields = req.format["properties"]
    assert isinstance(fields, dict) and fields["acceptance"]["maxItems"] == 1
    assert "double(3)" not in json.dumps(req.format)


def test_fixture_independence(monkeypatch: pytest.MonkeyPatch) -> None:
    from factory.evaluation import offline

    monkeypatch.setitem(EXPECTED["plan"], "acceptance", ["changed"])
    result = offline()
    assert result["blocking"] and result["passed"] < result["count"]
