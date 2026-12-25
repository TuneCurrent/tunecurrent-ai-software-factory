# ADR 0004 · Revision-bound development decisions

Accepted on Day 8.

## Binding and concurrency

A job UUID identifies the parent. Each specification has an independent
revision UUID and a per-job number. The base SHA identifies the intended Git
snapshot. Validate the full replacement specification on every submission.
Do not inherit permissions from the previous version. The repository must
match the job when supplied and remains fixed after revision one. A changed
base SHA or path list creates a different contract requiring a new decision.

Hash the entire validated specification using SHA-256 over compact UTF-8
JSON. Sort object keys recursively, retain array order, case, whitespace
inside strings and Unicode code points, and serialize UUIDs in canonical
form. Include defaults. Omitting approval_policy and explicitly supplying
human_required yield the same digest. Null is invalid. Expected revision,
actor label and decision are separate mutation metadata. The server checks
the canonical string against its digest and job UUID. A hash is not a signature.

Under the caller's transaction, lock the job row and re-read the latest
revision before checking the expected number. Create a pending history entry
and state row atomically with a new revision. Supersede a formerly pending
or approved state in the same transaction. Preserve rejected and revoked
history. Composite foreign keys bind decisions to job, revision and digest.
A partial unique index limits open states to one per job. Sequence order,
not timestamps, determines audit order. Sequence gaps after rollback are normal.
Triggers block update, delete and truncate on revision and audit tables.
The database owner remains trusted and could alter these safeguards.

## Trust boundary

An actor label is a self-asserted development string. The database requires
verified_principal to be null. The task input cannot contain its own decision,
and no agent, model, retrieved document or job lifecycle callback records
decisions. Any local caller could impersonate a label. This cannot enforce
human presence or separation of duties.

The pure assessment checks job and current revision identity, digest,
operation membership and recorded state. Even a complete match always
returns execution_not_authorized=true. No caller may convert a record into
a shell capability, merge, deployment or other runtime grant. Future work
requires an authenticated principal, independent approver policy, verified
checkout and revision, path resolution resistant to symlinks and races,
enforced tool and resource limits, a sandbox, and distinct release approvals.
