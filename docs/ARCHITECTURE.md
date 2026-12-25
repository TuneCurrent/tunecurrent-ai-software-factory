# Architecture

## Running today

Uvicorn serves factory.api.main on port 8000. Pydantic Settings validates
configuration at import. Both GET probes are process-local. In kind, a ClusterIP
Service routes port 80 to a single non-root pod in software-factory. The pod
has a read-only root filesystem and no mounted service account token.
factory-sandbox, factory-monitoring and factory-staging are empty namespaces.
Namespaces alone do not isolate untrusted execution.

## Intended design

A React dashboard submits work to FastAPI. LangGraph coordinates planning,
coding, testing and review. PostgreSQL stores runs and checkpoints, pgvector
supports retrieval, Redis brokers Celery tasks and Cloudflare R2 stores artifacts.
Use stable task IDs and idempotent writes before enabling retries. Route all
runtime inference through one shared slot to native macOS Ollama with
qwen4:latest. Verify host routing from kind before use. Pod loopback cannot
reach the Mac. No paid model API is required.

## Required before runtime execution

Allowlist repositories and operations. Treat source, issues, model output and
retrieval as data that cannot change policy. Validate structured tool arguments
outside the model. Use disposable isolated workspaces with CPU, memory, time and
network limits, denied egress by default, scoped short-lived credentials and no
host mounts, Docker socket or unrestricted host access. Redact logs and audit
tool decisions. Bound transient retries with backoff and a terminal failure
state. Require human approval of the exact revision before merge and again
before deployment. These controls are design requirements, not an implemented sandbox.

## Day 2 verification

The standalone host diagnostic checks metadata only. Native generation worked
on the Mac. A factory pod reached Ollama metadata via host.docker.internal:11434
with the server still bound to Mac loopback. This unauthenticated path requires
isolation before untrusted execution. See [network findings](OLLAMA.md).
No application client, pod configuration or probe dependency was added.
