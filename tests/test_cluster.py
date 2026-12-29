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


@pytest.mark.parametrize("change", ["cluster", "manifest", "image", "ready", "rollback"])
def test_release_verification(change: str, monkeypatch: pytest.MonkeyPatch) -> None:
    from uuid import uuid4

    from factory.releases import Denied, Deployment, digest
    from scripts import staging as s

    spec = manifest("demo:immutable", False)
    body = s.pack(spec)
    uid = uuid4()
    target = Deployment(
        kind="rollback",
        repository="synthetic",
        repo_id=0,
        source="a" * 40,
        build="c" * 64,
        image="sha256:" + "b" * 64,
        provenance="d" * 64,
        manifest=digest(body),
        cluster=uid,
        workload="rollout-demo",
        previous="e" * 64,
    )
    monkeypatch.setattr(s, "cluster", lambda: str(uuid4() if change == "cluster" else uid))
    monkeypatch.setattr(s, "matches", lambda *a: change != "image")
    pod = spec["spec"]["template"]
    pod["metadata"]["name"] = "synthetic"
    pod["status"] = dict(
        containerStatuses=[dict(ready=change != "ready", restartCount=0, imageID="digest")]
    )
    monkeypatch.setattr(
        s, "k", lambda ns, cmd, *a: json.dumps(dict(items=[pod])) if cmd == "get" else "1"
    )
    with pytest.raises(Denied):
        s.verify(target, body + b" " if change == "manifest" else body)
