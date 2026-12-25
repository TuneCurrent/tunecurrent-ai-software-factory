# Day 8 · Engineering task contracts

## Local API

All paths below are relative to /api/jobs/{job_id}. Start the updated API
on loopback using the [synthetic example](../../README.md#local-task-revisions-and-approval-records).
No dashboard proxy paths were added.

| Method and path | Behavior |
| --- | --- |
| POST /task-revisions | 201 with numbered revision, UUID, digest, specification and pending state |
| GET /task-revisions | 200 newest first, with current state per revision |
| GET /task-revisions/{revision_number} | 200 for one historical or current revision |
| GET /approvals | 200 audit history in ascending sequence order |
| POST /approvals | 201 with exact decision binding, state, label, null principal and timestamp |

Every revision and audit result carries execution_not_authorized=true.
Lists use limit 1–100 (default 25) and offset 0–100000. Responses include
403 for nonlocal access, 404 for absent jobs or records, 409 for stale,
duplicate, mismatched or invalid transitions, 413 above 65536 request bytes,
422 for invalid fields and 503 for database outages.

Submit expected_revision (zero initially, then current number) and the
complete specification. A digest cannot be submitted twice for a job.
Decisions require expected_revision, revision_id, digest, decision and
actor_label. Labels use 1–48 ASCII characters starting with a letter and
continuing with letters, digits, underscore, dot or hyphen. Only pending
can become approved or rejected. Only approved can become revoked.
Superseded, rejected and revoked states cannot reopen. New submissions
always start pending. Pending and superseded entries have no actor.

## Validated specification

- job_id must match the parent. repository uses owner/name. base_sha requires
  40 lowercase hex characters. No Git access or proof of checkout is implied.
- objective is 1–2000 characters. Supply 1–16 distinct acceptance_criteria of
  1–500 characters each. Use short non-sensitive statements. Pattern checks
  cannot guarantee detection of all secrets.
- paths holds 1–32 distinct exact relative paths, each at most 256 characters
  and 24 components. No wildcards, traversal, hidden components, ambiguous
  separators or implicit directory grants. Validation does not authorize files.
- operations is a nonempty subset of read_code, propose_patch, run_tests and
  request_review. Merge, deployment, unrestricted shell, credentials, secret
  access and network policy changes are outside this vocabulary.
- resources requires integer duration_seconds 1–3600, memory_mib 64–4096,
  output_bytes 1–1048576 and file_changes 0–32 bounded by path count.
- verification is a nonempty subset of lint, typecheck, unit_tests,
  integration_tests and manual_review. approval_policy defaults to the sole
  value human_required. Unknown fields and duplicate entries are rejected.

See [ADR 0004](../adr/0004-task-approvals.md) for canonicalization and trust.

## Migration and acceptance evidence

Before migration, a protected custom dump at .factory/day8-before.dump was
restored to disposable factory_test. Counts and fingerprints over ordered
full rows matched across jobs (1), job_runs (1), job_events (4),
source_revisions (3) and source_chunks (4). Revision 0003 was rehearsed
there before development. Both upgrades retained the same fingerprints
and pgvector 0.8.2. Alembic check found no drift. Development storage,
credentials and images were retained. No downgrade ran. A downgrade to
0002 would destroy all task history and requires explicit approval and backup.

After comparison, one separate synthetic job was created in development.
Two revisions and four audit entries survived API and database restarts.
The observed sequence was pending, superseded, pending, approved. A stale
decision returned 409. No run or execution was triggered. The temporary
API on 8018 and the disposable database were stopped.

Local validation passed 200 offline Python tests, 12 real PostgreSQL cases
and 23 frontend tests plus lint, strict types and production build. The
fresh migration test now checks head 0003. Additional cases populate 0002
before upgrade and verify job, run, event and vector reads, transactional
rollback, row locking, immutable history and cross-job isolation.
