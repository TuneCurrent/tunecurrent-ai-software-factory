# Handoff after Day 11 implementation

Read AGENTS.md, README.md, architecture, progress, roadmap, specs/day-10.md, specs/day-11.md
and ADRs 0006 and 0007. Check status, remote, commits and CI before editing. Use make
setup and make frontend-install on a fresh checkout. Preserve .factory/db.env,
development PostgreSQL on 127.0.0.1:55436, backups and named volume. Alembic
0004 is current. The live one-step proposal in specs/day-09.md survived a
factory-only restart. No additional inference is necessary for this work.

Run make repository-demo, make check (338 offline), make db-test-up,
make db-test (17), make db-test-stop, make db-check, make frontend-check
(23) and make frontend-build. CI covers backend, isolated DB and frontend.
No real repository grants exist. Never derive policy from task or plan text.

## Close Day 11 before relying on containment

The desktop-linux VM has identity user/group maps. The ordinary suite passed,
but both sandbox targets correctly stopped before fixtures. Preserve the
current daemon, database and kind nodes. A dedicated Linux ARM64 engine
with private remapped user namespaces, cgroup v2 and built-in seccomp is
needed. Review the fixed context selection in factory/sandbox/docker.py for
that isolated engine. Verify its local socket, pin from ADR 0007 and run
make sandbox-live. Require all eight fixture outcomes, a second clean scratch
run, unchanged snapshot hashes, observed exits and zero residual containers.
Record evidence in specs/day-11.md. Do not weaken preflight. Day 11 publication
is pending authorization. Verify both Actions jobs after a permitted push.

## Day 12 — Adversarial containment and secret handling

Begin offline with synthetic canaries. Test prompt injection in task, source,
plan and output fields, forged manifests, stale tasks and attempted command,
mount, environment and networking overrides. Check logs, results and errors
for canary leakage. Exercise interruption, daemon loss and cleanup identity
mismatches with fakes. On the isolated verified engine, extend only reviewed
fixed probes. Never run model output or repository code. Keep approvals and
plans execution-denied and leave both Kubernetes clusters unchanged.
