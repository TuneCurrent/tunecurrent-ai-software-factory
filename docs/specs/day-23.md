# Day 23 — Draft pull requests

## Configured repository check

Run `make draft-check` with the development database and read-only GitHub PAT.
The check verifies the connected account, numeric repository pin and exact
main SHA for TuneCurrent/tunecurrent-ai-music-feedback. A stale baseline
fails closed. Investigate the change before refreshing with make github-poll.
A deterministic test-only preview uses simulated identifiers, a separate
operation namespace and no claims about passing repository tests. It creates
no GitHub or database records. This does not exercise repository code.

## Historical pricing rejection test

Run from the checkout with development PostgreSQL available.

```sh
.venv/bin/python -m scripts.draft 81ab14dd-1d38-4f96-b864-b9aaf133e31d 31a5124b-a426-439f-95dd-35a519a756b2
```

The current fixture must exit with repository_mismatch. Its reviewed patch
belongs to example/pricing. The polling pin belongs to a different repository.
A repeatable read transaction checks the terminal workflow, selected patch,
task revision, reconstructed review, witnessed controls and committed R2
metadata. The CLI neither downloads the object nor refreshes GitHub state.
Only the synthetic pricing evidence adapter is available. Matching draft
rendering is tested offline. The preview never grants publication authority.

The operation UUID binds numeric repository ID, base SHA, revision UUID and
patch digest. It determines the branch and marker. Offline reconciliation
checks a single open draft against the expected commit, tree, parent, main
base, branch, marker and repository. Ambiguity requires investigation.

## Remaining work before live use

Support matching authorized repository evidence. Recheck the remote repository
and main head, private object bytes and exact reviewed patch. Reserve a durable
operation under a unique key with epoch, cancellation and approval checks.
Bind an explicit operator decision to the full evidence set and target.
Use a separate selected-repository publication token only after authorization.
Implement bounded GitHub writes and read-back reconciliation, including
partial ref creation and ambiguous results. Test process loss and stale owners.
Never force, merge or deploy. No publication transport is enabled today.

## Music repository validation control

With explicit local test authorization, use
`.venv/bin/python -m scripts.music_validation`. This operator-only check
reads two pinned Git blobs from the sibling music checkout at
4a21b24bd90325d6456c9571d9a11a7d0e23a968. It proposes ASCII case-insensitive
MIME comparisons and two parameterized regressions. The hash-checked validator and updated pytest
module run inside the pinned Colima sandbox. The guest supplies
a fixed 1024-byte settings limit. Eight direct function cases cover MIME
case, extension, mismatches, line endings, empty and oversized input.
The same guest runs the 12 cases in the proposed audio validation test module
with pytest 9.2.0 using the verified validator in memory. Test dependencies
come from an allowlisted, checksum-pinned Python archive built locally.
A changed runner requires separate inspection before updating its pin.
The guest checks the exact regression IDs, collection counts and agreement
with direct probes. The suites overlap. Do not sum them as unique coverage.
Application initialization, storage and other test modules remain untested.
The JSON receipt records both controls and artifact hashes. Its filename
is its SHA-256. This is a local record without a trusted signature.
The private unified diff stays under .factory/day23. This is local control
evidence only. No workflow approval, durable review or R2 binding is implied.
