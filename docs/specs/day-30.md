# Operational acceptance

With db-test and queue-test started, make acceptance exercises disposable
fixture delivery and release rejection. make recovery-acceptance exercises
checkpoint failures and distributed recovery. Stop only these test services
afterward. Keep the real factory running. Run make readiness-report and
inspect the live dashboards separately. See [assessment](../ACCEPTANCE.md).

The operator-only synthetic cluster exercise in scripts/rollout_check.py
requires separate scope confirmation, the exact original cluster, two pinned
static images and an unused acceptance-30 name. It is intentionally single-use.
Do not rerun against the preserved zero-replica deployment.
