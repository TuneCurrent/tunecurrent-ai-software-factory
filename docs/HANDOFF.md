# Handoff after Day 3

Read AGENTS.md, README.md, docs/PROGRESS.md, docs/ROADMAP.md and docs/specs/day-03.md.
Inspect git status -sb, git remote -v, recent commits and CI. Run make setup
on fresh checkouts and make check for the 49-test offline baseline.

Day 4 is the React, TypeScript, Vite, Tailwind CSS and shadcn/ui dashboard
shell. Inspect Node and package manager availability first. Build a responsive
navigation and dashboard layout with clearly labeled placeholders. Document
local startup and validate the frontend build and keyboard navigation.
Save live status integration for Day 5. Keep Ollama out of the browser.

The Python client is documented in docs/OLLAMA.md. No API generation route
exists. Keep probes independent. Only host generation via the Day 2 diagnostic
and pod metadata have live evidence. The Day 3 client was tested offline.
Recheck swap and pressure before any manual smoke request. Maintain a single
inference process. No cluster changes are needed for dashboard development.
Use only --kubeconfig .factory/kubeconfig --context kind-tunecurrent-factory
for authorized Kubernetes work.
