# Handoff after Day 13

Read AGENTS.md, README, architecture, roadmap, progress, specs/day-13.md,
ADR 0009 and Day 12 security results. Verify status, remote and both CI jobs.
Preserve .factory/db.env, backups, PostgreSQL on 127.0.0.1:55436, revision
0005 and named volume. Do not recreate the database. Use make db-up
DB_START_EXISTING=1 for a stopped existing container on desktop-linux.
Verify live evidence without inference using
`.venv/bin/python -m scripts.patch review 85d666e3-a782-472d-abda-01ce01331830 --synthetic`.
No real grants exist. Review remains non-executable.

Run make check (513 offline), make repository-demo, make db-test-up,
make db-test (37), make db-test-stop, make db-check, make frontend-check
(23) and make frontend-build. Smoke commands write new fixture data.

## Dedicated sandbox

Day 12 passed both live targets with zero remaining containers.
See security/day-12-results.md for evidence and ADR 0007 for
provisioning. Use the README restart command with --mount none and
--activate=false. Preserve the operator pin. The Docker Desktop context
must remain desktop-linux. Set DOCKER_CONTEXT=desktop-linux for local
database Make targets. Verify the sandbox is empty with
`docker --context colima-factory-sandbox ps -aq`. Never prune. No model,
repository code or approval may initiate a run.

## Day 14 — Bounded test jobs and result capture

Design a separate execution path. Pin proposal UUID and digest, revalidate
current task, repository grant, commit, preimages and canonical diff. Verify
materialization only in a disposable workspace. Require independently approved
test command definitions and explicit execution authorization separate from
development approval. Keep the fixed synthetic runner unchanged. Enforce
sandbox isolation, resource limits, network denial, bounded output and
artifact retention. Capture results against immutable identity. Test cancellation,
cleanup and uncertain cleanup failures using the Day 12 procedure. No automatic
merge or deployment. No execution is authorized by this handoff.
