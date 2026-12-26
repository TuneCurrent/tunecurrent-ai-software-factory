# ADR 0007 — Fail-closed Docker fixture runner

Accepted design, pending live containment verification.

## Trust boundary

Only scripts.sandbox_demo selects fixed Workload values. No model, planner,
approval, agent, task, browser or service invokes the runner. The trusted
host interpreter, reviewed guest.py bytes, Docker CLI, local context, daemon,
image supply chain and Linux kernel are part of the trusted base. The operator
must protect the factory checkout and Docker configuration. Docker privileges
remain on the host. Never mount its socket, a repository, credentials or a
writable host path. This is no security boundary against a hostile same-user
process or kernel vulnerabilities.

Pin the official Python 3.12.16 Alpine 3.25 multi-platform index at
`python@sha256:3ed2b2d6f92e4b4fce1ae0ea0e6759f05799626387ec288962e947565ab7d3dc`.
Select linux/arm64 and verify local image architecture and ID. To update,
inspect the official index with `docker buildx imagetools inspect python:3.12-alpine`,
review publisher, provenance, ARM64 support and security changes, explicitly
pull by digest, update both model constants and docs, then rerun offline and
live checks before adoption. No tag resolution or pull at execution time.

## Maximum create configuration

The adapter generates a random UUID for name and label. The only program
is the reviewed Python guest with isolated interpreter flags, one enum ID
and validated numeric limits. Maximum flags follow.

```text
--interactive --platform linux/arm64 --pull never --init
--network none --ipc none --cgroupns private --read-only
--cap-drop ALL --security-opt no-new-privileges --user 65532:65532
--cpus 0.5 --memory 256m --memory-swap 256m --pids-limit 64
--ulimit nofile=128:128 --log-driver none
--tmpfs /scratch:rw,noexec,nosuid,nodev,size=32m,mode=0700,uid=65532,gid=65532
```

Private PID namespace and daemon user remapping are mandatory. No host
namespace flags or seccomp opt-out. Require Docker-advertised userns and
built-in seccomp, inspect settings before start, then check actual maps,
seccomp filter mode, capabilities, no-new-privileges, cgroups, loopback,
root mount, scratch and nofile before READY. Strict checks may reject
unrecognized Docker variants, including alternative isolation mechanisms.
Docker Desktop runs within a VM. Native Linux shares the host kernel and
needs independently verified namespace and resource enforcement. This
adapter targets the local desktop-linux Unix context and ARM64 only.
Never reconfigure a shared daemon to satisfy this test. Provision a separate
isolated engine with UID/GID remapping and cgroup v2, then review the fixed
context binding for that environment before rerunning.

## Transfer and lifecycle

Only the synthetic read probe uses the Day 10 fixture. Its manifest must
match TaskKey, canonical digest, repository, base SHA and exact scoped hashes.
Snapshot.read verifies each file before and after. At most 32 files, 256 KiB
each and 1 MiB total. Send a bounded JSON/base64 stream over attached stdin
only after READY. The guest creates anonymous Linux memfd files, applies
write, grow, shrink and seal seals, then verifies SHA-256. No file path
becomes a command. DB-backed verified_input separately locks and rechecks
the latest active task and returns bytes only. It grants no runtime rights.
Task memory, time and output can only lower the policy ceiling.

Create, inspect, attach/start, wait for EOF or deadline, inspect exit,
terminate if still running, remove and verify absence. Stop attached output
at 64 KiB combined, disable daemon logs and emit only fixed summaries.
The 30-second maximum workload clock starts at attach. Administrative
commands have separate eight-second deadlines and bounded output. A guest
alarm backs up the host deadline. Init reaps descendants. A kill request
does not prove exit. Match name, full container ID and UUID label before
cleanup. Recover an interrupted create by exact generated name and label.
If ownership is ambiguous, refuse deletion. A host crash, unreachable
daemon or interrupted cleanup can leave resources. Inspect exact identity
before manual recovery. Never prune or delete by prefix.

Before any broader use require live evidence for every fixture, independent
review of the trust boundary, stronger isolation for hostile workloads,
secret handling, adversarial tests and a separate authorization design.
