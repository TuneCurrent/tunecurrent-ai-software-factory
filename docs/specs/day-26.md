# Day 26 · Local operations

Use [Day 25](day-25.md) for the five application roles. The only context is
kind-tunecurrent-factory via .factory/kubeconfig. Start Docker Desktop, existing
development DB and queue and native Ollama before checking service readiness.
Keep the dedicated sandbox separate. Do not launch duplicate host consumers.

On a fresh factory node load the ARM64 versions listed in scripts/monitor.py.
For each pinned image use Docker Desktop, docker pull and
`kind load docker-image --name tunecurrent-factory IMAGE`. If multi-platform
import reports missing content, use the explicitly named factory node only.

```sh
export DOCKER_CONTEXT=desktop-linux
docker image save --platform linux/arm64 "$image" | docker exec -i tunecurrent-factory-control-plane ctr -n k8s.io images import --platform linux/arm64 -
make monitoring-deploy
make factory-k8s-status
make factory-k8s-verify
make factory-kind-test
make staging-verify
```

Run each required forward in its own terminal when its port is free.

| Command | Loopback address |
| --- | --- |
| make factory-k8s-dashboard | http://127.0.0.1:18080 |
| make monitoring-grafana | http://127.0.0.1:13000 |
| make monitoring-traces | http://127.0.0.1:16686 |
| make monitoring-prometheus | http://127.0.0.1:19090 |

Use admin with the protected .factory/day26/grafana file locally. Never copy
it into issues or logs. Ctrl-C stops a forward. Reopen after pod replacement.
Do not delete the cluster or volumes. For an authorized shutdown quiesce
poller and publisher first, drain workers and verify no active reservations
before scaling remaining roles down. Preserve the development DB and queue.
Reapply the reviewed manifests to resume. Avoid the legacy Day 1 deploy target.

Troubleshoot missing traces by checking service readiness, the operation UUID
and traceparent. A pending probe retries at most three deliveries. Check
Prometheus /targets before diagnosing missing graphs. Missing samples differ
from zero. Never repeat inference to fill dashboards.
