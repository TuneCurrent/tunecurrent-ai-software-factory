import json
from uuid import uuid4

import pytest
from pydantic import ValidationError

from factory.releases import Deployment
from scripts.rollout_check import fixture


def test_isolation() -> None:
    good, bad = fixture(False), fixture(True)
    assert good != bad
    for f in (good, bad):
        assert f["metadata"]["name"] == "acceptance-30"
        assert f["spec"]["selector"]["matchLabels"] == f["spec"]["template"]["metadata"]["labels"]
        assert f["spec"]["selector"]["matchLabels"] == {"app": "acceptance-30"}
        for forbidden in ("hostPath", "privileged", "secret"):
            assert forbidden not in json.dumps(f)


@pytest.mark.parametrize(
    "field", ["source", "image", "manifest", "namespace", "context", "cluster"]
)
def test_bad_target(field: str) -> None:
    obj = Deployment(
        kind="deploy",
        repository="synthetic",
        repo_id=0,
        source="a" * 40,
        build="1" * 64,
        image="sha256:" + "b" * 64,
        provenance="c" * 64,
        manifest="e" * 64,
        cluster=uuid4(),
        workload="rollout-demo",
        previous=None,
    )
    body = obj.model_dump()
    body[field] = "changed"
    with pytest.raises(ValidationError):
        Deployment.model_validate(body)
