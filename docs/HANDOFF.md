# Handoff after Day 15

Read AGENTS.md, README, architecture, roadmap, ADRs 0007–0011 and the
Day 13–15 specifications and security records. Inspect status, diffs, history,
remote and CI. Preserve .factory/db.env, backups, database on 127.0.0.1:55436,
named volume, revision 0007, 49 previous rows and two immutable reviews.
Use DOCKER_CONTEXT=desktop-linux for database targets and DB_START_EXISTING=1
if starting the existing service. Preserve the Colima pin and dedicated empty
inventory. Never prune. No permits remain. No live reruns are authorized.

Verify using .venv/bin/python -m scripts.review inspect 5332faed-04d3-4450-8e50-ec2db4cae07e
and compare with security/day-15-results.md. Use the README loopback commands.
Run make check (623), make repository-demo, make db-test-up, make db-test (64),
make db-test-stop, make db-check, make frontend-check (34) and make frontend-build.
Smoke generation writes records and is unnecessary for readback.

## Day 16 — LangGraph orchestration, not yet implemented

Connect factory.planning.service.propose, factory.patching.service.generate,
factory.testing.jobs and factory.reviewing.service.generate through explicit
stages. Carry stable job and revision UUIDs, task digest, repository/base,
plan ID, snapshot, proposal ID and digest, execution references and checksums,
review ID and evidence digest. Keep secrets, permit bodies and source out of
graph state. Verify the current task, grant, hashes and stage ownership on
every transition and resume. Serialize inference through the existing gate.
Use durable stage IDs and inspect existing outputs before any repeated write.

Pause for human review before progressing from proposals. Default to execution
denied. A test request is pending only. Keep permit issuance and dispatch
under separate explicit operator control outside automatic transitions.
Consume only independently verified results. Route missing evidence to a
waiting state, stale inputs to revalidation, bad integrity to rejection and
timeouts or cancellation to explicit failure. Unknown cleanup blocks further
work pending operator investigation. Never replay ambiguous execution.
A successful review remains advisory. No automatic application, merge or deploy.
