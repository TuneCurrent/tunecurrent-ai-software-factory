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

Combined live acceptance finished. Read security/day-19-results.md.
Workflow 81ab14dd-1d38-4f96-b864-b9aaf133e31d is completed_review_only.
Preserve all four reviews. Use the following read-only commands.

```sh
.venv/bin/python -m scripts.workflow inspect 81ab14dd-1d38-4f96-b864-b9aaf133e31d
.venv/bin/python -m scripts.review inspect 0b85ba7c-7160-564a-a731-2f367cb328da
```

Do not redeliver, resume or repeat generation. Acceptance workers stopped.
Human review is mandatory. The dashboard is read-only. Run make check,
the three isolated database and worker test targets, make frontend-check
and make frontend-build before future changes. Stop both disposable services.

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

Revision 0011 is applied. Preserve .factory/day20 and the two verified R2 objects.

0012 pins the metadata repository. Follow docs/specs/day-21.md for rotation.
