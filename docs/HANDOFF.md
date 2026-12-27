# Combined Days 17–19

Read AGENTS.md, README, ADRs 0013–0015, specs and security results for
Days 17–19. Inspect status, history, origin and CI before changes. Preserve
all baseline records, the historical report and paused Day 17 workflow
60d9f82a-20e9-4f85-94fa-c9bc1a7d47b4. Never resume that workflow for this
acceptance. Keep .factory/db.env, workflow.key, redis.conf and protected
archives including .factory/combined/pre.dump and 0009.dump. Development is
at 0010. Use DOCKER_CONTEXT=desktop-linux for database and Redis. Preserve
the named volume, Colima pin and both kind clusters. No additional permits
or sandbox executions. No new model downloads.

Follow security/day-19-results.md for the distributed UUID and current gate.
Inspect again before processing a decision. Never infer a decision from
implementation permission. Use separate plan and patch decisions and the
two original Day 14 controls. Verify memory before publishing the sole
authorized local review. Confirm the target worker exited with 87, inspect
the operation and artifact, wait for lease expiry, then explicitly reconcile
the same event. Never repeat generation. Verify duplicate delivery and
controlled service restarts. Finish final Chrome checks, preservation,
documentation, staged scan and CI against the exact published SHA.

## Future Day 20 — Cloudflare R2 only

Start from the committed workflow operation, immutable artifact ID and
canonical digest. Add a separately authorized, least-privilege R2 client
scoped to the allowed prefix. Define a redacted, versioned byte representation
and content-addressed keys. Reserve upload identity and intent transactionally.
Workers must acquire ownership, recheck cancellation and fence metadata
writes. Use conditional creation and verify the stored object size and digest
before finalizing the PostgreSQL reference. Reconcile uncertain upload results
by reading object metadata and content before any bounded retry. Cancellation
must preserve committed evidence. Inventory orphaned objects against committed
references, define retention and obtain deletion approval separately. Never
expose private source, raw prompts or credentials. No storage work has begun.
