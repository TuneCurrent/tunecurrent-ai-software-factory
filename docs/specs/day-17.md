# Day 17 — Durable pricing workflow

Read [ADR 0013](../adr/0013-durable-checkpoints-and-recovery.md) and
[acceptance results](../security/day-17-results.md) before operating.
Preserve the pre-migration archive, credentials, key and historical report.
Run make setup on a fresh checkout. Use make db-migrate only after an approved
backup, verified restore and migration rehearsal. Initialize the operator
key once with .venv/bin/python -m scripts.workflow init. Never replace a key
used for existing commands.

From repository root use the following commands. Start creates a new workflow.
Never start another to resume an existing one.

```sh
wf() { .venv/bin/python -m scripts.workflow "$@"; }
wf list
wf inspect "$WORKFLOW"
wf recover "$WORKFLOW"
```

make workflow-recovery-live starts the fixed synthetic pricing workflow.
Inspect reads the database without acquiring a lease. Recover takes a new
epoch and rechecks the checkpoint. It cannot make a fresh human decision.
For each explicit acknowledgment use the exact inspected values and a new
command UUID. Use cancel in place of resume for an explicit stop.

```sh
wf resume "$WORKFLOW" --command "$COMMAND" --checkpoint "$CHECKPOINT" \
  --gate "$GATE" --digest "$STATE_DIGEST" --interrupt "$INTERRUPT"
```

Only at the third gate append --supply ORIGINAL_UUID PATCHED_UUID. This
requests one review. Only during authorized synthetic acceptance also append
--crash-after-review to exit with code 87 after the immutable commit. Check
memory first. After a crash inspect, wait for expiry, then recover once.
Never resubmit after ambiguous generation. No test execution is requested.
Read the final review with .venv/bin/python -m scripts.review inspect UUID.

Run make workflow-demo for the in-memory simulation. With the disposable
db-test service up, make workflow-recovery-test and workflow-checkpoint-demo
use isolated databases and mocked inference. Stop db-test in a shell trap.

```sh
.venv/bin/uvicorn factory.api.main:app --host 127.0.0.1 --port 18117 --no-access-log
# Separate terminal
cd frontend && FACTORY_API_PORT=18117 node_modules/.bin/vite --host 127.0.0.1 --strictPort --port 15117 --bypass-lock
```

Open http://127.0.0.1:15117/workflows. Refresh for a new reading.
GET /api/workflows provides bounded limit and offset. The UUID detail
includes lease, timeline, receipts and checkpoint summary. A summary can
lag the latest checkpoint after interruption. The historical report never
authorizes recovery. No HTTP mutation endpoints exist for workflows.
