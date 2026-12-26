# Day 14 security evaluation

## Initial offline and disposable verification

Day 13 baseline 69e67d2 passed 513 offline, 37 PostgreSQL and 23 frontend
tests. Read-only review verified the current live proposal. No inference.
Both new plans resolved with the original development data. Docker Desktop
remained the default. Dedicated Colima preflight verified the operator pin
and empty inventory before and after. Both kind node identities, database
container and volume, previous backups and credential file were unchanged.

Streamed a read-only PostgreSQL dump into the disposable test service,
checked restoration at 0005, upgraded the copy to 0006 and ran make db-check
there with no drift. Counts and ordered row fingerprints matched for jobs (6),
runs (1), events (9), source revisions (3), chunks (4), task revisions (6),
approval states (6), decisions (8), plans (2) and proposals (2). Development initially
remained at 0005 with all 47 records unchanged. No restart during rehearsal.

70 new offline tests cover permit file attacks, binding changes, snapshot
tampering, partial cleanup, launch denial, invalid runtime identity, cancellation,
quota failures, forged success and terminal tampering. Fourteen PostgreSQL
cases use a simulated adapter, including rollback, replay, concurrent requests,
concurrent finalization, stale revisions, revocation, cancellation, reconnect,
recovery and the uncertain cleanup interlock. The existing transfer tests cover
malformed responses, output floods and canaries. Simulated original results
were 0 passed and 5 failed. Simulated patched results were 5 passed and 0 failed.
Arithmetic expectations were checked independently. No proposal code ran in those tests.
A reserved SQL identifier was corrected during rehearsal. The immutability
test now names both FK-related tables so PostgreSQL reaches the denial trigger.

## Live acceptance on implementation c183c45

A fresh mode 0600 backup (41,857 bytes) restored successfully in disposable
storage. Revision 0006 passed there before the development upgrade. All ten
original table counts and ordered fingerprints matched before and after the
upgrade and after the controlled restart. Alembic reported no drift.

The operator authorized exactly two starts. Each used a separate owner-only
five-minute permit, verified through the CLI and spent at reservation. Both
post-run verification attempts were denied without starting another process.
The existing proposal review including the canonical diff matched Day 13.

| Input | Execution UUID | Passed / failed / skipped | Guest exit | CLI exit | Job seconds |
| --- | --- | --- | --- | --- | --- |
| Original | 4d38d9e2-9add-477c-b627-b0eb24f003d2 | 0 / 5 / 0 | 15 | 1 | 0.771204 |
| Patched | 2bfe600f-3722-40ac-bc07-0ebf257a6f51 | 5 / 0 / 0 | 10 | 0 | 0.542318 |

Both had verified kernel checks, 77 combined protocol bytes, no truncation,
timeout or OOM and confirmed removal. The dedicated inventory was empty
after each. Durations include preparation and cleanup. Resource limits below
are enforced ceilings. Peak resource usage is not collected.

Terminal evidence SHA-256, original then patched:

- 5df57e0ceb4d8ec744133a4989af38c9874370ed85a59c58a38226ad37063217
- 301ee9f4a58939ee54de96ec4ff7029a9b2f155f13e83bb3828a16d437d92b60

SHA-256 of the sanitized result object (sorted compact UTF-8 JSON), same order:

- c8961a5afc4e1a06f2c9e0a2a2bec435bc06ed114f21010f667599fbba7283fc
- d42f54b1043c562b0658edd84453c9ef0f874121cee665034eee07fb9525b0e0

The runner discards raw streams. These hashes cover sanitized evidence only.
The terminal guard and truncate guard were present. Independent CLI reviews
verified both digests, bindings and distinct permit references. Full canonical
review hashes matched after db-stop and db-up DB_START_EXISTING=1.

### Authorized scope, now exhausted

* Proposal 85d666e3-a782-472d-abda-01ce01331830
* Digest 5fbfeaf4277c144a9c158ee0fae4b194d0ea3c44a0559d7cf54f0858f2654f70
* example/pricing, pricing.py at c8632403bf6a1f9fd0d5f466a601f356b3f6c2a9
* Snapshot 31279086-62f6-480d-a3b0-12c6356d85d5
* Revision 7290aef7-c357-4419-aea3-360f244c707c
* Original binding 76fb010835561155aa61f45d9d28edb337a86decfba216f41cf0f8fda3fd3da5
* Patched binding 56cec923d88e01d5189c567bde90d04327000e84940bda040a74f103f8001878
* pricing-v1 under bounded-v1, harness 622d7cebc1d43b54143ac51500f1a3b9445970e4995f6c2ddc22b8eafd07149a
* Cases (10,3)→30, (7,4)→28, (0,5)→0, (9,0)→0 and (5,1)→5.
* ADR 0007 pinned ARM64 Python on dedicated Colima only. Per run 10 seconds
  attached runtime, 0.5 CPU, 128 MiB RAM, zero swap, 16 processes, 128 open
  files, 4 MiB scratch, 1024 input bytes, 4096 combined output bytes.
  No network, installs, host mounts, credentials, added capabilities or artifacts.
* Require verified kernel checks, unchanged proposal and source, independently
  reviewed persisted results, exact container removal and empty inventory.


This demonstrates only the pinned pricing inputs. The harness shares their
interpreter. No general correctness, hostile-code containment or crash recovery
claim follows. The trusted operator, daemon, host and kernel remain assumptions.
