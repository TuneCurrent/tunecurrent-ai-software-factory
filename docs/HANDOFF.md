# Handoff after Day 9

Read AGENTS.md, README.md, docs/ARCHITECTURE.md, docs/ROADMAP.md,
docs/PROGRESS.md, docs/specs/day-09.md and ADR 0005. Inspect Git status,
recent commits, remote and CI. For a fresh checkout use make setup and
make frontend-install. Development PostgreSQL remains on 127.0.0.1:55436
at Alembic 0004. Preserve .factory/db.env, both Day 8 and Day 9 backups (including .factory/day9-before.dump) and
the existing named volume. One clearly labeled synthetic Day 8 job remains
for durability evidence. The verification server on 8018 was stopped.
Restart older API processes to load the new routes. Check port ownership
before using FACTORY_API_PORT=8001.

Run make check (247 offline), make db-test-up, make db-test (16 real database
cases), make db-test-stop, make db-check, make frontend-check (23 tests) and
make frontend-build. The dashboard still shows demo engineering activity.

On the original volume, verify the injected-transport fixture with
`.venv/bin/python -m scripts.plan review dc447368-f015-4fca-bbd8-e2472234ef7c`.
This synthetic revision 2 proposal survived a Compose db restart. One cold live smoke returned duplicate entries and was rejected.
See the Day 9 spec before any separately authorized repeat. Follow README only with approval and sufficient
memory for one smoke call. No embedding model is required or installed.

Day 10 covers repository allowlists and scoped checkout rules. Start with
factory/contracts.py, factory/retrieval/source.py and factory/planning/validate.py.
Define a deny-by-default repository policy and bind checkout scope to the
exact base SHA and permitted paths. Test wrong owners, revision mismatches,
traversal and symlink escapes with isolated fixtures. Keep planner output
untrusted and execution disabled. No cluster work is needed. Only use
.factory/kubeconfig and kind-tunecurrent-factory for authorized factory work.
Obtain explicit push authorization before publishing and then verify CI.

## Day 9.1 follow-up before closing live acceptance

The authorized two calls are exhausted. Pending synthetic task revision
8a778660-0c5a-42cd-a52e-6a3a49481dcd has no proposal. Preserve it. Read the
Day 9.1 measurements. With a new live budget and adequate memory, run
`.venv/bin/python -m scripts.plan smoke --live --persist` once to test the
narrower schema. Compare saved content with the task revision ID, number,
digest, job, repository and base SHA, check origin ollama and execution denial,
then compare CLI review and stored content before and after a factory-only
database restart. Do not count the injected fixture as live evidence.
