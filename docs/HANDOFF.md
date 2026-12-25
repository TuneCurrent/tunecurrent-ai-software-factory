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

Run make check (245 offline), make db-test-up, make db-test (16 real database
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
