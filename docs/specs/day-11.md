# Day 11 — Synthetic containment on a dedicated ARM64 VM

The local operator may run `make sandbox-demo` or the separately marked
`make sandbox-live`. Both run the same fixed suite, accept no command or
repository argument and stop on the first infrastructure or evidence failure.
Ordinary pytest skips live Docker. Never use this runner for generated,
repository-supplied or hostile code.

## Original Docker Desktop blocker on 2026-12-25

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

Day 11.1 passed every row twice, once per target. Results below the matrix
distinguish measured fixture behavior from offline checks.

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

## Original Day 11 local regression results

make check passed Ruff, formatting, strict mypy and 338 offline tests. The
18 skips comprise 17 database cases and the opt-in Docker suite. make
repository-demo passed. make db-test-up, make db-test (17 passed), make
db-test-stop and make db-check passed. Alembic 0004 showed no drift.
make frontend-check passed 23 tests and make frontend-build succeeded.
See [ADR 0007](../adr/0007-execution-sandbox.md) before live verification.

## Day 11.1 measured acceptance

On the [dedicated environment](../adr/0007-execution-sandbox.md) the maximum
policy probe reported both maps as `0 100000 65536`. Workload UID and GID
65532 map to 165532. All five capability sets were zero. NoNewPrivs was 1,
Seccomp was 2, and the engine advertised builtin seccomp. Only lo was present.
Root was read-only, nofile was 128/128, CPU quota 50000/100000, memory
268435456 bytes, swap 0, pids 64. Scratch was a writable 32768 KiB tmpfs
owned by the mapped workload user, mode 0700, nosuid, nodev and noexec.
The pinned ARM64 image config ID was
`sha256:4a40660ba99cf34ecfa103ce132f70c5b240c60c1254a94276b3ec3cb58d4c91`.

make sandbox-demo passed. After independent stop/start, the original pin
verified and make sandbox-live passed (one parametrically driven suite,
nine containers including a second scratch run). Both used the conservative
demo limits above. Times below include lifecycle overhead for the second suite.

| Workload | Observed outcome in both suites | Live seconds |
| --- | --- | ---: |
| hello | PASS, exit 0 | 0.495 |
| cpu_spin | 2 s deadline, kill requested, exit 137 observed | 2.294 |
| memory_pressure | OOMKilled true, exit 137 | 0.479 |
| process_pressure | EAGAIN at bounded PID pressure, children reaped | 0.471 |
| output_flood | Capped at 1024 combined bytes, truncated, exit 0 | 0.496 |
| network_probe | No external route | 0.512 |
| read_only_probe | EPERM on sealed inputs, EROFS on root, host hashes unchanged | 0.542 |
| scratch_probe twice | Empty start each time, ENOSPC at 2 MiB | 0.507 / 0.538 |

All 18 fixture containers passed the kernel gate. Exit and removal were
observed for each. The dedicated engine listed zero containers afterward.
The desktop-linux default, database container and volume, both kind node
IDs and mounts were unchanged. Four backup checksums and the database
environment checksum matched. Free memory reported 83–84 percent.
No live inference, Kubernetes change or database migration was involved.

make check passed 349 offline tests plus Ruff and strict mypy. 18 skips
were exercised separately. make repository-demo passed. Explicit desktop-linux
make db-test-up, db-test (17 passed), db-test-stop and db-check passed at
0004 without drift. Frontend checks passed 23 tests and the build succeeded.
