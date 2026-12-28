from io import BytesIO
from unittest.mock import Mock
from uuid import uuid4

import pytest
from botocore.exceptions import ClientError  # type: ignore[import-untyped]

from factory.integrations.storage import Conflict, Summary, put, verify

a = Summary(source=uuid4(), digest="b" * 64, kind="review", outcome="review_only")


@pytest.mark.parametrize("field", ["prompt", "token", "body", "path", "kind", "digest", "outcome"])
def test_canary(field: str) -> None:
    with pytest.raises(ValueError):
        Summary.model_validate({**a.model_dump(), field: "github_pat_canary"})


def test_conditional() -> None:
    c = Mock()
    assert put(c, a) == "created"
    assert c.put_object.call_args.kwargs["IfNoneMatch"] == "*"
    assert a.key().startswith("factory/v1/development/review/sha256/")
    assert Summary.model_validate_json(a.data()).data() == a.data()
    c.put_object.side_effect = ClientError(
        {"ResponseMetadata": {"HTTPStatusCode": 412}}, "PutObject"
    )
    assert put(c, a) == "reused"
    c.put_object.side_effect = TimeoutError
    with pytest.raises(TimeoutError):
        put(c, a)


@pytest.mark.parametrize("body", [a.data(), b"x" * len(a.data()), b"x" * 1048577])
def test_integrity(body: bytes) -> None:
    c = Mock()
    c.get_object.return_value = dict(
        ContentLength=len(body), Body=BytesIO(body), ContentType="application/json"
    )
    if body == a.data():
        assert verify(c, a)
    else:
        with pytest.raises(Conflict):
            verify(c, a)
