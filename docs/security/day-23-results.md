# Day 23 local acceptance

Pinned TuneCurrent/tunecurrent-ai-music-feedback ID 1501431853. Read-only
GitHub verification matched main 4a21b24bd90325d6456c9571d9a11a7d0e23a968.
Reviewed patch 6edb837c2dc68db4b5986ec43ed4f3c719be58889fd7cb348b905814b8c7e04d.
A private temporary Git index and object directory yielded the two-file
tree bb4d4aa63d168152d391d24912f7875223455fab. The target checkout was unchanged.
Expected commit 078f03bae3d43bb4bbced6b4ba38e3b7ab84ba8f has been verified
against git hash-object locally. It was subsequently published on the draft branch.

The targeted module ran 10/12 before and 12/12 after. The separate default
application suite passed 58 with 24 skipped, no failures or errors. These
counts overlap. A disposable dependency image built offline from locked
Linux ARM64 wheels and the pinned Python base ran on the dedicated Colima
daemon without networking, host mounts or secrets. Only pinned app and test
files plus two structure-check manifests entered scratch. No live integration
flags were enabled. FFmpeg-dependent tests and external storage behavior
remain outside acceptance. The local harness is .factory/day23/application.py.
The advisory review recommends checking exact Content-Type round trips
before merge. No model-generated or pricing workflow evidence was substituted.

Fresh and restored 0014 migration rehearsals passed with 35 original table
fingerprints preserved. Protected backup .factory/day23/0013.dump.
Mock transport coverage includes lost responses at all four publication
stages, conflict and cancellation. Disposable PostgreSQL checked R2-linked
reservation, duplicate denial, expired owner rejection and cancellation.
Live results follow below.

Factory regression totals after separating overlapping tests were 763
offline Python, 100 PostgreSQL, eight distributed, 14 reliability and 59
frontend. The rehearsal itself did not change development. The temporary dependency
image was removed and the pinned sandbox preflight still passes. The local
application harness needs the dependency image rebuilt before a rerun.
The owner-only review.json records the proposed draft and inspected binding.

## Live migration and R2 acceptance

Applied 0014 after a fresh backup. All 35 original table fingerprints matched.
Verified the 252-byte conditional R2 creation by read-back and inventory.
Object SHA-256 acd98d869099d2baa24e35804eb0787f5de46cbb5a5c312e70b82adb4c55d7aa.
Reference 0f1e3713-542c-5074-9b19-78567ae13de7. The first publication attempt
stopped at tree creation. Independent GET checks found no expected tree,
commit, ref or PR. No automatic permission changes. Added explicit credential
selection and sanitized status diagnostics. Local make check passed 766 tests.

## Final live result

The initial non-recursive lookup of an unreferenced tree returned 404.
The recursive lookup returned the intended tree and both exact blob IDs.
The publisher now rejects truncated trees and unexpected file hashes.
With explicit PAT reuse, claim 4 of operation
59353c87-b2f2-5674-b6d8-7a4638b127f4 reconciled the tree and completed
[Draft PR 1](https://github.com/TuneCurrent/tunecurrent-ai-music-feedback/pull/1).
Verified head 078f03bae3d43bb4bbced6b4ba38e3b7ab84ba8f against the reviewed
base. Independent GETs confirmed one open unmerged draft, two files,
six additions and one deletion. Only the draft branch changed.
The database phase is complete with number 1. No further publication needed.
The PAT had effective write access. Polling remains GET-only.
The final local make check passed 769 offline tests.
