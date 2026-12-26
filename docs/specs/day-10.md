# Day 10 — Repository boundaries

The trusted local entry point is Manager.checkout(sessions, key, paths), an
async context manager. Construct TaskKey from the expected job UUID, revision
UUID, positive number and canonical digest. Only the latest pending or approved
revision with read_code qualifies. Revalidate the stored Day 8 contract, then
require each requested path in both policy and task. After materialization,
lock the job and repeat the read in a fresh transaction before yielding.
Freshness is point-in-time. Recheck again at any future use boundary. Neither
the manager nor the demo records a decision. No new database schema is needed.

The immutable in-memory manifest has a server UUID, TaskKey, repository,
base_sha, sorted (exact path, SHA-256) pairs and execution_not_authorized=true.
Use snapshot.read(path) within the context. Cleanup runs on exit, validation
failure or exceptions. The private materializer is for internal use and isolated
fixtures only. Its synthetic key does not prove database freshness.

## Limits and tests

- 1–32 paths, at most 24 components and 256 characters per path. ASCII
  components exclude Unicode normalization aliases. Reject conflicting
  case-folded prefixes, hidden names, patterns and file/directory conflicts.
  The retrieval extension allowlist and sensitive text checks further limit
  scope to nonempty supported UTF-8 source files.
- 256 KiB per raw Git object including commit and tree metadata, 1 MiB total
  file content. Allow three seconds per Git process and a shared 15-second
  Git read deadline. Use private 0700 directories and 0600 files subject to umask.
- make repository-demo uses a temporary two-commit repository and a dirty
  working tree. It verifies denial, explicit grants, historical bytes, SHA,
  symlink and path rejection, hashes and cleanup. No live model or real grant.
- Tests exercise wrong repositories, commits and object types, injected Git
  environment, size limits, concurrent creation, partial cleanup, replaced
  directories, symlinks, FIFOs, hard links and tampering. A PostgreSQL race
  supersedes a revision before the final lock and verifies stale cleanup.
  See [ADR 0006](../adr/0006-repository-boundaries.md) for trust assumptions.
