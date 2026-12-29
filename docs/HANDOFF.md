# Day 30 operator handoff

Read AGENTS.md, [acceptance](ACCEPTANCE.md), [operations](OPERATIONS.md)
and the security results for Days 27–30. Current revision 0016. Keep the
protected .factory/day27/0015.dump and sent markers. No further inference,
historical workflow progression, permits, repository publication or real
release is authorized. Do not repeat the already-merged PR 1 operation.
Preserve rollout-demo, the paused workflow and unrelated file 0.
The temporary acceptance-30 deployment has zero replicas. Both disposable
compose test services are stopped. Use make readiness-report for local checks.
Reopen loopback forwards as needed. Verify both CI jobs against origin/main.
The outstanding planning acceptance mismatch is recorded as failed in R2.
Follow-up requires new scope. Earlier entries are historical.

## Historical handoff · Days 24–26

Read the three specs and security results first. The authoritative state is
0015 and the workloads remain running. The older Day 23 draft status below
is historical. PR 1 was merged externally. Never replay its publication or
approve it retrospectively. No music build, staging release or rollback is
authorized. Preserve .factory/release.key, workflow.key, day24 manifests and
backups, day26 evidence, other credentials and the unrelated untracked file 0.

Run make factory-k8s-status, make factory-kind-test and make staging-verify.
Check the five Prometheus targets and use the loopback commands in
[operations](specs/day-26.md). Do not repeat inference. Recheck memory before
any future separately authorized load. No migration or cluster recreation.
The next planned work, only on request, is the Day 27 read-only run timeline
and failure alerts. Start from workflow_events, workflow_failures and release
operations, correlate operation UUIDs and show stale observations explicitly.
Keep decisions on the trusted host. Verify CI against the final pushed SHA.

# Combined Days 17–22

Read AGENTS.md, README, ADRs 0013–0015, specs and security results for
Days 17–19. Inspect status, history, origin and CI before changes. Preserve
all baseline records, the historical report and paused Day 17 workflow
60d9f82a-20e9-4f85-94fa-c9bc1a7d47b4. Never resume that workflow for this
acceptance. Keep .factory/db.env, workflow.key, redis.conf and protected
archives including .factory/combined/pre.dump and 0009.dump. Development is
now at 0015. Use DOCKER_CONTEXT=desktop-linux for database and Redis. Preserve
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

Historical denial control only. Never publish pricing patch
85d666e3-a782-472d-abda-01ce01331830, base SHA, current task revision,
verified test evidence, advisory review and R2 reference against the same
approved repository. The pricing fixture and music metadata repository are
different and must never be joined for publication. Verify ownership epoch
and cancellation at every durable write. Obtain separate approval for each
publication and a selected-repository PAT with Contents and Pull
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

## Day 23 music publication handoff

Read ADR 0020, specs/day-23.md and security/day-23-results.md. Preserve
.factory/day23 including 0013.dump, the 6edb837c patch, the 00a31337
receipt, application.py, the isolated index and review.json. The music
checkout and its main branch remain unchanged. No pricing records or webhook
candidates are involved. The reviewed operation is
59353c87-b2f2-5674-b6d8-7a4638b127f4. Run .venv/bin/python -m scripts.publish
inspect to verify inputs. The CLI is restricted to the exact music revision.

Day 23 migration and R2 export completed. Backup .factory/day23/live/0013.dump.
Do not export again. The operator opted into --use-existing-pat for the
reviewed draft. Never substitute the developer push identity. Inspect
draft_publications and read back GitHub before taking any recovery action.
Use only the exact reviewed binding. Stop on permission denial or divergence.
Never merge or deploy. Check Actions against the factory push.

Day 23 complete. Do not repeat export, publication or recovery. Operation
59353c87-b2f2-5674-b6d8-7a4638b127f4 completed at epoch 4. Human review
remains pending on TuneCurrent/tunecurrent-ai-music-feedback PR 1.
See security/day-23-results.md. Neither merge nor deployment is authorized.

## Day 24

Schema 0015 applied. PR 1 already merged externally. Do not retry. See [gate evidence](security/day-24-results.md). Music staging requires a separate decision.

## Day 25

Factory running in kind. Synthetic rollback verified. Leave rollout-demo running. See [operations](specs/day-25.md) and [results](security/day-25-results.md).

## Day 27

0016 applied. Read [timeline results](security/day-27-results.md). Preserve the two historical runs. Next use synthetic evaluation fixtures only.

## Day 28

Three live cases consumed. Planning failed acceptance. Reuse measurements. See [results](security/day-28-results.md).

## Day 29

Benchmark complete. Do not repeat inference. Next verify disposable recovery. See [results](security/day-29-results.md).

## Latest local evaluation follow-up

See [pricing v2](EVALUATIONS.md). Keep the failed v1 report, R2 reference
and existing sent markers. No live call or deployment was made. A future
authorized planning-only check needs its own bounded run identity and
resource preflight. Do not clear prior markers or replay the batch.

## Day 31 verification

The separately authorized planning-only check passed once. See
[evidence](EVALUATIONS.md). Preserve .factory/day31/sent-plan, both reports
and the original sent markers. The one-call authorization is spent.
No further generation or release decision is implied.
