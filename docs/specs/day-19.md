# Day 19 — Operator controls and acceptance

Read [Day 18](day-18.md), [ADR 0015](../adr/0015-idempotency-cancellation-and-retries.md)
and the [acceptance record](../security/day-19-results.md). Preserve the
local workflow key. Only local CLI processes can change workflow state.
Never use the standalone CLI to mutate distributed instances.

```sh
export DOCKER_CONTEXT=desktop-linux
make queue-up
make queue-check
# Two terminals, one command per terminal
make worker
# Operator terminal after authorization
make distributed-live
make outbox-publisher
.venv/bin/python -m scripts.workflow inspect "$WORKFLOW"
```

At each decision compare the exact workflow, checkpoint, pending interrupt,
revision, artifact and state digest. Pass the signed-by-CLI command input as
described in Day 18. Only during authorized pricing acceptance, start the
replacement worker with .venv/bin/python -m scripts.distributed worker
--crash-after-review "$WORKFLOW". Exit 87 occurs only after the review
transaction commits. Verify memory pressure before publishing evidence.
Wait for lease expiry and inspect the artifact, receipt, incomplete checkpoint
and inference reservation. Use the same event for verified recovery.

```sh
.venv/bin/python -m scripts.distributed redeliver --event "$EVENT"
make outbox-publisher
# Only for a requested cancellation with a fresh command UUID
.venv/bin/python -m scripts.distributed cancel --workflow "$WORKFLOW" --command "$COMMAND"
```

Shutdown with TERM to the specific idle worker processes, then make queue-stop.
The publisher is one-shot. Keep development PostgreSQL and its volume.
Run make reliability-test with both disposable services up. Stop both with
make queue-test-stop and make db-test-stop even on failure.

```sh
.venv/bin/uvicorn factory.api.main:app --host 127.0.0.1 --port 18119 --no-access-log
# Separate terminal
cd frontend && FACTORY_API_PORT=18119 node_modules/.bin/vite --host 127.0.0.1 --strictPort --port 15119 --bypass-lock
```

Open http://127.0.0.1:15119/workflows. The operations subresource returns
bounded worker, delivery, queue and reservation observations. Refresh to
update. Heartbeats are observations only. Missing broker data and waiter
counts are unavailable. Recovery never grants execution, merge or deployment.
