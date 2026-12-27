# Day 16 — Local LangGraph orchestration

Python 3.12 uses langgraph==1.3.6. Run make setup on a fresh environment.
The trusted CLI owns one event loop, StateGraph and InMemorySaver. The API
serves only an explicitly labeled export and cannot resume a workflow.

```mermaid
flowchart TD
    START --> validate_task --> resolve_plan
    resolve_plan -->|existing, fresh or explicitly absent| await_plan_review
    await_plan_review -->|operator continues| resolve_patch
    resolve_patch --> await_patch_review
    await_patch_review -->|operator continues| await_test_evidence
    await_test_evidence -->|missing, bounded| await_test_evidence
    await_test_evidence -->|supplied pair| verify_test_evidence
    verify_test_evidence --> resolve_review --> finalize_advisory_review
    finalize_advisory_review -->|completed_review_only| END
    validate_task -->|stale or rejected| END
    verify_test_evidence -->|unknown cleanup, investigate| END
    resolve_review -->|cancelled, timeout or failed| END
    await_plan_review -->|stop| END
    await_patch_review -->|stop| END
    await_test_evidence -->|stop or exhausted| END
```

## Operator procedure

Run from the project root. Use make workflow-demo for a synthetic fresh
path with deterministic stage responses, no database or model. It prompts
at each gate. EOF ends the demo and discards its checkpoint. Use make
workflow-live only for separately authorized live acceptance. It selects
the exact existing pricing revision and proposal, verifies the temporary
synthetic grant and uses persisted evidence. No compatible plan is present
on that revision. No unrelated plan can stand in for it. The CLI does not
offer fresh production generation. Injectable Factory supports the fresh
planning and patch path for an explicitly scoped synthetic task.

1. Inspect the current workflow, revision, stage and interrupt. Enter
   `continue` only after the operator decides to proceed, or `stop`.
2. At the separate patch gate inspect the selected proposal. Use
   `.venv/bin/python -m scripts.patch review 85d666e3-a782-472d-abda-01ce01331830 --synthetic`
   in another terminal. Enter a separate decision in the original CLI.
3. At the evidence gate explicitly supply the original UUID followed by
   the patched UUID using `supply ORIGINAL_UUID PATCHED_UUID`. Both must
   already exist. Use the Day 14 read-only review commands to verify them.
   No test request, process dispatch or permit action is available.
4. The review node uses the existing local client and independently reads
   back the persisted output. Inspect the resulting UUID with scripts.review.
   For explicit reuse run `.venv/bin/python -m scripts.workflow live --reuse-review UUID DIGEST`.
   This is a new workflow with all three gates. Never replay an ambiguous
   write without checking the artifact first.

Fresh patch generation uses a new proposal ID. Existing results cannot
follow it. Missing evidence re-interrupts for explicit input up to three
submissions, then stops without progressing. Live review eligibility remains
restricted to the witnessed Day 14 pair. Any future fresh live pair needs
separate authorization and provenance support. No automatic retry or repair.

## State and lifetime

The caller supplies a strict Input with workflow UUID, revision identity,
job, repository, commit, mode and optional selected references. Production
validates against PostgreSQL and the operator grant. The graph owns status,
stage, clock, bounded outcome history and sanitized errors. Stage adapters
return verified UUIDs, SHA-256 digests and advisory enum only. Denial flags
are constants. The single sequential channel replaces validated versioned
JSON. A keyed history retains at most one entry per node, nine total.
Stable UUIDv5 operations bind workflow, revision, digest, schema and node.
Interrupted nodes perform no writes before interrupt. The registry validates
the exact interrupt ID, gate, state hash and submitted action before a
targeted Command resume. Each resumed stage checks freshness again.

At most 16 entries per registry. Duplicate starts and overlapping resumes
are rejected. Explicit release deletes a non-paused thread. No eviction.
The recursion limit is 16. No lock spans model inference. The existing
process-wide inference gate is not distributed. LangSmith tracing is disabled
during invocation. Losing the CLI loses pending interrupts and checkpoints.
The report is neither an authority nor a checkpoint. Immutable artifacts
survive separately. See ADR 0012 and the Day 16 security results.

## Dashboard

Start these in separate terminals from the project root:

```sh
.venv/bin/uvicorn factory.api.main:app --host 127.0.0.1 --port 18116 --no-access-log
cd frontend && FACTORY_API_PORT=18116 node_modules/.bin/vite --host 127.0.0.1 --strictPort --port 15116 --bypass-lock
```

Open http://127.0.0.1:15116/workflows. Refresh to read the latest CLI
export. GET /api/workflows/report is loopback-only and no-store. It reads
a bounded private file, validates stage IDs and rechecks database bindings.
It returns null if no file exists. It cannot determine whether the CLI is
still running. No workflow mutation endpoint exists.

See [live results and preservation checks](../security/day-16-results.md).
