# Handoff after Day 16

Read AGENTS.md, README, architecture, roadmap, ADRs 0007–0012 and the
Day 13–16 specifications and security records. Inspect status, diffs, history,
remote and CI. Preserve .factory/db.env, backups, database on 127.0.0.1:55436,
named volume, revision 0007, 49 previous rows and three immutable reviews.
Use DOCKER_CONTEXT=desktop-linux for database targets and DB_START_EXISTING=1
if starting the existing service. Preserve the Colima pin and dedicated empty
inventory. Never prune. No permits remain. No live reruns are authorized.

Verify using .venv/bin/python -m scripts.review inspect 5332faed-04d3-4450-8e50-ec2db4cae07e
and compare with security/day-15-results.md. Use the README loopback commands.
Run make check (666), make repository-demo, make db-test-up, make db-test (77),
make db-test-stop, make db-check, make frontend-check (43) and make frontend-build.
Smoke generation writes records and is unnecessary for readback.

## Completed Day 16

Read specs/day-16.md and security/day-16-results.md. The live CLI exited
with completed_review_only. Verify the new immutable review read-only with
`.venv/bin/python -m scripts.review inspect 5b3a4ad9-e456-5d12-9958-d662c76be3b3`.
Preserve all 52 rows. The dashboard export cannot resume the workflow.

## Day 17 — Future durable checkpoints

Replace Registry's InMemorySaver in factory/workflows/graph.py with an
explicit PostgreSQL checkpointer after a reviewed migration and restore
rehearsal. Version the serialized state and checkpoint namespace. Preserve
thread IDs, next nodes, pending interrupt identities, pending writes and
bounded audit IDs. Establish one owner per workflow with a lease and fencing
or equivalent transactional lock. Reject stale and repeated commands across
processes. Authenticate the operator separately. Keep the report non-resumable.

Before continuing, verify the current task, grant and immutable artifacts
against each operation ID. Investigate a crash between inference and write.
If a write succeeded before checkpoint persistence, verify and reuse the
committed artifact. Reject conflicts and never dispatch tests automatically.
Stop on stale revisions, unknown cleanup or unresolved ownership. Test
restart at each gate, crash windows before and after every write, concurrent
owners, stale leases, serialization upgrades, duplicate delivery, failed
reconciliation and absence of execution. No Day 17 work has started.
