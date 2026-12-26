# Day 11 — Synthetic containment, live acceptance blocked

The local operator may run `make sandbox-demo` or the separately marked
`make sandbox-live`. Both run the same fixed suite, accept no command or
repository argument and stop on the first infrastructure or evidence failure.
Ordinary pytest skips live Docker. Never use this runner for generated,
repository-supplied or hostile code.

## Baseline and verification on 2026-12-25

Day 10 f17d8e6 passed 281 offline tests before edits. Apple Silicon arm64,
desktop-linux Docker Desktop 29.9.2, Linux aarch64 VM, cgroup v2, built-in
seccomp. Pulled only the pinned official Python image listed in ADR 0007.
A separate automatically removed capability probe ran as UID/GID 65532
with network none, read-only root, IPC none, init, restricted tmpfs and the
maximum resource flags. It reported the following kernel values.

| Control | Observed |
| --- | --- |
| cpu.max | 50000 100000 |
| memory.max | 268435456 |
| memory.swap.max | 0 |
| pids.max | 64 |
| CapEff / NoNewPrivs / Seccomp | 0 / 1 / 2 |
| uid_map and gid_map | 0 0 4294967295 |

Both identity maps span the Linux VM's user namespace. Docker info did not
advertise userns. The VM boundary and a numeric non-root user do not satisfy
the required private namespace. No daemon or cluster configuration was changed.
Both make sandbox-demo and make sandbox-live stopped at preflight. The latter
reported one failure, separate from the passing ordinary tests. No fixture
started, no inputs transferred and no labeled probe or sandbox remained.
The original database and both kind node container IDs remained unchanged.

## Live acceptance matrix

All rows below are pending on a supported engine. Offline fakes and pipe
tests demonstrate host-side behavior only.

| Fixture | Required evidence |
| --- | --- |
| hello | Validated isolation, exit zero and fixed PASS marker |
| cpu_spin | Wall timeout, requested kill and observed exit |
| memory_pressure | Inspected OOMKilled, never inferred from exit 137 alone |
| process_pressure | Bounded fork loop reaches EAGAIN and reaps children |
| output_flood | Combined output capped with explicit truncation |
| network_probe | TEST-NET connection fails with no route |
| read_only_probe | Sealed input denies writes, root returns EROFS, original hashes match |
| scratch_probe twice | Each starts empty, fills to ENOSPC and leaves no container |

Demo budgets are 0.5 core, 96 MiB, 16 PIDs, 2 MiB scratch, 1024 bytes of
output and 8 seconds (2 for cpu_spin). No automatic retries. Each result
reports run UUID, workload, optional snapshot UUID, image, versioned policy
fingerprint, UTC start/end, elapsed time, exit code, outcome, fixed summary,
byte count, truncation, configuration and kernel checks, kill request,
observed termination, cleanup and permanent execution denial.

## Local regression results

make check passed Ruff, formatting, strict mypy and 338 offline tests. The
18 skips comprise 17 database cases and the opt-in Docker suite. make
repository-demo passed. make db-test-up, make db-test (17 passed), make
db-test-stop and make db-check passed. Alembic 0004 showed no drift.
make frontend-check passed 23 tests and make frontend-build succeeded.
See [ADR 0007](../adr/0007-execution-sandbox.md) before live verification.
