# Day 2 · Native inference verification

Accept when the exact local model is inventoried, one bounded cold generation
is measured if installed, factory pod connectivity is tested and cleaned up,
and offline tests plus the host diagnostic pass. Keep probes independent and
avoid downloads, hosted prompts, listener changes and unrelated clusters.

## Execution record · 2026-12-25

- `git ls-remote origin refs/heads/main` confirmed f4745e2.
  `gh run list --commit f4745e2556eef6cdccfa8f057dda0bdcd60309e0` confirmed
  [Day 1 CI success](https://github.com/TuneCurrent/tunecurrent-ai-software-factory/actions/runs/51841632705).
- Ran `uname -m`, `sysctl hw.memsize machdep.cpu.brand_string`, `memory_pressure -Q`,
  `df -h "$HOME"`, `sysctl vm.swapusage`, `lsof -nP -iTCP:11434 -sTCP:LISTEN`,
  `ollama --version`, `ollama list` and `ollama ps`. Local curl GETs to
  /api/version and /api/tags confirmed the server and exact model.
- Used `kubectl --kubeconfig .factory/kubeconfig --context kind-tunecurrent-factory -n software-factory`
  with `create -f -`, `logs -f` and `delete` on one generated pod name.
  The preloaded tunecurrent-factory-api:dev image ran Python socket.getaddrinfo
  and http.client GETs to host.docker.internal:11434 with five-second timeout,
  no service token or privileges. Both returned 200. Deletion confirmed.
- Used `python3.12` with http.client.HTTPConnection to 127.0.0.1:11434,
  180-second timeout, timing POST /api/generate through JSON parsing with
  time.monotonic. Sent one request with the following fixed public test input.

```json
{"model":"qwen4:latest","prompt":"Reply only with OK.","stream":false,"think":false,"options":{"seed":42,"temperature":0,"num_predict":16}}
```

- HTTP 200, expected answer, 18.519 s cold wall time, GPU only.
  See [full metrics and security limits](../OLLAMA.md).
- `make ollama-check` passed. `make check` passed Ruff, strict mypy and
  all 14 offline tests, including seven unchanged Day 1 cases. No runtime
  client or infrastructure configuration changes were made.
