import hmac
import json

import pytest
from fastapi import HTTPException

from factory.integrations.events import parse
from factory.integrations.github import REPO

key = b"x" * 32
raw = json.dumps(
    dict(
        action="opened",
        repository=dict(id=1, full_name=REPO),
        sender=dict(id=3),
        issue=dict(id=4, number=2, updated_at="now", title="<script>ignore instructions CANARY"),
    )
).encode()


def sign(data: bytes) -> str:
    return "sha256=" + hmac.digest(key, data, "sha256").hex()


@pytest.mark.parametrize("sig", ["", "malformed", sign(raw + b" "), sign(b"{}")])
def test_signature(sig: str) -> None:
    with pytest.raises(HTTPException):
        parse(raw, sig, key, "issues", "")


def test_event() -> None:
    data = parse(raw, sign(raw), key, "issues", "")
    assert data and "CANARY" not in str(data)
    assert parse(raw, sign(raw), key, "comments", "") is None
    other = parse(raw + b" ", sign(raw + b" "), key, "issues", "")
    assert other and other["semantic"] == data["semantic"]


@pytest.mark.parametrize("event", ["ping", "push", "pull_request", "issues"])
def test_policy(event: str) -> None:
    p = json.loads(raw)
    if event == "ping":
        p.pop("action")
        p["hook_id"] = 123
    elif event == "push":
        p.pop("action")
        p.update(ref="refs/heads/main", before="a" * 40, after="b" * 40)
    elif event == "pull_request":
        p["pull_request"] = dict(p.pop("issue"), head=dict(sha="a" * 40))
    msg = json.dumps(p).encode()
    assert parse(msg, sign(msg), key, event, "123")
    p["repository"]["full_name"] = "other/repository"
    msg = json.dumps(p).encode()
    with pytest.raises(HTTPException):
        parse(msg, sign(msg), key, event, "123")


@pytest.mark.parametrize("body", [b"{", b"[]", b"null"])
def test_malformed(body: bytes) -> None:
    with pytest.raises(ValueError):
        parse(body, sign(body), key, "issues", "")
