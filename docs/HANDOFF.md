# Handoff after Day 5

Read AGENTS.md, README.md, docs/ARCHITECTURE.md, docs/ROADMAP.md,
docs/PROGRESS.md and docs/specs/day-05.md. Inspect status, recent commits,
remote and CI. On a fresh checkout run make setup and make frontend-install.
Validate with make check (64 tests), make frontend-check (23 tests) and
make frontend-build. Follow README for separate development terminals.
During verification kubectl owned 8000, so both local commands used
FACTORY_API_PORT=8001. Check port ownership before restarting either service.

Day 6 covers PostgreSQL migrations and durable run records. Inspect factory/models
and existing settings. Define the initial run schema and isolated migration
and persistence tests. Keep database credentials out of source. Avoid changing
probe semantics without reviewing new startup requirements. Keep demo fixtures
separate until backed by actual records. Retrieval belongs to Day 7.

Overview and Settings use frontend/src/health.ts. The backend metadata handler
is factory/api/model_status.py. Never use generation for health or expose Ollama
to the browser. No cluster was changed. For authorized factory work use only
--kubeconfig .factory/kubeconfig --context kind-tunecurrent-factory.
