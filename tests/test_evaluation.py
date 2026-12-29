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
