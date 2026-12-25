# Handoff after Day 2

Read AGENTS.md, README.md, docs/PROGRESS.md and docs/ROADMAP.md.
Check `git status -sb`, `git remote -v`, recent commits and GitHub CI.
Run `make setup` on fresh checkouts, then `make check` (14 offline tests)
and `make ollama-check` on the Mac. See docs/OLLAMA.md and docs/specs/day-02.md.

Day 3 should add a typed local inference client under factory/llm, explicit
timeouts covering cold load and a single-request gate. Test timeout, cancellation
and gate release offline. Keep probes independent. Use only qwen4:latest.
Monitor memory and swap before longer runs. The single-token sample is not
a capacity estimate. Keep dashboard work for Day 4.

Host generation and factory pod metadata succeeded. Pod inference remains
untested. Do not widen the listener or allow untrusted jobs access. The
diagnostic pod was deleted. For authorized cluster work use only
`kubectl --kubeconfig .factory/kubeconfig --context kind-tunecurrent-factory -n software-factory`.
