"""Operator-only, synthetic staging. No application source or host credentials in pods."""

import asyncio
import json
import subprocess
import sys
from typing import Any
from uuid import UUID

from sqlalchemy import text

from factory.config.settings import Settings
from factory.database import engine_for
from factory.releases import Approval, Denied, Deployment, decide, digest, fence, key, request
from factory.telemetry import configure, span
from scripts.cluster import STAGE, D, apply, cluster, k, matches, resource, run, workload

NAME = "rollout-demo"
ROLE = "release-operator"
BASE = "python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76"


def setup() -> None:
    group = "rbac.authorization.k8s.io"
    apply(STAGE, resource("ServiceAccount", ROLE, automountServiceAccountToken=False))
    permissions: list[tuple[str, dict[str, Any]]] = [
        (
            "Role",
            dict(
                rules=[
                    dict(
                        apiGroups=["apps"],
                        resources=["deployments"],
                        resourceNames=[NAME],
                        verbs=["patch", "get"],
                    )
                ]
            ),
        ),
        (
            "RoleBinding",
            dict(
                roleRef=dict(apiGroup=group, kind="Role", name=ROLE),
                subjects=[dict(kind="ServiceAccount", name=ROLE, namespace=STAGE)],
            ),
        ),
    ]
    for kind, props in permissions:
        obj = resource(kind, ROLE, **props)
        obj["apiVersion"] = group + "/v1"
        apply(STAGE, obj)


def manifest(image: str, bad: bool) -> dict[str, Any]:
    obj = workload(
        NAME,
        image,
        96,
        8080,
        command=["python", "-m", "http.server", "8080", "--directory", "/www"],
        readinessProbe=dict(
            httpGet=dict(path="/failure" if bad else "/healthz", port=8080), periodSeconds=2
        ),
    )
    obj["spec"]["template"]["spec"]["terminationGracePeriodSeconds"] = 3
    obj["spec"]["progressDeadlineSeconds"] = 25
    return obj


def pack(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def prepare(bad: bool, previous: str | None) -> tuple[Deployment, bytes]:
    sha = run("git", "rev-parse", "HEAD")
    recipe = f"FROM {BASE}\nRUN mkdir /www && echo {int(bad)} >/www/healthz\nUSER 10001\n".encode()
    image = f"tc-demo:{sha[:12]}-{digest(recipe)[:12]}"
    run("docker", "build", "--provenance=false", "-t", image, "-", data=recipe)
    run("kind", "load", "docker-image", "--name", "tunecurrent-factory", image)
    info = json.loads(run("docker", "image", "inspect", image))[0]
    data = pack(manifest(image, bad))
    provenance = pack(
        dict(sha=sha, recipe=digest(recipe), image=info["Id"], created=info["Created"])
    )
    (D / digest(provenance)).write_bytes(provenance)
    (D / digest(data)).write_bytes(data)
    return Deployment(
        kind="deploy",
        repository="synthetic",
        repo_id=0,
        source=sha,
        build=digest(recipe),
        image=info["Id"],
        provenance=digest(provenance),
        manifest=digest(data),
        cluster=UUID(cluster()),
        workload="rollout-demo",
        previous=previous,
    ), data


def verify(t: Deployment, data: bytes, failed: bool = False) -> None:
    if t.manifest != digest(data) or str(t.cluster) != cluster():
        raise Denied
    desired = json.loads(data)["spec"]["template"]["spec"]["containers"][0]
    pods = json.loads(k(STAGE, "get", "pods", "-l", "app=" + NAME, "-o", "json"))["items"]
    if len(pods) != 1:
        raise Denied
    pod = pods[0]
    c = pod["spec"]["containers"][0]
    status = pod["status"]["containerStatuses"][0]
    if (
        status["ready"] == failed
        or status["restartCount"]
        or c["image"] != desired["image"]
        or c["readinessProbe"]["httpGet"]["path"] != desired["readinessProbe"]["httpGet"]["path"]
        or not matches(c["image"], t.image, status["imageID"])
    ):
        raise Denied
    result = k(
        STAGE,
        "exec",
        pod["metadata"]["name"],
        "--",
        "python",
        "-c",
        "import urllib.request as u;print(u.urlopen('http://127.0.0.1:8080/healthz',timeout=2).read(4).decode())",
    )
    if result != str(int(failed)):
        raise Denied


async def demo() -> None:
    if k(STAGE, "get", "deploy", NAME, "--ignore-not-found", "-o", "name"):
        raise Denied
    setup()
    good, data = prepare(False, None)
    bad, broken = prepare(True, good.manifest)
    rollback = good.model_copy(update=dict(kind="rollback", previous=bad.manifest))
    e = engine_for(Settings())
    secret = key()
    try:
        last: Approval | None = None
        for t, body in [(good, data), (bad, broken), (rollback, data)]:
            a = await request(e, secret, t)
            print(a.body(), a.checksum(), flush=True)
            if (
                input("Operator must enter exact digest to authorize this synthetic action: ")
                != a.checksum()
            ):
                raise Denied
            await decide(e, secret, a.id, a.checksum(), "approved")
            if last:
                async with e.connect() as db:
                    phase = await db.scalar(
                        text("select phase from release_operations where id=:id"), dict(id=last.id)
                    )
                    if phase != ("failed" if t == rollback else "healthy"):
                        raise Denied
                verify(
                    bad if t == rollback else good, broken if t == rollback else data, t == rollback
                )
            if digest(body) != t.manifest or cluster() != str(t.cluster):
                raise Denied
            await decide(e, secret, a.id, a.checksum(), "consumed")
            await fence(e, a, secret, "reserved", "dispatched")
            if last is None:
                empty = json.loads(body)
                empty["spec"]["replicas"] = 0
                k(STAGE, "create", "-f", "-", data=pack(empty))
            live = json.loads(k(STAGE, "get", "deploy", NAME, "-o", "json"))
            patch = dict(
                spec=json.loads(body)["spec"],
                metadata=dict(resourceVersion=live["metadata"]["resourceVersion"]),
            )
            with span("staging.rollback" if t == rollback else "staging.deploy", a.id):
                k(
                    STAGE,
                    "--as=system:serviceaccount:" + STAGE + ":" + ROLE,
                    "patch",
                    "deploy",
                    NAME,
                    "--type=merge",
                    "-p",
                    pack(patch).decode(),
                )
            try:
                k(STAGE, "rollout", "status", "deployment/" + NAME, "--timeout=20s")
            except subprocess.CalledProcessError:
                if t != bad:
                    raise
            else:
                if t == bad:
                    raise Denied
            with span("staging.verify", a.id):
                verify(t, body, t == bad)
            phase = "failed" if t == bad else "rolled_back" if t == rollback else "healthy"
            await fence(
                e,
                a,
                secret,
                "dispatched",
                phase,
                "readiness_failed" if t == bad else "image_http_verified",
            )
            print(a.id, phase, flush=True)
            last = a
    finally:
        await e.dispose()


async def check() -> None:
    e = engine_for(Settings())
    try:
        async with e.connect() as db:
            raw = await db.scalar(
                text("""select body from release_approvals a
 join release_operations o on a.id=o.approval
   where phase in ('healthy','rolled_back') order by o.updated desc limit 1""")
            )
        target = Approval.model_validate_json(raw).target
        if not isinstance(target, Deployment):
            raise Denied
        verify(target, (D / target.manifest).read_bytes())
        print("verified", target.image)
    finally:
        await e.dispose()


if __name__ == "__main__":
    configure("operator")
    if sys.argv[1] == "staging-rollback-demo":
        asyncio.run(demo())
    elif sys.argv[1] == "staging-verify":
        asyncio.run(check())
    else:
        print(cluster(), k(STAGE, "get", "deploy"))
