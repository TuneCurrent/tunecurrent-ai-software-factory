import json

import pytest

from scripts.cluster import ROLES, factory, k
from scripts.staging import manifest


@pytest.mark.parametrize("name", ROLES)
def test_roles(name: str) -> None:
    obj = factory(name, "image:revision")
    p = obj["spec"]["template"]["spec"]
    assert not p["automountServiceAccountToken"] and p["securityContext"]["runAsNonRoot"]
    c = p["containers"][0]
    assert c["securityContext"]["readOnlyRootFilesystem"]
    assert c["securityContext"]["capabilities"]["drop"] == ["ALL"]
    assert all(
        key not in json.dumps(obj)
        for key in ("hostPath", "release.key", "kubeconfig", "docker.sock")
    )
    assert "readinessProbe" in c and "startupProbe" in c and "livenessProbe" in c


def test_scope() -> None:
    with pytest.raises(ValueError):
        k("default", "get", "nodes")
    assert manifest("a", True) != manifest("a", False)
    assert "secret" not in json.dumps(manifest("a", False))
