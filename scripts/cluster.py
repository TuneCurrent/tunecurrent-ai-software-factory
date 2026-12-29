"""Fixed local kind target. Never fall back to the global Kubernetes context."""

import base64
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from factory.releases import digest

NS = "software-factory"
MON = "factory-monitoring"
STAGE = "factory-staging"
K = ["kubectl", "--kubeconfig", ".factory/kubeconfig", "--context", "kind-tunecurrent-factory"]
ROLES = {
    "api": ["r2.env"],
    "workflow": ["workflow.key", "redis.conf"],
    "publisher": ["workflow.key", "redis.conf"],
    "maintenance": ["github.env", "redis.conf"],
    "poller": ["github.env"],
}
D = Path(".factory/day24")
Obj = dict[str, Any]


def run(*args: str, data: bytes | None = None) -> str:
    return (
        subprocess.run(
            args,
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=True,
            timeout=300,
            env=dict(os.environ, DOCKER_CONTEXT="desktop-linux"),
        )
        .stdout.decode()
        .strip()
    )


def k(ns: str, *args: str, data: bytes | None = None) -> str:
    if ns not in (NS, MON, STAGE):
        raise ValueError
    return run(*K, "-n", ns, *args, data=data)


def cluster() -> str:
    return run(*K, "get", "ns", "kube-system", "-o", "jsonpath={.metadata.uid}")


def resource(kind: str, name: str, **fields: Any) -> Obj:
    return dict(
        apiVersion="apps/v1" if kind == "Deployment" else "v1",
        kind=kind,
        metadata=dict(name=name),
        **fields,
    )


def apply(ns: str, obj: Obj) -> None:
    k(
        ns,
        "apply",
        "--server-side=true" if obj["kind"] == "Secret" else "--server-side=false",
        "-f",
        "-",
        data=json.dumps(obj).encode(),
    )


def secret(ns: str, name: str, values: dict[str, bytes]) -> None:
    apply(
        ns,
        resource("Secret", name, data={n: base64.b64encode(b).decode() for n, b in values.items()}),
    )


def app(name: str) -> str:
    return "factory-api" if name == "api" else name


def service(ns: str, name: str, *ports: int) -> None:
    apply(
        ns,
        resource(
            "Service",
            name,
            spec=dict(
                selector=dict(app=app(name)),
                ports=[dict(name=f"p{p}", port=p, targetPort=p) for p in ports],
            ),
        ),
    )


def workload(name: str, image: str, mb: int, port: int, **extras: Any) -> Obj:
    labels = dict(app=app(name))
    container = dict(
        name=name,
        image=image,
        imagePullPolicy="Never",
        ports=[dict(name="http", containerPort=port)],
        securityContext=dict(
            allowPrivilegeEscalation=False,
            readOnlyRootFilesystem=True,
            capabilities=dict(drop=["ALL"]),
        ),
        resources=dict(
            requests=dict(memory="64Mi", cpu="25m"), limits=dict(memory=f"{mb}Mi", cpu="500m")
        ),
        volumeMounts=[dict(name="tmp", mountPath="/tmp")],
        **extras,
    )
    pod = dict(
        automountServiceAccountToken=False,
        terminationGracePeriodSeconds=180,
        securityContext=dict(
            runAsNonRoot=True,
            runAsUser=10001,
            runAsGroup=10001,
            fsGroup=10001,
            seccompProfile=dict(type="RuntimeDefault"),
        ),
        containers=[container],
        volumes=[dict(name="tmp", emptyDir=dict(sizeLimit="64Mi", medium="Memory"))],
    )
    return resource(
        "Deployment",
        name,
        spec=dict(
            replicas=1,
            strategy=dict(type="Recreate"),
            selector=dict(matchLabels=labels),
            template=dict(metadata=dict(labels=labels), spec=pod),
        ),
    )


def factory(name: str, image: str) -> Obj:
    live = (
        {"httpGet": dict(path="/healthz", port=8000)}
        if name == "api"
        else {"exec": {"command": ["python", "-c", "import os;os.kill(1,0)"]}}
    )
    if name in ("publisher", "poller"):
        live = {
            "exec": {
                "command": [
                    "python",
                    "-c",
                    "import os,time;assert time.time()-os.stat('pulse').st_mtime<420",
                ]
            }
        }
    obj = workload(
        name,
        image,
        dict(api=512, workflow=512, maintenance=384).get(name, 256),
        8000 if name == "api" else 9100,
        command=["python", "-m", "scripts.runtime", name],
        envFrom=[dict(configMapRef=dict(name="runtime"))],
        startupProbe=dict(**live, periodSeconds=5, failureThreshold=30),
        livenessProbe=dict(**live, periodSeconds=30, timeoutSeconds=4),
        readinessProbe={
            "exec": {"command": ["python", "-m", "scripts.runtime", "ready", name]},
            "timeoutSeconds": 8,
            "periodSeconds": 30,
        },
    )
    pod = obj["spec"]["template"]["spec"]
    pod["volumes"].append(
        dict(name="private", secret=dict(secretName="runtime-" + name, defaultMode=288))
    )
    pod["containers"][0]["volumeMounts"].append(
        dict(name="private", mountPath="/run/private", readOnly=True)
    )
    return obj


def deploy(image: str) -> None:
    apply(
        NS,
        resource(
            "ConfigMap",
            "runtime",
            data=dict(
                FACTORY_KIND="1",
                FACTORY_POSTGRES_HOST="host.docker.internal",
                FACTORY_OLLAMA_URL="http://host.docker.internal:11434",
            ),
        ),
    )
    for name, files in ROLES.items():
        data = {}
        for f in ["db.env", *files]:
            p = Path(".factory") / f
            if p.is_symlink() or p.stat().st_mode & 0o077 or p.stat().st_uid != os.getuid():
                raise PermissionError
            b = p.read_bytes()
            if f.endswith(".env"):
                b = b"\n".join(
                    line
                    for line in b.splitlines()
                    if b"WEBHOOK" not in line and b"TEST_PASSWORD" not in line
                )
            data[f] = b
        secret(NS, "runtime-" + name, data)
        apply(NS, factory(name, image))
        if name != "api":
            service(NS, name, 9100)


def build() -> None:
    D.mkdir(exist_ok=True, parents=True)
    sha = run("git", "rev-parse", "HEAD")
    sources = [
        Path("Dockerfile"),
        Path("deploy/runtime.lock"),
        *(p for d in ["factory", "scripts"] for p in Path(d).rglob("*.py")),
        *(p for p in Path("frontend/dist").rglob("*") if p.is_file()),
    ]
    fingerprint = digest(
        json.dumps({str(p): digest(p.read_bytes()) for p in sorted(sources)}).encode()
    )
    image = f"tc-factory:{sha[:12]}-{fingerprint[:16]}"
    run(
        "docker",
        "build",
        "--provenance=false",
        "--label",
        "org.opencontainers.image.revision=" + sha,
        "-t",
        image,
        ".",
    )
    info = json.loads(run("docker", "image", "inspect", image))[0]
    if info["Architecture"] != "arm64":
        raise ValueError
    record = dict(
        image=image, source=sha, inputs=fingerprint, id=info["Id"], created=info["Created"]
    )
    print(record)
    (D / "image.json").write_text(json.dumps(record))


def matches(image: str, expected: str, running: str) -> bool:
    info = json.loads(run("docker", "image", "inspect", image))[0]
    node = json.loads(
        run("docker", "exec", "tunecurrent-factory-control-plane", "crictl", "inspecti", image)
    )["status"]
    return bool(
        info["Id"] == expected
        and info["Descriptor"]["annotations"]["config.digest"] == node["id"]
        and running in node["repoDigests"]
    )


def main(action: str) -> None:
    if action == "factory-images":
        return build()
    record = json.loads((D / "image.json").read_text())
    image = record["image"]
    if run("docker", "image", "inspect", image, "--format", "{{.Id}}") != record["id"]:
        raise ValueError
    if action == "factory-kind-load":
        run("kind", "load", "docker-image", "--name", "tunecurrent-factory", image)
    elif action == "factory-k8s-deploy":
        deploy(image)
    elif action == "factory-k8s-verify":
        for n in ROLES:
            print(k(NS, "rollout", "status", "deploy/" + n, "--timeout=150s"))
            pods = json.loads(k(NS, "get", "pods", "-l", "app=" + app(n), "-o", "json"))["items"]
            if len(pods) != 1:
                raise ValueError
            status = pods[0]["status"]["containerStatuses"][0]
            if not status["ready"] or not matches(image, record["id"], status["imageID"]):
                raise ValueError(status["imageID"])
            print(n, status["imageID"])
    else:
        raise ValueError


if __name__ == "__main__":
    main(sys.argv[1])
