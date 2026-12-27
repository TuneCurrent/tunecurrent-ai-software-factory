# Day 15 — Advisory reviews and evidence dashboard

## Run locally

Use the existing credentials and migrated development database on 127.0.0.1:55436.
Run these commands from the repository root in separate terminals.

```sh
.venv/bin/uvicorn factory.api.main:app --host 127.0.0.1 --port 18115 --no-access-log
```

```sh
cd frontend && FACTORY_API_PORT=18115 node_modules/.bin/vite --host 127.0.0.1 --strictPort --port 15115 --bypass-lock
```

Open http://127.0.0.1:15115/reviews or
http://127.0.0.1:15115/reviews/5332faed-04d3-4450-8e50-ec2db4cae07e.
The extra Vite process uses a separate port to leave an existing session alone.
Keep both servers loopback only. No public ingress or CORS expansion.

```sh
.venv/bin/python -m scripts.review inspect 5332faed-04d3-4450-8e50-ec2db4cae07e
```

Inspect is read-only. The following generation commands create new records.
Use only when another review is intended and local inference is authorized.

```sh
make review-demo
make review-live
.venv/bin/python -m scripts.review generate --proposal-id "$PROPOSAL" --review-id "$NEW_UUID"
```

The Make targets call scripts.review smoke with --persist and either --mock
or --live. Both reuse the existing pricing proposal. Neither issues permits
or starts tests. No automatic retry, inference on startup or live CI dependency.

## Read model

The database supplies the canonical task, proposal, optional plan and bounded
jobs. Verify current revision, specification digest, synthetic grant and commit,
rebuild original bytes and deterministic diff, check file hashes and syntax,
verify each terminal record and bind its pricing plan to the exact proposal.
Plan identity and content digest are included when available. This pricing
task has no corresponding implementation plan. Capture at most eight terminal
controls. The manifest contains observed outcomes, cleanup, durations and
resource limits. Missing controls stay missing. New evidence marks history stale.
Only the two witnessed Day 14 checksums qualify as live. Mock proposal fixtures
are labeled simulated and unknown provenance is excluded from live inference.

Ollama receives bounded untrusted data and a closed JSON schema. Use one
request, temperature zero, 8192 context, at most 1536 output tokens (512
locally), 12 KiB evidence ceiling and a conservative template allowance.
Apply the task's 4096-byte draft limit. Reject duplicate keys, unknown
fields, invalid references and duplicate topics. A topic is the stable finding
ID within a review. The catalog supplies title, explanation and suggested
action. The model chooses topics, severity, category, path, line, reference,
summary, assessment, three criterion ratings, test support and limitation.
At most eight entries and six distinct topics are possible. Only pricing.py
lines 1–2 and the supplied diff or verified live control aliases are eligible.
A supported test opinion requires both controls. References establish existence,
not the truth of the model's reasoning. Catalog choices cannot express novel
findings. Human judgment is required even when all patched checks pass.

## Read-only HTTP contract

* GET /api/reviews?limit=10&offset=0 returns summaries (limit 1–20).
* GET /api/reviews/{review_id} returns verified facts, advisory opinion,
  resolved descriptions, generation metadata, integrity hashes and freshness.
* GET /api/patches/{proposal_id}/review-summary and /test-evidence under
  the same proposal prefix return facts and latest review ID (nullable).
* GET /api/patches/{proposal_id}/diff explicitly requests current verified
  source excerpts and digest. No other response contains the canonical diff.

Loopback host and peer checks, cross-site denial and no-store apply.
Missing records return 404, integrity errors 409, unavailable current diff
412, invalid parameters 422 and unavailable database 503. Stale or unverified
history is labeled and has no diff button. Controls may be empty. Reviews
are separate from the demo jobs. React renders text, strips control characters,
caps response bytes at 96 KiB, displays at most 500 diff lines per file and
aborts obsolete requests. No raw stream, permit, markdown renderer, persistent
diff cache or state-changing action is exposed.

See [ADR 0011](../adr/0011-review-evidence-and-dashboard.md) and
[verification results](../security/day-15-results.md).
