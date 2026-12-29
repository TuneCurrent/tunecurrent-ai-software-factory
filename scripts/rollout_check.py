"""Isolated cluster test with only two pinned static fixtures. No release decisions."""

import json
import subprocess
import sys
from typing import Any

from factory.releases import Denied, digest
from scripts.cluster import STAGE, apply, cluster, k, matches, resource
from scripts.staging import manifest, pack

NAME = "acceptance-30"
UID = "2f0d3124-306a-4304-8ff2-01d36602c8a0"
IMAGES = (
    (
        "tc-demo:733fbb2ae4ac-dabe860210a8",
        "sha256:4bdf9d3c863b372e12dfd364cab61ca040e35f994cfbedd6118f71ba9cb29621",
    ),
    (
        "tc-demo:733fbb2ae4ac-3b251113afe5",
        "sha256:deedd413d68803225417862f7e872daab1cb83708abf2661cb5fb0a490351cde",
    ),
)


def fixture(bad: bool) -> dict[str, Any]:
    obj = manifest(IMAGES[int(bad)][0], bad)
    obj["metadata"]["name"] = NAME
    obj["spec"]["selector"]["matchLabels"]["app"] = NAME
    obj["spec"]["template"]["metadata"]["labels"]["app"] = NAME
    return obj


def check(bad: bool) -> None:
    pods = json.loads(k(STAGE, "get", "pods", "-l", "app=" + NAME, "-o", "json"))["items"]
    if len(pods) != 1:
        raise Denied
    pod = pods[0]
    state = pod["status"]["containerStatuses"][0]
    if (
        state["ready"] == bad
        or state["restartCount"]
        or not matches(*IMAGES[int(bad)], state["imageID"])
    ):
        raise Denied
    health = k(
        STAGE,
        "exec",
        pod["metadata"]["name"],
        "--",
        "python",
        "-c",
        "from urllib.request import urlopen;print(urlopen('http://127.0.0.1:8080/healthz',timeout=2).read(4).decode())",
    )
    if health != str(int(bad)):
        raise Denied


def run() -> None:
    if cluster() != UID or k(STAGE, "get", "deploy", NAME, "--ignore-not-found", "-o", "name"):
        raise Denied
    policy = resource(
        "NetworkPolicy",
        NAME,
        spec=dict(podSelector=dict(matchLabels=dict(app=NAME)), policyTypes=["Ingress", "Egress"]),
    )
    policy["apiVersion"] = "networking.k8s.io/v1"
    apply(STAGE, policy)
    good = fixture(False)
    k(STAGE, "create", "-f", "-", data=pack(good))

    def rollout() -> None:
        k(STAGE, "rollout", "status", "deployment/" + NAME, "--timeout=20s")

    rollout()
    check(False)
    print("healthy", digest(pack(good)), flush=True)
    current = json.loads(k(STAGE, "get", "deploy", NAME, "-o", "json"))
    identity = current["metadata"]["uid"]

    def replace(bad: bool) -> None:
        obj = fixture(bad)
        current = json.loads(k(STAGE, "get", "deploy", NAME, "-o", "json"))
        if cluster() != UID or current["metadata"]["uid"] != identity:
            raise Denied
        obj["metadata"]["resourceVersion"] = current["metadata"]["resourceVersion"]
        k(STAGE, "replace", "-f", "-", data=pack(obj))

    replace(True)
    try:
        try:
            rollout()
        except subprocess.CalledProcessError:
            check(True)
            print("readiness failure confirmed", flush=True)
        else:
            raise Denied
    finally:
        replace(False)
        rollout()
        check(False)
        print("restored", digest(pack(good)))


if __name__ == "__main__":
    if sys.argv[1:] != ["--synthetic-only"]:
        raise Denied
    run()
