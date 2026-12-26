# Day 12 — Adversarial boundary verification

Scope includes contracts, planning, repository scope, handoff, fixed Docker
fixtures and cleanup under simulated faults. No generic executor, new
workload, real repository grant, model invocation or approval path is added.

Read the [threat matrix](../security/day-12-threat-matrix.md), [measured
results](../security/day-12-results.md) and [ADR 0008](../adr/0008-adversarial-test-boundaries.md).
Acceptance requires positive controls alongside rejected inputs, no exact
canary hits on monitored surfaces, fail-closed responses to metadata or
ownership mismatches, and observed cleanup after the approved live probes.

## Reproduction

Use the existing operator pin and Day 11.1 isolated VM. Stop if preflight
fails. Never rotate the pin to satisfy a test.

```sh
make check
make repository-demo
DOCKER_CONTEXT=desktop-linux make db-test-up
DOCKER_CONTEXT=desktop-linux make db-test
DOCKER_CONTEXT=desktop-linux make db-test-stop
DOCKER_CONTEXT=desktop-linux make db-check
make frontend-check
make frontend-build
make sandbox-demo
make sandbox-live
docker --context colima-factory-sandbox ps -aq
```

Stop the disposable test database even on failure. Check the unchanged
desktop context, service identities and private checksums separately.
The ordinary test run uses fakes and local pipes. PostgreSQL testing uses
only disposable databases. Live testing is explicit and sequential.
