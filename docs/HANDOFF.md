# Combined Days 17–22

Read AGENTS.md, README, ADRs 0013–0015, specs and security results for
Days 17–19. Inspect status, history, origin and CI before changes. Preserve
all baseline records, the historical report and paused Day 17 workflow
60d9f82a-20e9-4f85-94fa-c9bc1a7d47b4. Never resume that workflow for this
acceptance. Keep .factory/db.env, workflow.key, redis.conf and protected
archives including .factory/combined/pre.dump and 0009.dump. Development is
now at 0013. Use DOCKER_CONTEXT=desktop-linux for database and Redis. Preserve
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

## Current boundary

Read specs, security results and ADRs for Days 20–22. Preserve .factory/day20,
the three backups, two objects, three references, pinned metadata account
and candidate 4cc96cec-ff1e-4280-8e18-b59c7cef8605. The candidate is synthetic.
Keep the read-only credential separate. Follow day-21 for rotation. Use
ADR 0019 and the revised day-22 spec for outbound polling.

## Day 23 in progress

Before any publication, revalidate immutable patch
85d666e3-a782-472d-abda-01ce01331830, base SHA, current task revision,
verified test evidence, advisory review and R2 reference against the same
approved repository. The pricing fixture and music metadata repository are
different and must never be joined for publication. Verify ownership epoch
and cancellation at every durable write. Obtain separate approval for each
publication and a separate selected-repository PAT with Contents and Pull
requests write. Keep ingestion read-only. Reserve an idempotent publication
operation keyed by repository ID, base, revision and patch digest. Derive a
unique branch and draft marker from its UUID. After uncertain writes inspect
the remote ref, expected commit tree and draft head/base/marker before retry.
Stop for investigation on divergence. Never force, merge or deploy.

## Day 22 recovery follow-up

Use matching maintenance publisher and worker versions per specs/day-22.md.
Claim fencing and five recovery cases passed. The inbound receiver has been retired.
Two live one-shot polls returned no new observations. The watcher is opt-in.
Use make github-watch and the maintenance worker for continuous operation.
Do not configure a callback. See specs/day-23.md for the read-only preflight and remaining work.

Use make draft-check for the current music repository rehearsal. Keep the
pricing workflow as a rejection case only. For real evidence obtain an
explicit source grant with exact paths and commit, a repository-specific
test definition and a reviewed patch against that same commit. See day-23.

Day 23 local control now exists. Use only the formatted private patch
.factory/day23/6edb837c2dc68db4b5986ec43ed4f3c719be58889fd7cb348b905814b8c7e04d.patch
with harness SHA-256 2c920a7fa541c31c4d6274ec823c7945eb967a2439c6442c6fc6dcb616eddb1b.
The earlier formatting iteration is obsolete. The target checkout is unchanged.
See specs/day-23.md. Keep these controls separate from pricing and simulated
evidence. Before publication obtain a matching durable task, review and
artifact binding, fresh base check, and explicit branch and PR authorization.

Local paired pytest receipt in .factory/day23
00a31337f92e9db74c5104426eeb7d54b29798b85e7b646e33c382ca2cad22fa.json.
Only the validator module ran with fixed settings. Do not use this unsigned
report as a publication grant or as full application test evidence.
