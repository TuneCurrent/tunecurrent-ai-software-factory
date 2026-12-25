# Day 9 — Local implementation proposals

Generate a review-only proposal against one exact current revision. Reject
stale bindings both before inference and at insertion. Require unique IDs,
1–12 distinct steps, exact contract scope, acyclic dependencies, verification
and criterion coverage, and explicit human review. Resolve numbered evidence
only against supplied repository, commit, path, line range and content hash.
The server binds identity and provenance. See [CLI usage](../../README.md#day-9-local-planner).

## Limits

Allow four excerpts of at most 2 KiB each within 12 KiB of task and evidence
JSON. Send a separate object schema of at most 16 KiB to qwen4:latest via
non-streaming POST /api/generate, temperature zero, context 8192 and at most
1024 predicted tokens subject to the configured ceiling. Reject drafts larger
than the smaller of 16 KiB and the task output budget. Bound the final record
to 24 KiB. On failure reduce scope or correct the binding before a new manual
attempt. Never automatically retry or print model payloads.

## Verification on the development host

- make check passed Ruff, formatting, strict mypy and 244 offline tests.
  The 16 database tests skipped offline passed separately with make db-test.
  Mock transports covered schema forwarding, injection, failure, cancellation,
  gate recovery, scope, dependency validation and task changes during generation.
- Backed up populated 0003 with pg_dump, restored to disposable PostgreSQL
  and rehearsed 0004. Compared counts and row fingerprints across all eight
  existing tables before and after make db-migrate on the original volume.
  All matched. make db-check found no drift. PostgreSQL 17.12, vector 0.8.2.
- Saved one injected-transport proposal for a synthetic task. Compared CLI
  review output and prior data fingerprints after restarting only Compose db.
  Both matched. No approval changes.
- make frontend-check passed 23 tests. make frontend-build succeeded.
- No live model call was authorized. ollama ps was empty, memory_pressure -Q
  reported 85% free and swap usage was about 11,093 MiB. Live schema support,
  latency, load time, token counts and throughput remain unmeasured.
