# ADR 0007 — Fail-closed Docker fixture runner

Accepted. Verified with the Day 11.1 fixed synthetic suite.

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
needs independently verified namespace and resource enforcement. Only
the dedicated factory-sandbox ARM64 VM qualifies. The adapter derives the
Unix socket from the operating system account, ignores Docker host/context
environment overrides and checks owner, mode, canonical path, socket type and
a private daemon ID pin. It requires colima-factory-sandbox, the remapped
Docker root, Linux aarch64, cgroup v2, builtin seccomp and userns. Docker
Desktop stays separate. A changed daemon requires independent operator review.
Never silently replace the pin or switch to another endpoint.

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

## Day 11.1 provisioning record

Homebrew 7.0.22 installed Colima 0.10.3 and Lima 2.3.2. Docker CLI 29.9.2
talks to Docker Engine 29.5.2 inside Ubuntu 24.04.4 LTS, Linux
6.8.0-117-generic aarch64 under Apple VZ. The VM has two CPUs, 2 GiB RAM,
a 15 GiB Docker data disk and a distinct 10 GiB root disk. Use a fresh
profile only. Check tool versions, free disk, memory pressure and existing
contexts first. Do not reuse or overwrite a profile, range or pin.

```sh
brew install colima
colima start factory-sandbox --arch aarch64 --vm-type vz --cpu 2 --memory 2 \
  --disk 15 --root-disk 10 --runtime docker --mount none --activate=false \
  --ssh-config=false --ssh-agent=false --kubernetes=false --binfmt=false \
  --vz-rosetta=false --network-address=false --port-forwarder none --template=false
colima ssh -p factory-sandbox -- hostname
colima ssh -p factory-sandbox -- findmnt -t virtiofs,9p,fuse.sshfs
colima ssh -p factory-sandbox -- cat /etc/subuid /etc/subgid
```

Require hostname colima-factory-sandbox, no shared host filesystems (findmnt
returns 1 when none match), no host home tree, no agent forwarding and
unallocated IDs 100000 through 165535 in both maps. On this new VM only,
create the locked service account and stop the profile.

```sh
colima ssh -p factory-sandbox -- sudo useradd --system --no-create-home --user-group --shell /usr/sbin/nologin dockremap
colima ssh -p factory-sandbox -- sudo usermod --add-subuids 100000-165535 --add-subgids 100000-165535 dockremap
colima stop factory-sandbox
```

In the operator's local `~/.colima/factory-sandbox/colima.yaml`, replace the
empty docker mapping only. Preserve all isolation settings. Never apply
this to the Desktop daemon. The classic overlay2 store is isolated from any
existing image store.

```yaml
docker:
  userns-remap: default
  features:
    containerd-snapshotter: false
```

```sh
colima start factory-sandbox --mount none --activate=false --ssh-config=false --ssh-agent=false --port-forwarder none
docker context show
docker --context colima-factory-sandbox context inspect colima-factory-sandbox --format '{{.Endpoints.docker.Host}}'
docker --context colima-factory-sandbox info --format '{{.Name}} {{.DockerRootDir}} {{.Architecture}} {{.CgroupVersion}} {{.SecurityOptions}}'
colima ssh -p factory-sandbox -- grep '^dockremap:' /etc/subuid /etc/subgid
```

Check the default remains desktop-linux, the endpoint is the profile's own
docker.sock, root is /var/lib/docker/100000.100000 and the two ranges are
dockremap:100000:65536. Repeat mount checks. Only after independent identity
verification, enroll the daemon once with exclusive creation. The pin and
VM configuration remain outside Git.

```sh
(umask 077; set -C; docker --context colima-factory-sandbox info --format '{{.ID}}' > "$HOME/.colima/factory-sandbox/factory-engine-id")
docker --context colima-factory-sandbox pull --platform linux/arm64 python@sha256:3ed2b2d6f92e4b4fce1ae0ea0e6759f05799626387ec288962e947565ab7d3dc
make sandbox-demo
colima stop factory-sandbox
```

Use the same explicit start flags on every restart. Do not expose the daemon
over TCP. The VM needs management and image-pull connectivity. Workloads
have only loopback. The daemon and local profile owner remain trusted.
Daemon-wide remapping reuses the subordinate range across containers.
A same-user attacker can replace local configuration or race socket checks.
VM isolation, remapping and fixed tests do not establish hostile-code safety.
