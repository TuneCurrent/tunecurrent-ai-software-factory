# Handoff after Day 11.1

Read AGENTS.md, README.md, architecture, progress, roadmap, specs/day-10.md, specs/day-11.md
and ADRs 0006 and 0007. Check status, remote, commits and CI before editing. Use make
setup and make frontend-install on a fresh checkout. Preserve .factory/db.env,
development PostgreSQL on 127.0.0.1:55436, backups and named volume. Alembic
0004 is current. The live one-step proposal in specs/day-09.md survived a
factory-only restart. No additional inference is necessary for this work.

Run make repository-demo, make check (349 offline), make db-test-up,
make db-test (17), make db-test-stop, make db-check, make frontend-check
(23) and make frontend-build. CI covers backend, isolated DB and frontend.
No real repository grants exist. Never derive policy from task or plan text.

## Dedicated sandbox

Day 11.1 passed make sandbox-demo and make sandbox-live on opposite sides
of a VM restart. See specs/day-11.md for the evidence and ADR 0007 for
provisioning. Use the README restart command with --mount none and
--activate=false. Preserve the operator pin. The Docker Desktop context
must remain desktop-linux. Set DOCKER_CONTEXT=desktop-linux for local
database Make targets. Verify the sandbox is empty with
`docker --context colima-factory-sandbox ps -aq`. Never prune. No model,
repository code or approval may initiate a run.

## Day 12 — Adversarial containment and secret handling

Begin offline with synthetic canaries. Test prompt injection in task, source,
plan and output fields, forged manifests, stale tasks and attempted command,
mount, environment and networking overrides. Check logs, results and errors
for canary leakage. Exercise interruption, daemon loss and cleanup identity
mismatches with fakes. On the isolated verified engine, extend only reviewed
fixed probes. Never run model output or repository code. Keep approvals and
plans execution-denied and leave both Kubernetes clusters unchanged.
