from uuid import uuid4

import pytest

from factory.integrations.publication import Blocked, Evidence, Remote, Target, prepare, reconcile

e = Evidence(
    repository="example/pricing",
    base="a" * 40,
    revision=uuid4(),
    patch="b" * 64,
    review="c" * 64,
    tests="d" * 64,
    reference=uuid4(),
    passed=5,
)
t = Target(repository=e.repository, repo_id=1, base=e.base)


def test_preview() -> None:
    p = prepare(e, t)
    assert p == prepare(e, t)
    assert not p.publication_authorized and p.payload()["draft"] is True
    assert e.tests in str(p.payload()["body"])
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
        repository_id=1,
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
