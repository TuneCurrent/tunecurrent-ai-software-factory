# Handoff after Day 1

Read AGENTS.md, README.md, docs/PROGRESS.md and docs/ROADMAP.md. Check
`git status -sb`, `git remote -v` and `git log -3 --oneline`. Verify the
foundation commit on origin and inspect GitHub Actions before starting Day 2.
Run `make setup` on a fresh checkout and `make check` for the seven-test baseline.

The API entry point is factory/api/main.py. Settings live in factory/config/settings.py.
Other factory packages are placeholders. The validated local cluster was left
running. Check `kind get clusters` and use only
`kubectl --kubeconfig .factory/kubeconfig --context kind-tunecurrent-factory -n software-factory get pods`.
On a fresh machine with no factory cluster, follow README when authorized.
Never target the default context. The kubeconfig is local and ignored.

Next, inventory native Ollama with `ollama --version` and `ollama list`.
Verify qwen4:latest availability before downloading anything. Record host memory
headroom and test a restricted network path from kind to the native server.
Do not expose Ollama publicly or substitute a hosted model. Keep concurrency
at one and the API probes independent of optional services. Document findings
before implementing the Day 3 client. Dashboard work starts Day 4.
