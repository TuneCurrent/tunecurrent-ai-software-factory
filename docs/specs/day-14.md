# Day 14 — Bounded test jobs and result capture

Live pricing acceptance verified on revision 0006. Both permits are spent.
The original failed all five checks as expected and the patch passed all five.
Both reviews matched after restart. Any further execution needs new approval.
See [ADR 0010](../adr/0010-bounded-test-jobs.md) and
[security results](../security/day-14-results.md).

## Reproduction

From the repository root with the existing virtual environment and credentials:

```sh
make check
make repository-demo
make execution-check
make test-definitions
DOCKER_CONTEXT=desktop-linux make db-test-up
DOCKER_CONTEXT=desktop-linux make db-test
DOCKER_CONTEXT=desktop-linux make db-test-stop
make frontend-check
make frontend-build
P=85d666e3-a782-472d-abda-01ce01331830
.venv/bin/python -m scripts.patch review "$P" --synthetic
.venv/bin/python -m scripts.bounded plan "$P" original
.venv/bin/python -m scripts.bounded plan "$P" patched
```

These plans work on revision 0005. Operations on jobs require 0006.
Before an authorized development migration take a fresh protected backup,
restore into isolated storage, compare all table fingerprints, migrate the copy
and run Alembic check there. Confirm the development fingerprints still match.
Only with separate permission run `DOCKER_CONTEXT=desktop-linux make db-migrate`
and `DOCKER_CONTEXT=desktop-linux make db-check`. Compare prior records again.
Never reset the database. The migration refuses a destructive downgrade.

## Operator workflow after approvals

Use the local trusted checkout and interpreter. Inspect the definition, proposal,
task revision, base, snapshot and binding independently. Select exactly one
variant per request. Use a fresh job UUID and a different random UUIDv4 for
the authorization. The request creates only a pending record.

```sh
J=$(.venv/bin/python -c 'import uuid;print(uuid.uuid4())')
.venv/bin/python -m scripts.bounded request "$J" "$P" original
.venv/bin/python -m scripts.bounded status "$J"
```

The operator alone places a regular, single-link, mode 0600 file at
`~/.config/tunecurrent/executions/<job-uuid>.json` in a private 0700 directory
under the OS account home. No links, environment overrides or repository files.
Use compact JSON in this field order with canonical lowercase UUIDs, exact
binding and future UTC time. This example contains invalid placeholders.

```json
{"authorization":"<uuid4>","job":"<job-uuid>","binding":"<plan-sha256>","expires":"<YYYY-MM-DDTHH:MM:SSZ>"}
```

Withhold or remove the file to deny before launch. Use cancel after dispatch.
Verification does not spend the permit or guarantee later availability.

```sh
.venv/bin/python -m scripts.bounded verify "$J"
# Only after explicit live approval for this exact job
.venv/bin/python -m scripts.bounded run "$J" --live
.venv/bin/python -m scripts.bounded review "$J"
```

Repeat only with separate authorization, fresh identities and the patched variant.
JSON is the default. Put --human before the action for indented output.
Exit 2 means invalid input, denial or unavailability. Run/review/recover
return 1 for non-passing results, including the expected original failure.
Use status and review after ambiguous errors. Never resubmit automatically.

## Lifecycle and evidence

```text
pending -> preparing (atomic permit consumption) -> running -> done
pending -> done (cancel)
preparing/running -> cancelling -> done
preparing/running/cancelling -> uncertain (blocks reservation)
```

The operator file binds the entire canonical plan including variant, source
hash, revision and task digest, proposal UUID and digest, snapshot, repository,
commit, versioned definition, trusted harness, image and limits. Reconstruct
the temporary synthetic Git source and verify the Day 13 record, current
revision, grant, exact paths, preimages, syntax, canonical diff and postimage.
Reject any extra entry. The only substitution occurs in memory. Destroy the
host snapshot before launching. Recheck the permit and freshness at creation
and start. A cancellation after the final check races with launch and requests
termination. Expiration is a launch deadline, not a runtime lease.

Transfer one bounded module by stdin after the kernel challenge. The guest
seals it in a private memfd and checks its hash against the selected variant.
No repository mount or test discovery. Only the reviewed harness is executable
as the fixed interpreter command. Each job has its own container and tmpfs.
The harness runs the five cases and returns 10 plus the failure count. Require
the complete nonce exchange, actual exited state, no OOM, no forced termination
and verified removal before accepting functional counts. Timeout, OOM, excess
output and infrastructure failure have separate outcomes. Discard combined
output at collection. Store only byte count, flags, exit status, timestamps,
identity binding and outcome. No artifacts. Review recomputes duration and
passed/failed/skipped counts. Duration includes preparation and cleanup.

Use `.venv/bin/python -m scripts.bounded cancel "$J"` from a second terminal.
Pending cancellation is terminal. Active workers poll every 200 ms and use
a bounded identity-checked kill and removal path. A lost worker leaves its
reservation spent. After checking worker death, use
`.venv/bin/python -m scripts.bounded recover "$J"` to seal uncertainty without
launching or deleting anything. Follow the Day 12 manual procedure using
the exact tc-fixture- name plus job UUID without hyphens, full ID and matching
label on the pinned engine. No automated unblock, pruning or retry. A blocked
slot needs a separately reviewed operational resolution.
