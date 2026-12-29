"""Provision a bounded local monitoring stack. No cluster-wide API access."""

import json
import os
import secrets
from pathlib import Path

from scripts.cluster import MON, NS, ROLES, apply, resource, secret, service, workload

PANELS = {
    "Factory overview": [
        ("HTTP requests", "sum(rate(factory_http_requests_total[5m]))", "reqps"),
        ("Server errors", 'sum(rate(factory_http_requests_total{outcome="error"}[5m]))', "reqps"),
        (
            "Mean latency",
            "rate(factory_http_seconds_sum[5m])/rate(factory_http_seconds_count[5m])",
            "s",
        ),
    ],
    "Workflow and queue health": [
        ("Active workflows", "factory_active", "short"),
        ("Approval requests", "factory_pending", "short"),
        ("Outbox backlog", "factory_backlog", "short"),
        ("Oldest pending", "factory_oldest", "s"),
        ("Workflow heartbeat age", "factory_heartbeat", "s"),
    ],
    "AI inference performance": [
        ("Last duration", "factory_generation_seconds", "s"),
        ("Output tokens per second", "factory_token_rate", "short"),
        ("Occupied slots", "factory_occupied", "short"),
    ],
    "GitHub and R2 integration health": [
        ("Committed uploads", "factory_uploads", "short"),
        ("Poll successes", 'factory_cycles_total{job="poller",outcome="success"}', "short"),
        ("Verified merges", "factory_merges", "short"),
    ],
    "Kubernetes release health": [
        ("Latest deployment duration", "factory_deploy_seconds", "s"),
        ("Completed rollbacks", "factory_rollbacks", "short"),
        ("Scrape availability", "up", "short"),
    ],
    "Reliability and recovery": [
        ("Ambiguous reservations", "factory_ambiguous", "short"),
        ("Completed probes", "factory_probes", "short"),
        ("Failed rollouts", "factory_failed", "short"),
    ],
}


def dashboards() -> dict[str, str]:
    result = {}
    for i, (title, items) in enumerate(PANELS.items()):
        panels = [
            dict(
                id=j + 1,
                title=name,
                type="timeseries",
                datasource=dict(type="prometheus", uid="factory-prom"),
                targets=[dict(expr=q, refId="A")],
                gridPos=dict(x=j % 2 * 12, y=j // 2 * 8, w=12, h=8),
                fieldConfig=dict(defaults=dict(unit=unit, noValue="No samples")),
            )
            for j, (name, q, unit) in enumerate(items)
        ]
        result[f"factory-{i}.json"] = json.dumps(
            dict(
                title=title,
                uid=f"factory-{i}",
                schemaVersion=40,
                time={"from": "now-30m", "to": "now"},
                panels=panels,
            )
        )
    return result


def main() -> None:
    root = Path(".factory/day26")
    root.mkdir(parents=True, exist_ok=True)
    password = root / "grafana"
    if not password.exists():
        with os.fdopen(os.open(password, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as f:
            f.write(secrets.token_urlsafe(32))
    if password.is_symlink() or password.stat().st_mode & 0o077:
        raise PermissionError
    secret(MON, "grafana", {"password": password.read_bytes()})
    prom = dict(
        scrape_configs=[
            dict(
                job_name=n,
                scrape_interval="15s",
                metric_relabel_configs=[]
                if n == "api"
                else [
                    dict(
                        source_labels=["__name__"],
                        regex="factory_(active|pending|backlog|oldest|heartbeat|occupied|ambiguous|uploads|probes|merges|rollbacks|failed|deploy_seconds|generation_seconds|token_rate|http_.*)",
                        action="drop",
                    )
                ],
                static_configs=[dict(targets=[f"{n}.{NS}:" + ("80" if n == "api" else "9100")])],
            )
            for n in ROLES
        ],
    )
    collector = dict(
        receivers={"otlp": {"protocols": {"http": {"endpoint": "0.0.0.0:4318"}}}},
        exporters={
            "otlp": {
                "endpoint": "jaeger:4317",
                "tls": {"insecure": True},
                "sending_queue": {"queue_size": 64},
            }
        },
        processors={"batch": {"send_batch_size": 64}},
        service={
            "pipelines": {
                "traces": {"receivers": ["otlp"], "processors": ["batch"], "exporters": ["otlp"]}
            }
        },
    )
    source = dict(
        apiVersion=1,
        datasources=[
            dict(
                name="Factory",
                uid="factory-prom",
                type="prometheus",
                url="http://prometheus:9090",
                access="proxy",
                isDefault=True,
            )
        ],
    )
    provider = dict(
        apiVersion=1, providers=[dict(name="factory", type="file", options=dict(path="/boards"))]
    )
    for n, img, ports, mb, args, config in [
        (
            "jaeger",
            "jaegertracing/all-in-one:1.76.0",
            [16686, 4317],
            512,
            ["--memory.max-traces=1500"],
            {},
        ),
        (
            "collector",
            "otel/opentelemetry-collector:0.132.0",
            [4318],
            256,
            ["--config=/config/collector.yaml"],
            {"collector.yaml": json.dumps(collector)},
        ),
        (
            "prometheus",
            "prom/prometheus:v3.5.0",
            [9090],
            512,
            [
                "--config.file=/config/prom.yaml",
                "--storage.tsdb.path=/tmp/data",
                "--storage.tsdb.retention.time=6h",
                "--storage.tsdb.retention.size=160MB",
            ],
            {"prom.yaml": json.dumps(prom)},
        ),
        (
            "grafana",
            "grafana/grafana:12.1.1",
            [3000],
            320,
            [],
            {"source.yaml": json.dumps(source), "provider.yaml": json.dumps(provider)},
        ),
    ]:
        probe = dict(tcpSocket=dict(port=ports[0]), periodSeconds=10)
        obj = workload(
            n,
            img,
            mb,
            ports[0],
            args=args,
            readinessProbe=probe,
            livenessProbe=dict(**probe, failureThreshold=6),
        )
        pod = obj["spec"]["template"]["spec"]
        c = pod["containers"][0]
        pod["volumes"][0]["emptyDir"] = dict(sizeLimit="384Mi")
        if config:
            apply(MON, resource("ConfigMap", n, data=config))
            pod["volumes"].append(dict(name="config", configMap=dict(name=n)))
            c["volumeMounts"].append(dict(name="config", mountPath="/config", readOnly=True))
        if n == "grafana":
            apply(MON, resource("ConfigMap", "boards", data=dashboards()))
            pod["volumes"].append(dict(name="boards", configMap=dict(name="boards")))
            c["volumeMounts"].append(dict(name="boards", mountPath="/boards", readOnly=True))
            for folder, file in [("datasources", "source.yaml"), ("dashboards", "provider.yaml")]:
                c["volumeMounts"].append(
                    dict(
                        name="config",
                        mountPath=f"/etc/grafana/provisioning/{folder}/{file}",
                        subPath=file,
                        readOnly=True,
                    )
                )
            c["env"] = [
                dict(name="GF_" + key, value=value)
                for key, value in dict(
                    PATHS_DATA="/tmp/data",
                    PATHS_PLUGINS="/tmp/plugins",
                    ANALYTICS_REPORTING_ENABLED="false",
                    ANALYTICS_CHECK_FOR_UPDATES="false",
                    PLUGINS_PREINSTALL_DISABLED="true",
                ).items()
            ]
            c["env"].append(
                dict(
                    name="GF_SECURITY_ADMIN_PASSWORD",
                    valueFrom=dict(secretKeyRef=dict(name="grafana", key="password")),
                )
            )
        service(MON, n, *ports)
        apply(MON, obj)


if __name__ == "__main__":
    main()
