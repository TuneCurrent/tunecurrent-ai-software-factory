# Handoff after Day 10

Read AGENTS.md, README.md, architecture, progress, roadmap, specs/day-10.md
and ADR 0006. Check status, remote, commits and CI before editing. Use make
setup and make frontend-install on a fresh checkout. Preserve .factory/db.env,
development PostgreSQL on 127.0.0.1:55436, backups and named volume. Alembic
0004 is current. The live one-step proposal in specs/day-09.md survived a
factory-only restart. No additional inference is necessary for this work.

Run make repository-demo, make check (281 offline), make db-test-up,
make db-test (17), make db-test-stop, make db-check, make frontend-check
(23) and make frontend-build. CI covers backend, isolated DB and frontend.
No real repository grants exist. Never derive policy from task or plan text.

## Day 11 — Isolated execution sandbox with resource limits

Start with factory/repositories/workspace.py and ADR 0006. Design a separate
unprivileged runtime using synthetic fixtures. Keep the source repository,
host credentials, sockets and writable host mounts out. Transfer only
verified inputs, enforce read-only input and separate bounded scratch space.
Deny network by default. Bound CPU, memory, processes, wall time, logs and
output bytes. Test timeout, termination and cleanup before any integration.
Recheck task freshness and manifest hashes at handoff. Keep execution denied
for development approvals and plans. Do not execute generated instructions.
No cluster action is implied. For separately authorized factory work use only
.factory/kubeconfig and kind-tunecurrent-factory. Leave tunecurrent-music alone.
