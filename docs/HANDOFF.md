# Handoff after Day 14 implementation

Read AGENTS.md, README, architecture, roadmap, progress, ADRs 0007–0010,
specs/day-14.md and security/day-14-results.md. Inspect status, remote, recent
commits and diffs. Day 13 at 69e67d2 is the published baseline. Day 14 is
local only. No approval for live execution, development migration, database
restart or push was given. No permit or execution job was created in development.

Run make check (583 offline), make repository-demo, make execution-check
(70 included), make db-test-up, make db-test (51), make db-test-stop,
make frontend-check (23) and make frontend-build. Use DOCKER_CONTEXT=desktop-linux
for database targets. Development remains at 0005. Check 0006 against a
migrated disposable copy until authorized. Preserve credentials, backups,
named volume and all original rows. Use make db-up DB_START_EXISTING=1
only for the stopped existing development container.

## Dedicated sandbox

Day 12 passed both live targets with zero remaining containers.
See security/day-12-results.md for evidence and ADR 0007 for
provisioning. Use the README restart command with --mount none and
--activate=false. Preserve the operator pin. The Docker Desktop context
must remain desktop-linux. Set DOCKER_CONTEXT=desktop-linux for local
database Make targets. Verify the sandbox is empty with
`docker --context colima-factory-sandbox ps -aq`. Never prune. No model,
repository code or task approval may initiate a run.

## Pending acceptance

Verify the Day 13 proposal and both plans using the spec. Compare both
bindings with the separate acceptance request. Obtain explicit approval
before migration, then follow the backup and restoration procedure. Obtain
two independent one-use permits before the corresponding live starts.
Record actual counts, cleanup and review evidence. Stop on uncertainty.
Verify persistence after a controlled restart only if separately authorized.
No Qwen4 request is needed. Before authorized publication check remote main,
push without force and verify both GitHub jobs against the exact commit.

## Day 15 — Not started

The roadmap calls for reviewing diffs and presenting findings in the dashboard.
Keep review read-only and execution authority outside the dashboard.
