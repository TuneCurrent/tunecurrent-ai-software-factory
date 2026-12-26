# Day 14 security evaluation

## Observed locally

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
approval states (6), decisions (8), plans (2) and proposals (2). Development
remains at 0005 with all 47 records unchanged. No database restart performed.

70 new offline tests cover permit file attacks, binding changes, snapshot
tampering, partial cleanup, launch denial, invalid runtime identity, cancellation,
quota failures, forged success and terminal tampering. Fourteen PostgreSQL
cases use a simulated adapter, including rollback, replay, concurrent requests,
concurrent finalization, stale revisions, revocation, cancellation, reconnect,
recovery and the uncertain cleanup interlock. The existing transfer tests cover
malformed responses, output floods and canaries. Simulated original results
were 0 passed and 5 failed. Simulated patched results were 5 passed and 0 failed.
Arithmetic expectations were checked independently. No proposal code ran.
A reserved SQL identifier was corrected during rehearsal. The immutability
test now names both FK-related tables so PostgreSQL reaches the denial trigger.

## Separate live authorization request — pending

Request at most two starts, one original and one patched, no retries. Each
requires its own expiring operator permit and job. Stop on unexpected results
or unverified cleanup. No approval is granted by this document.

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
  An authorized controlled database restart is a separate verification step.

No new live kernel, network, execution or crash recovery claim. The harness
shares a Python interpreter with two hash-pinned inputs. No assurance extends
to arbitrary source or compromised operators, daemons or kernels.
