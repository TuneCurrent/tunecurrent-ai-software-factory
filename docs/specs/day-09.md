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

- make check passed Ruff, formatting, strict mypy and 245 offline tests.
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

## Authorized live smoke

One cold local run of `scripts.plan smoke --live` took 24.570 seconds including
CLI startup. qwen4:latest (8669a5d169d3, 35 GB installed) returned structured
JSON that passed Draft parsing but failed independent duplicate validation.
No proposal was persisted or retried. Ollama showed 24 GB, 100% GPU, MLX,
8192 context. Reported free memory went from 86% to 30% and swap used from
10,238.44 to 14,534.56 MiB. The original CLI omitted token and duration
metrics on rejection. A subsequent offline-tested change preserves those
metrics and asks for unique entries. Live success remains unverified.

## Day 9.1 — Live acceptance still open

Ran `.venv/bin/python -m scripts.plan smoke --live --persist --correct-once`
with warm qwen4:latest on MLX, 100% GPU, 24 GB loaded, 8192 context. The
previous generic duplicate message cannot identify the original field.
This run measured time around each client call. Durations below are seconds.

| Attempt | Wall | Load | Prompt eval | Output eval | Prompt tokens | Output tokens | Tokens/s | Rejection |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Initial | 4.126 | 0.00428 | 1.446 | 2.653 | 417 | 81 | 30.53 | duplicate.assumptions |
| Correction | 5.538 | 0.00060 | 1.054 | 4.478 | 438 | 148 | 33.05 | Operation or intent outside task scope |

Free memory reported by memory_pressure went from 33% to 32%. Swap used
went from 13,484.88 to 13,468.88 MiB. Neither response passed. Only the
synthetic pending task and creation history were added. The original mocked
proposal remained the sole plan. Restarting Compose db preserved its CLI
review and all post-run table fingerprints. No live proposal was retrieved.

After both calls, split operation and intent diagnostics and narrow the
synthetic decoding schema to one assumption, risk and step with the task's
operation, compatible intents, path, verification and criterion. The earlier
combined check cannot distinguish which field failed. No third call was made.
The revised schema is offline-tested only. Recheck live before closing acceptance.
