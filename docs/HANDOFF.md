# Handoff after Day 4

Read AGENTS.md, README.md, docs/ARCHITECTURE.md, docs/ROADMAP.md,
docs/PROGRESS.md and docs/specs/day-04.md. Inspect git status -sb, remote,
recent commits and CI. Use make setup and make frontend-install on a fresh
checkout. Run make check (49 tests), make frontend-check (9 tests) and
make frontend-build. Start make run and make frontend-dev in separate terminals.

Day 5 should add API and model status to the overview. Inspect factory/api/main.py,
scripts/ollama_check.py and frontend/src/App.tsx. Proxy only explicit local API
paths via Vite. Read /healthz and /readyz independently. Add a separate
server-side, time-bounded metadata check for qwen4:latest with sanitized results.
Never call Ollama directly from the browser or generate text for health checks.
Test loading, unavailable, missing model, timeout and recovery with mocks.
Preserve the Demo data label on all sample metrics in frontend/src/data.ts.

Keep inference concurrency at one. Day 3 generation remains offline-tested
only due to swap usage. No cluster work is required. For authorized cluster
work use only --kubeconfig .factory/kubeconfig --context kind-tunecurrent-factory.
