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

## Publication runbook

See ADR 0020 and security/day-23-results.md. Live actions require separate
operator authorization. Inspect the exact local files and decision first.

```sh
.venv/bin/python -m scripts.publish inspect
```

Compare repository ID, base, local review, patch, receipt, proposed draft
and SHA-256 binding. This inspect command requires the sibling checkout and
protected .factory/day23 files. It does not contact GitHub or R2.
Recheck make draft-check. Stop on any mismatch. Do not replace the review
or advance the pinned base to make an old proposal pass.

After approval for migration, back up the current database and run make
db-migrate and make db-check with DOCKER_CONTEXT=desktop-linux. Preserve
all earlier backups and compare original table contents. Revision 0014
adds draft_publications. Use the protected R2 configuration from Day 20.
After explicit R2 approval, use the inspected binding for the export.
After separate branch and draft approval, use the publication command.
Never automate consent by piping the inspect output into these commands.

```sh
.venv/bin/python -m scripts.publish export --approve "$REVIEWED_BINDING"
.venv/bin/python -m scripts.publish publish --approve "$REVIEWED_BINDING"
```

Store FACTORY_GITHUB_PUBLICATION_TOKEN in an owner-only 0600
.factory/publication.env. Use a separate expiring fine-grained PAT for only
TuneCurrent/tunecurrent-ai-music-feedback with Contents and Pull requests
read/write and Metadata read. Obtain organization approval. Never log
headers or paste credentials into chat. Revoke dedicated publication
credentials when no longer required.

An operator may explicitly authorize the existing fine-grained PAT for this
exact publication. Add --use-existing-pat only to the publish command in
that case. There is no automatic fallback. The poller remains GET-only,
but a shared credential with write permissions increases exposure. A 422
on an empty request does not establish write access. On a 403 check the
named permission, organization approval and repository policy. Do not grant
wider access automatically. Recheck remote state before reclaiming a lease.

The 252-byte R2 representation contains only the review identity, digest
and fixed policy fields. Publication requires matching committed metadata
and verified R2 bytes. Recovery after an uncertain export uses the same
export operation after its lease expires. A committed export needs no retry.
For GitHub, inspect draft_publications before resuming. After expiry the
same approved command can reclaim an incomplete attempt and reconcile
the exact commit, branch and PR. Up to five 180-second claims are possible.
Stop at investigate, cancelled or complete. For an active publication use
the cancel action with the reviewed binding. Always check GitHub for any
already-dispatched effects. No automatic remote cleanup or force push.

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
The separate application run is documented in security/day-23-results.md.
The JSON receipt records both controls and artifact hashes. Its filename
is its SHA-256. This is a local record without a trusted signature.
The private unified diff stays under .factory/day23. This is local control
evidence only. No workflow approval, durable review or R2 binding is implied.
