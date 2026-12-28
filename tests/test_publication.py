from uuid import uuid4

import pytest

from factory.integrations.github import REPO
from factory.integrations.publication import Blocked, Remote, Target, prepare, reconcile
from scripts.draft_check import fixture

t = Target(repository=REPO, repo_id=1501431853, base="4a21b24bd90325d6456c9571d9a11a7d0e23a968")
e = fixture(t)


def test_pricing_rejected() -> None:
    with pytest.raises(Blocked, match="repository_mismatch"):
        prepare(e.model_copy(update={"repository": "example/pricing"}), t)


def test_payload_separation() -> None:
    normal = prepare(e.model_copy(update={"synthetic": False}), t)
    sample = prepare(e, t)
    assert sample.operation != normal.operation
    assert sample.payload()["head"] != normal.payload()["head"]
    assert e.tests in str(normal.payload()["body"])
    assert e.tests not in str(sample.payload()["body"])
    assert "No repository tests ran" in str(sample.payload()["body"])


def test_preview() -> None:
    p = prepare(e, t)
    assert p == prepare(e, t)
    assert not p.publication_authorized and p.payload()["draft"] is True
    assert REPO in str(p.payload()["body"])
    assert prepare(e, t.model_copy(update={"repo_id": 2})).operation != p.operation
    assert prepare(e.model_copy(update={"revision": uuid4()}), t).operation != p.operation
    assert prepare(e.model_copy(update={"patch": "a" * 64}), t).operation != p.operation


@pytest.mark.parametrize("key,value", [("repository", "other/repo"), ("base", "e" * 40)])
def test_denied(key: str, value: str) -> None:
    with pytest.raises(Blocked):
        prepare(e, t.model_copy(update={key: value}))


@pytest.mark.parametrize(
    "field,value",
    [
        ("repository_id", 2),
        ("open", False),
        ("draft", False),
        ("parent", "f" * 40),
        ("tree", "f" * 40),
        ("commit", "f" * 40),
        ("marker", uuid4()),
        ("branch", "main"),
    ],
)
def test_reconciliation(field: str, value: object) -> None:
    p = prepare(e, t)
    r = Remote(
        repository_id=t.repo_id,
        branch=str(p.payload()["head"]),
        commit="1" * 40,
        tree="2" * 40,
        parent=t.base,
        base="main",
        marker=p.operation,
        draft=True,
        open=True,
    )
    assert reconcile(p, r.commit, r.tree, [r]) == "matched"
    for cases in ([], [r, r], [r.model_copy(update={field: value})]):
        assert reconcile(p, r.commit, r.tree, cases) == "investigate"
