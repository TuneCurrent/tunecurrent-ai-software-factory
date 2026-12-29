# Factory operations

Read AGENTS.md and HANDOFF.md first. The only permitted development
context is kind-tunecurrent-factory in .factory/kubeconfig. Keep the native
model, Docker Desktop PostgreSQL and Redis, sandbox VM and factory node
separate. Never redirect a worker at another database or launch a second
host poller. Review [access and startup](specs/day-26.md) and
[deployment](specs/day-25.md) before making changes.

1. Inspect Git, available memory, swap, disk and ollama ps. Check services
   using DOCKER_CONTEXT=desktop-linux and the existing .factory/db.env.
2. Run make db-check, make queue-check, make factory-k8s-status and
   make readiness-report. The last target verifies signed release history
   indirectly through the recorded target and image, checks the deployed
   pods and uses a rolled-back synthetic alert. It cannot authenticate
   a past human decision. Inspect operational alerts and investigate
   unknown dispatches before any replay.
3. Use make factory-k8s-dashboard, make monitoring-grafana,
   make monitoring-prometheus and make monitoring-traces in separate shells
   when the loopback ports are free. Grafana admin secret stays local.
4. Before upgrades capture a database backup, exercise both migration paths,
   retain the previous image identity and review manifest changes. Rebuild
   with make factory-images, factory-kind-load and factory-k8s-deploy in
   order. Recheck readiness and reopen forwards. A schema mismatch can
   block readiness. Do not roll back a schema to recover an image.
5. Close only your own port-forwards on exit. Scheduled maintenance must
   quiesce dispatch, drain workers and check inference and ownership before
   any approved service shutdown. Never remove persistent volumes.

The publisher monitors incidents. During its absence watch Prometheus
targets independently. Stale observations are historical. Use the host
CLI in [Day 27](specs/day-27.md) for authorized acknowledgment only.
[Performance limits](PERFORMANCE.md) apply before additional model work.
