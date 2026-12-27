# Day 17 acceptance in progress

Read AGENTS.md, README, ADR 0013, specs/day-17.md and security/day-17-results.md.
Inspect status, diffs and origin. Base 4e43df2. Preserve all 52 original rows,
revision 0008, .factory/day17/pre.dump, previous backups, .factory/db.env,
.factory/workflow.key and the non-resumable Day 16 report. Do not reinitialize.
Use desktop-linux for database targets. Never change Colima or either kind cluster.
Do not rerun a live workflow to recover it. Read the current UUID with
.venv/bin/python -m scripts.workflow list and inspect the exact pending decision.
Require separate human acknowledgments before plan and patch progression.
Only the two existing Day 14 records may be supplied. No new permits or tests
in the sandbox. Verify memory before the single authorized Qwen4 review.
Use the opt-in post-commit fault, verify the stored artifact and incomplete
checkpoint, then recover after lease expiry. Inspect again after an authorized
restart of only the factory database. Finish Chrome checks, preservation,
documentation, regression checks, staged security review, publication and CI.
Do not claim completion until all have passed.

## Day 18 design handoff only

Use workflow_instances as registry. A queue message should carry only a
workflow ID, expected checkpoint and unique signed command reference.
Deduplicate using workflow_commands. Call store.owned before mutation.
Lease.update renews every five seconds. Fence each write with Lease.guard
or checkpoint.Saver. Durable.perform owns reservation and review reconciliation.
runner.run verifies signed history and current evidence. Acknowledge queue
delivery only after durable reconciliation. On worker loss wait for lease
expiry and acquire a new epoch. Never redeliver ambiguous inference as fresh
work. Limit queue depth and prefetch. The process-local Ollama gate cannot
coordinate workers. Establish distributed inference admission and fencing
before enabling concurrency. Preserve operator stops. No Redis or Celery yet.

## Preserved Day 17 workflow — leave paused

Do not resume 60d9f82a-20e9-4f85-94fa-c9bc1a7d47b4 even if the operator
acknowledges the absent plan. Compare inspect output with the exact plan
gate binding in security/day-17-results.md. Do not generate a plan. A separate
patch acknowledgment is required. No live inference has been attempted.

## Combined milestone supersedes standalone acceptance

Preserve the existing paused Day 17 workflow unchanged. Revision 0009 is
installed. Read specs/day-18.md and ADR 0014. Continue with reliability,
then start a new distributed workflow and require separate human decisions.
