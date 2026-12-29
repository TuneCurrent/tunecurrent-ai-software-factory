# Day 30 acceptance evidence

Fixture 94a7ddd2-8026-4ba8-bec8-617984f88163 reached completed_review_only
with checkpoint 1f203518-fab7-6cb4-8009-28e28a16c4e6 in an isolated database.
The new task and patch used a local synthetic pricing repository, a mocked
model and simulated original and patched evidence. The test checked a
pending plan gate, an ordered timeline and duplicate alert resolution.
Synthetic decisions exercised gate logic only. Multiple real Celery workers
processed four deliveries. Replacement and duplicate delivery preserved
one advisory review. Fixture preparation took 421 ms, startup 831 ms,
initial submission 32 ms. Publish through observed completion took
663, 746, 747 and 2197 ms including polling. Checkpoint detail reads took
7, 116, 118 and 229 ms. These are individual observations.
Planning contract tests were independent of this reuse-mode workflow.

Isolated tests exercised lost dispatch, race, rollback, stale ownership,
crash, post-checkpoint, duplicate, retry, cancellation and ambiguity paths.
Unavailable monitoring destinations used injected transport failures.
A blocked exporter with four queue slots accepted at most five of 101
spans for export, including the in-flight span. No live monitoring outages
were induced. See tests/test_telemetry.py and tests/test_incidents.py.

A separate preauthorized static fixture acceptance-30 in factory-staging
failed readiness and restored verified manifest
060e820fbfa1a31cb13baaaa4a417e733bc5acbf4c8855bd504b3d661c7e5d23.
The replica was scaled to zero after independent verification. The original
rollout-demo remained healthy. The synthetic fixture used the operator's
cluster context. It created no release approval or generated code.

Maintenance operation 60bb2788-9f1c-474e-97ad-168a2779645d completed on
attempt one. Trace c8c4382d92c8b9d066ad2d5ff5cb4626 linked the API,
PostgreSQL intent, outbox, Redis, Celery and result. JSON logs matched in
all three services. Prometheus sum(up) 5, factory_probes 3, factory_backlog
0, factory_occupied 0, factory_heartbeat 1.383 seconds. Grafana datasource
OK and six dashboards rendered. R2 evaluation readback took 292 ms including
API and local forwarding. HTTP 200 returned the correct failed outcome.

Application cgroup memory in bytes at one observation was 224124928 API,
152670208 workflow, 235700224 publisher, 168783872 maintenance and
152936448 poller. Monitor publisher headroom before increasing load.
The deployed build used base 573a0fa plus content hash
246057fa4de3a3c5e65d93163b8323c7841943d2a5f16166f599b71f0cb8bb7b.
Chrome covered four widths and six pages with zero axe violations and
no document overflow. 31 screenshots in .factory/day30 plus 20 in
.factory/day27. No screenshots or credentials committed.

Ruff, formatting, mypy, frontend lint, typecheck and production build passed.
879 offline including 62 evaluation cases/tests, 101 PostgreSQL, 8 distributed,
14 reliability, 4 kind and 60 frontend tests passed. 1066 unique cases.
The two focused acceptance tests overlap other suites. Test services stopped.
