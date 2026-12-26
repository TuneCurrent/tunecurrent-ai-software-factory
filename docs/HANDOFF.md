# Handoff after Day 12

Read AGENTS.md, README.md, architecture, progress, roadmap, specs/day-12.md,
security/day-12-results.md and ADRs 0006 through 0008. Check status, remote, commits and CI before editing. Use make
setup and make frontend-install on a fresh checkout. Preserve .factory/db.env,
development PostgreSQL on 127.0.0.1:55436, backups and named volume. Alembic
0004 is current. The live one-step proposal in specs/day-09.md survived a
factory-only restart. No additional inference is necessary for this work.

Run make repository-demo, make check (428 offline), make db-test-up,
make db-test (23), make db-test-stop, make db-check, make frontend-check
(23) and make frontend-build. CI covers backend, isolated DB and frontend.
No real repository grants exist. Never derive policy from task or plan text.

## Dedicated sandbox

Day 12 passed both live targets with zero remaining containers.
See security/day-12-results.md for evidence and ADR 0007 for
provisioning. Use the README restart command with --mount none and
--activate=false. Preserve the operator pin. The Docker Desktop context
must remain desktop-linux. Set DOCKER_CONTEXT=desktop-linux for local
database Make targets. Verify the sandbox is empty with
`docker --context colima-factory-sandbox ps -aq`. Never prune. No model,
repository code or approval may initiate a run.

## Day 13 — Review-only patch proposals

Inspect contracts, tasks, repository policy, workspace manager and Day 12
tests. Design patch generation against a current immutable task and an
operator-approved exact Git snapshot. Independently validate repository,
base SHA, revision, digest, exact paths, file-change and output budgets.
Reject new unrelated paths, hidden components, renames or mode changes that
expand scope. Recheck freshness and preimage hashes before review. Keep
patches separate from source. Require human review and retain execution denial.

Never automatically modify a source repository, execute generated commands,
merge or deploy. The synthetic runner remains fixed. Extend canary and
injection tests to patch metadata and diagnostics. Follow the Day 12 operator
procedure for uncertain cleanup. The Day 12 commit is local pending explicit
push authorization. Verify both remote jobs after publication.
