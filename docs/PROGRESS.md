# Progress

2026-12-25 · Day 1 complete locally on arm64 macOS, Python 3.12.16.
Setup passed. Ruff lint and format passed, strict mypy checked 14 files and
7 tests passed. Docker built the image. The factory kind rollout succeeded,
all six resources passed strict server dry-run and both Service probes returned
HTTP 200. GitHub Actions is configured. Check GitHub for remote run status.

Dependencies use version ranges without a lockfile. The dev image uses a
mutable local tag. No external integrations or sandbox are operational.

2026-12-25 · Day 2 complete. Day 1 CI succeeded. Native qwen4:latest returned
the expected answer in 18.519 s cold on GPU. Factory pod metadata access
succeeded without widening the listener. Temporary pod deleted. Host check
and all 14 offline tests passed. See [Day 2](specs/day-02.md).

2026-12-25 · Day 3 complete offline. Typed HTTPX generation, shared process
gate, bounded settings and manual smoke target added. 49 tests passed.
Skipped live generation due to swap usage. See [Day 3](specs/day-03.md).

2026-12-25 · Day 4 dashboard shell complete. Seven demo routes, local themes,
responsive navigation, filters and a separate Node CI job added. Nine frontend
tests and 49 Python tests passed locally. Production build and Chrome preview
verified. See [Day 4](specs/day-04.md). Live status is deferred to Day 5.

2026-12-25 · Day 5 complete. Local API health, readiness and exact model
inventory are live on Overview and Settings. The demo job data remains
isolated. 64 Python and 23 frontend tests passed, along with the Vite build.
See [Day 5](specs/day-05.md) for the local port override and observations.

2026-12-25 · Day 6 persistence verified on PostgreSQL 17.12. Revision 0001,
seven management routes, transactional lifecycle history and isolated Compose
integration tests added. API and DB restarts preserved a completed verification
job. A backup restored into test storage. See [Day 6](specs/day-06.md).
The dashboard remains on demo jobs. No model or cluster work was performed.

2026-12-25 · Day 7 verified on the original development volume. PostgreSQL
17.12, pgvector 0.8.2 and Alembic 0002 retained Day 6 history. Four synthetic
vectors survived restart and replay. Local embedding HTTP behavior was tested
with mocks only. See [Day 7](specs/day-07.md).

2026-12-25 · Day 8 complete. Verified migration 0003 with matching fingerprints
on all five pre-existing tables. Local development decisions survived API and
database restarts. No authenticated approval or execution exists. The dashboard
retains demo jobs. See [Day 8](specs/day-08.md).

## Day 9 — Local planner

Added manual generation and review, independent scope and dependency checks
and Alembic 0004. All 283 local tests passed across three suites. The original
volume retained every prior row and a mocked proposal survived a restart.
[Verification details](specs/day-09.md) distinguish this fixture from live inference.

One authorized cold Qwen4 smoke completed generation in 24.57 s including
CLI overhead. Duplicate validation blocked persistence. Added rejection
metrics and a uniqueness instruction. Updated make check passed 245 offline
tests. No second live call was made.

## Day 9.1 — Earlier rejected attempts

Two warm calls failed independent validation (duplicate assumptions, then
operation/intent scope). No live proposal was saved. Added opt-in synthetic
persistence, a single opt-in correction and tighter synthetic schema constraints.
make check passed 247 offline tests, make db-test passed 16 and make db-check
found no drift. Frontend checks passed 23 tests and the production build.
See [measurements](specs/day-09.md#day-91--live-acceptance-still-open).

## Day 9 closure and Day 10

Confirmed the operator's later live synthetic proposal survived an independent
factory db restart. [Day 9 evidence](specs/day-09.md) covers one step only.
Day 10 added deny-by-default policy, raw Git verification and private exact-file
snapshots. The demo passed. Ruff and strict mypy passed, 281 offline tests,
17 PostgreSQL cases and 23 frontend tests passed. Production frontend build
succeeded. Alembic remains 0004 with no drift. No real repository is enabled.

## Day 11 — Implementation local, live containment blocked

The pinned capability probe verified CPU, memory, swap, pids, seccomp,
no-new-privileges and effective capability settings. UID/GID maps were
identity mappings inside Docker Desktop. Both opt-in targets refused to
start fixtures. No engine changes. [Results and remaining tests](specs/day-11.md).
338 offline, 17 database and 23 frontend tests passed. Build and drift checks
passed. Publishing requires explicit operator authorization.

## Day 11.1 — Dedicated runtime verified locally

Colima factory-sandbox resolved the identity-map blocker. All eight fixtures
and repeated scratch checks passed in both targets across an independent
restart. No containers remained. Original services, backups and credentials
matched the baseline. The 389 regression tests passed, plus one opt-in live
suite. See [effective controls](specs/day-11.md) and [setup](adr/0007-execution-sandbox.md).
Day 12 begins with synthetic adversarial tests. Generated execution stays disabled.

## Day 12 — Adversarial evaluation completed locally

85 new cases passed, including 61 denials, 15 detected failures and nine
positive controls. Three synthetic canary cases had zero observed exact leaks.
428 offline, 23 PostgreSQL and 23 frontend tests passed. Both live targets
passed with all 18 containers removed. No pin rotation, migration or new
execution authority. [Evidence and remaining risks](security/day-12-results.md).
Published 04cf155. Both jobs passed in GitHub Actions run 52010380575.

## Day 13 — Review-only patches

[Live evidence](specs/day-13.md) includes a cold Qwen4 correction, independent
validation, immutable persistence and identical review after restart. Revision
0005 preserved previous data. 513 offline, 37 PostgreSQL and 23 frontend
tests passed. No generated code ran. Day 14 requires separate test authority.

## Day 14 — Live pricing controls verified

583 offline Python, 51 PostgreSQL and 23 frontend tests passed (657 total).
Ruff, strict mypy, repository demo and frontend build passed. Revision 0006
was rehearsed and applied with all 47 prior records preserved. The original
failed five tests and the patch passed five. Both terminal reviews matched
after restart. The dedicated engine was empty after each run.
See [evidence](security/day-14-results.md).

## Day 15 — Live review and dashboard

One local Qwen4 review persisted at 0007 and matched after restart. The
model reported zero findings within the synthetic pricing scope. Both
previous controls were reviewed without rerunning them. 721 tests passed.
See [measured results](security/day-15-results.md).

## Day 16 — Local orchestration

786 regressions passed. The live pricing graph resumed through three
interrupts, verified existing evidence and persisted one Qwen4 advisory
review. No additional execution occurred. See [results](security/day-16-results.md).

## Day 17 — Durable checkpoints

Installed the asynchronous PostgreSQL saver, rehearsed and applied 0008,
and added fenced local recovery and a read-only timeline. See
[verified results](security/day-17-results.md).

## Day 18 — Distributed delivery

Verified the [Redis and Celery path](security/day-18-results.md) using
mock inference. The live run used the same delivery path.

## Day 19 — Recovery verified

861 regressions passed. The [live workflow](security/day-19-results.md)
recovered one committed Qwen4 review after an actual worker exit. Duplicate
delivery and service restarts preserved the completed checkpoint and exactly
one recorded inference. Human review remains mandatory.

Day 20 storage acceptance is recorded in docs/security/day-20-results.md.

Day 21 read acceptance passed. See docs/security/day-21-results.md.

Day 22 local signed ingestion, worker processing, service restarts and
dashboard checks passed. See security/day-22-results.md for 907 checks,
pending external acceptance and fault testing. Day 23 remains unstarted.

Day 22 recovery follow-up passed make check (734 offline) and all eight
distributed cases. Five new cases bring the suite to 912 unique tests.
GitHub-originated acceptance remains outstanding.

Day 22 intake now uses outbound polling per ADR 0019. This supersedes the
pending callback requirement. Live reads and isolated change detection passed.

Day 23 started with read-only publication preflight, draft rendering and
offline reconciliation. Real pricing evidence correctly failed repository
matching. make check passed with 746 offline tests including 11 new cases.
No remote write, publication credential, migration or generated change.

Day 23 positive draft tests now target TuneCurrent/tunecurrent-ai-music-feedback.
Live GETs verified ID 1501431853 and main 4a21b24bd90325d6456c9571d9a11a7d0e23a968.
make check passed 748 offline tests. The overlapping targeted suite passed
16 tests including disposable PostgreSQL. No target source or writes involved.

Day 23 music validation at 4a21b24 reproduced two failures in eight cases.
The formatted proposal passed all eight. Both initial and formatted runs
cleaned up their sandbox containers. git apply --check --whitespace=error
passed against the clean target. Factory make check passed 751 offline tests.

Day 23 pinned pytest control reproduced both new failures and passed all
12 module cases on the proposed fix. Direct controls passed 8/8. Factory
make check passed 753 offline tests with 122 skipped. Dedicated sandbox
empty after verification. Music checkout unchanged.

Day 23 operator-only music publication implementation is local. See ADR 0020,
specs/day-23.md and security/day-23-results.md. The patched default music
suite passed 58 with 24 skips. Factory checks passed 763 offline Python,
100 database, eight distributed, 14 reliability and 59 frontend cases.
Ruff, strict mypy and the frontend build passed. No live publication or push.

Development is at 0014 with the reviewed R2 reference verified. Day 23
publication supports explicit existing-PAT selection. See security/day-23-results.md.
Confirm actual draft creation on GitHub independently of factory CI.

Day 23 live acceptance complete. Draft PR 1 verified open and unmerged.
Migration, R2 and recovery evidence are in security/day-23-results.md.
No merge or deployment. Day 24 has not started.

## Day 24

Schema 0015 applied. PR 1 already merged externally. Do not retry. See [gate evidence](security/day-24-results.md). Music staging requires a separate decision.

## Day 25

Factory running in kind. Synthetic rollback verified. Leave rollout-demo running. See [operations](specs/day-25.md) and [results](security/day-25-results.md).

## Day 26 · 2026-12-29

All five application roles, four monitoring pods and the synthetic staging
workload verified. Live Qwen4 and distributed trace succeeded. See
[results](security/day-26-results.md) for 988 checks and limitations.
Keep the external merge distinct from operator authorization.

## Day 27

0016 applied. Read [timeline results](security/day-27-results.md). Preserve the two historical runs. Next use synthetic evaluation fixtures only.

## Day 28

Three live cases consumed. Planning failed acceptance. Reuse measurements. See [results](security/day-28-results.md).

## Day 29

Benchmark complete. Do not repeat inference. Next verify disposable recovery. See [results](security/day-29-results.md).

## Day 30

Local scoped acceptance passed with 1066 unique tests. Live planning mismatch remains blocking. See [assessment](ACCEPTANCE.md) and [verification](security/day-30-results.md). No production or music release.

## Post-roadmap evaluation follow-up

Pricing v2 passed 112 offline cases. Ruff, strict mypy and 938 offline
tests passed, 128 skipped. Live planning remains unverified for v2.

## Day 31 live verification

The v2 planning-only case passed 1/1. PostgreSQL readback confirmed both
versions and the completed reservation. Offline evaluation passed 112/112
and make check passed 938 tests with 128 skipped. See [results](EVALUATIONS.md).
