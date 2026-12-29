"""Read-only local acceptance. Requires the deployed stack."""

import json
import os

import pytest

from scripts.cluster import MON, NS, ROLES, STAGE, k

pytestmark = pytest.mark.skipif(os.getenv("FACTORY_KIND_ACCEPTANCE") != "1", reason="live kind")


@pytest.mark.parametrize(
    "ns,names",
    [
        (NS, set(ROLES)),
        (MON, {"collector", "prometheus", "grafana", "jaeger"}),
        (STAGE, {"rollout-demo"}),
    ],
)
def test_ready(ns: str, names: set[str]) -> None:
    rows = json.loads(k(ns, "get", "deploy", "-o", "json"))["items"]
    assert names <= {x["metadata"]["name"] for x in rows if x["status"].get("readyReplicas") == 1}
    for x in rows:
        if x["metadata"]["name"] in names:
            pod = x["spec"]["template"]["spec"]
            assert (
                not pod["automountServiceAccountToken"] and pod["securityContext"]["runAsNonRoot"]
            )


def test_served() -> None:
    assert (
        k(
            NS,
            "exec",
            "deploy/api",
            "--",
            "python",
            "-c",
            """import httpx
for path in ('/healthz','/readyz','/approvals','/api/ledger/observability','/metrics'):
 r=httpx.get('http://127.0.0.1:8000'+path)
 assert r.status_code==200
print('ready')""",
        )
        == "ready"
    )
