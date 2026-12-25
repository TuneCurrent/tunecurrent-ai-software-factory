# Native Ollama diagnostics

Run `make ollama-check` with Python 3.12. It reads GET /api/version and
/api/tags at 127.0.0.1:11434 with five-second socket timeouts, bypassing
proxies and redirects. It prints a numeric version and exact tag status,
never model lists, raw responses or prompts. Exit 0 means the tag is installed.
This check does not load a model, generate text, pull weights or contact kind.

For errors, check `ollama --version`, start the native Ollama app if needed,
and inspect `ollama list` and `ollama ps` locally with OLLAMA_HOST scoped to
127.0.0.1:11434. For timeouts check memory pressure and active requests before
retrying. For malformed data verify the port serves Ollama and the version
has three numeric components. If missing, check `df -h "$HOME"`, confirm the
exact tag and obtain approval before `ollama pull qwen4:latest`. Never substitute
a tag. Keep private inventories out of logs.

## Observations on 2026-12-25

Apple M4 Pro, arm64, 48 GiB unified memory, 78 GiB disk free. CLI and API
reported Ollama 0.40.21. The exact qwen4:latest tag had ID 8669a5d169d3,
35,891,786,705 bytes on disk (CLI 35 GB), safetensors and MLX.
No model was loaded initially. After one cold request, Ollama reported
24 GB loaded, 100% GPU, MLX, context 32,768. The macOS memory_pressure
system-wide free indicator fell from 73% to 28%. These percentages are
system observations, not byte counts for available application memory.
Post-run swap used was 16,240.75 MiB. No pre-run swap baseline was taken,
so the change attributable to inference is unknown. Keep concurrency at one.

POST /api/generate returned HTTP 200, the expected short answer, done=true
and done_reason=stop. Wall time was 18.519 s. Ollama duration fields are ns.

| Field | Value |
| --- | ---: |
| total_duration | 18493007875 |
| load_duration | 14533692750 |
| prompt_eval_count | 28 |
| prompt_eval_duration | 3789827334 |
| eval_count | 1 |
| eval_duration | 166384167 |

Positive output count × 1e9 / positive eval_duration gives 6.01 tokens/s.
One token cannot establish sustained throughput or warm latency.

## Docker Desktop and kind

A disposable non-root factory pod resolved host.docker.internal, connected to
TCP 11434 and received HTTP 200 from both metadata paths with matching
version and tag. The Mac listener was 127.0.0.1:11434. No listener change
was needed. Pod loopback refers to the pod. Only metadata was tested from
kind. No pod generation, authentication or isolation guarantees were tested.

Treat Docker Desktop host access as a trust boundary. Other workloads might
also reach this unauthenticated API. Before allowing untrusted jobs, enforce
and test default-deny egress with a policy-capable network provider, including
denial of direct host access. If mediated access is needed, seek approval
for a host proxy on a Docker-only interface at port 11435 requiring mutual
TLS, allowing only the factory client and approved inference paths, forwarding
to loopback 11434. Verify direct bypass and LAN access are blocked first.
This is a proposal. No proxy, firewall change or wildcard bind was applied.
If DNS or TCP fails elsewhere, check Docker Desktop host routing and pod DNS
before considering any configuration change.
