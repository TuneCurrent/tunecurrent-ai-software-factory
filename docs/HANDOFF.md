# Handoff after Day 6

Read AGENTS.md, README.md, docs/ARCHITECTURE.md, docs/ROADMAP.md,
docs/PROGRESS.md, docs/specs/day-06.md and ADR 0002. Inspect git status,
recent commits, remote, CI and port ownership. Run make setup and make
frontend-install on a new checkout. Use make db-up, make db-migrate and
make db-check. The development DB was left running at 127.0.0.1:55436.
Preserve .factory/db.env and the named volume. Do not regenerate credentials
for an existing volume. The Day 6 verification API on 8016 was stopped.
Restart any older API before testing new routes. Port 8000 was previously
occupied by kubectl. Use FACTORY_API_PORT=8001 in both development terminals
if free. See README for examples.

Validate make check (90 passed, six integration cases skipped), make db-test-up,
make db-test (six real PostgreSQL cases), make db-test-stop, make frontend-check
(23 tests) and make frontend-build. The React jobs page stays on demo data.
No scheduling or execution is active. Keep Ollama out of persistence tests.

Day 7 is pgvector and source-attributed retrieval. Check extension availability
first. The current postgres:17-alpine image does not provision pgvector.
Plan a compatible PostgreSQL 17 extension image and verify backup restoration
on disposable storage before changing persistent infrastructure. Add a new
Alembic revision after 0001. Test retrieval isolation, source references and
untrusted-content handling. Do not replace or remove the existing volume.
No Kubernetes action is needed. For authorized cluster work use only
--kubeconfig .factory/kubeconfig --context kind-tunecurrent-factory.
