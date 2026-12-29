# 0022 · Single-node deployment

Restrict kubectl to kind-tunecurrent-factory. The API serves the production
React build on the same origin. Recreate singletons avoid duplicate pollers
at the cost of downtime. PostgreSQL ownership, checkpoints, outbox and global
inference reservations remain authoritative. Redis transports signed references.
Both dependencies and native Ollama stay on host.docker.internal. Keep Colima
and operator keys on the host. There is no sandbox socket or execution bridge.

Each pod uses a read-only root, a 64 MiB temporary memory volume, no API token,
25m CPU and 64 MiB requests, 500m CPU and 256–512 MiB application limits.
Readiness checks schema and applicable Redis authentication. Liveness is local.
Workers use solo execution and late acknowledgements. Investigate abandoned
work before retry. Kubernetes Secrets are scoped by role but may be plaintext
in etcd. Cluster administrators remain trusted. The shared DB role and PAT
do not provide per-process database or GitHub permission isolation.
Only the host impersonates a staging identity with get and patch on rollout-demo.
Never run untrusted workloads in this cluster. ClusterIP alone cannot isolate
pods and enforcement must be tested per policy. The staging denial test passed.
