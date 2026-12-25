# Handoff after Day 8

Read AGENTS.md, README.md, docs/ARCHITECTURE.md, docs/ROADMAP.md,
docs/PROGRESS.md, docs/specs/day-08.md and ADR 0004. Inspect Git status,
recent commits, remote and CI. For a fresh checkout use make setup and
make frontend-install. Development PostgreSQL remains on 127.0.0.1:55436
at Alembic 0003. Preserve .factory/db.env, .factory/day8-before.dump and
the existing named volume. One clearly labeled synthetic Day 8 job remains
for durability evidence. The verification server on 8018 was stopped.
Restart older API processes to load the new routes. Check port ownership
before using FACTORY_API_PORT=8001.

Run make check (200 offline), make db-test-up, make db-test (12 real database
cases), make db-test-stop, make db-check, make frontend-check (23 tests) and
make frontend-build. The dashboard still shows demo engineering activity.

Day 9 is structured plan generation for human review. Inspect factory/contracts.py,
factory/tasks.py, factory/llm and factory/retrieval. Bind plan proposals to
the exact job, task UUID, digest and base SHA. Validate bounded structured
output against the permitted paths and operations. Test malformed, stale
and scope-expanding proposals with mocks. Treat source excerpts and model
output as untrusted. Never write approval records from a planner or convert
development approvals into execution rights. No automatic coding or shell
execution. Keep inference concurrency at one. No embedding model has been
installed. No cluster action is required. Only use .factory/kubeconfig and
kind-tunecurrent-factory for authorized factory work.
