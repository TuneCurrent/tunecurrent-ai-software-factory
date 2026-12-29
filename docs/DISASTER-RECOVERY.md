# Disaster recovery

Preserve the owner-only operator keys, workflow key, credential files,
kubeconfig, image records and R2 object references separately from database
backups. Do not include them in logs or Git. Restrict backup access and use
encrypted storage. Check file checksums without printing values.

For an authorized backup use a new, protected destination. Never overwrite an
existing archive. The test restore below assumes a fresh disposable service,
with no prior database named restore_drill. Stop on any error.

```sh
set -eu
umask 077
export DOCKER_CONTEXT=desktop-linux
archive=$(mktemp .factory/backup.XXXXXXXX)
dc_factory() { docker compose --env-file .factory/db.env "$@"; }
dc_factory exec -T db pg_dump -U factory -Fc factory >"$archive"
dc_factory exec -T db pg_restore -l <"$archive" | wc -l
make db-test-up
dc_factory exec -T db-test createdb -U factory restore_drill
dc_factory exec -T db-test pg_restore --exit-on-error -U factory -d restore_drill <"$archive"
```

Compare original table counts and ordered row fingerprints at a consistent
snapshot. Verify checkpoint tables in factory_graph_v1. Use the isolated
test migration helper in tests/test_plans_db.py on the restored and empty
databases. Stop only db-test afterwards. Never restore on top of development.
A real cutover needs separate approval and a new target.

After broker loss inspect PostgreSQL outbox, ownership and delivery phases.
Reconcile remote artifacts and dispatch receipts before retry. Never clear
ambiguous inference automatically. Confirm checkpoint identity and task
revision before any authorized continuation. Validate R2 by digest through
the local artifact endpoint. Reconcile worker heartbeats after replacement.

Recover the monitoring stack using make monitoring-deploy and the retained
local Grafana secret. Dashboards are provisioned from source. Lost in-memory
traces and expired samples cannot be reconstructed from a database dump.
