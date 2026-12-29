# TuneCurrent AI Software Factory

The local factory runs in kind with a read-only dashboard, Celery workers,
PostgreSQL coordination, outbound GitHub polling and bounded local telemetry.
See [runtime commands](docs/specs/day-26.md), [release gates](docs/specs/day-24.md)
and [verified results](docs/security/day-26-results.md). The synthetic rollback
does not authorize application releases.

## Day 30 status

Start with [operations](docs/OPERATIONS.md), [acceptance](docs/ACCEPTANCE.md),
[evaluation results](docs/security/day-28-results.md), [benchmarks](docs/PERFORMANCE.md)
and [recovery](docs/DISASTER-RECOVERY.md). The factory is for local development.
Real deployment remains gated. Run make evaluate and make benchmark offline.
Live generation requires separate authorization and resource checks.

## Run locally

Install Python 3.12 and Make. From the repository root run

```sh
make setup
make check
make run
```

In a second terminal run

```sh
curl -i http://127.0.0.1:8000/healthz
curl -i http://127.0.0.1:8000/readyz
```

Expect HTTP 200 with status values `ok` and `ready`. The first probe checks
responsiveness. The second means startup configuration validated. Invalid
settings prevent startup. Environment variables override optional local
`.env` values. See [.env.example](.env.example) for defaults and reserved fields.

## Local Kubernetes

With Docker running and kind and kubectl installed, run `make cluster-up` once,
then `make deploy` to build, load and roll out the local image. For an image
alone use `make docker-build`. To use the same curl commands after stopping
the local server, run

```sh
kubectl --kubeconfig .factory/kubeconfig --context kind-tunecurrent-factory -n software-factory port-forward svc/api 8000:80
```

Only run `make cluster-down` to intentionally delete the factory cluster and
its local state. The default kubeconfig is separate.

See the [architecture](docs/ARCHITECTURE.md), [roadmap](docs/ROADMAP.md),
[Day 1 specification](docs/specs/day-01.md) and [handoff](docs/HANDOFF.md).

## Local inference library

The async [Ollama client](docs/OLLAMA.md#day-3-client) is available to Python
callers. The API exposes no generation route. Use `make ollama-check` for
metadata only. After checking memory and swap, `make ollama-smoke` deliberately
loads the model for one short request. Neither runs during `make check`.

## Dashboard and live system health

Use Python 3.12, Node 24 or 26 and npm. Run `make setup` and
`make frontend-install` once. From the repository root, in terminal one run

```sh
make run
```

In terminal two run

```sh
make frontend-dev
```

Open [Overview](http://localhost:5173/) or [Settings](http://localhost:5173/settings).
Only system checks and observed model status are live. Engineering activity,
jobs, agents, workflows and repositories remain examples. The UI works offline
with unavailable indicators. Verify the default backend directly with

```sh
curl -i http://127.0.0.1:8000/healthz
curl -i http://127.0.0.1:8000/readyz
curl -i http://127.0.0.1:8000/api/system/model-status
```

If port 8000 is occupied, run `FACTORY_API_PORT=8001 make run` and
`FACTORY_API_PORT=8001 make frontend-dev` in their respective terminals.
Use 8001 for curl too. Restart Vite when changing the port. Avoid pointing
the proxy at an unrelated service. Readiness checks FastAPI only. Installed
means the exact model tag was listed, without any generation or loading.

Run `make frontend-check` for lint, strict types and tests, `make frontend-build`
for the production bundle and `make check` for Python. See the
[route guide](docs/specs/day-04.md) and [status contract](docs/specs/day-05.md).

## Durable job history

Use Docker Compose v2 or later and Python 3.12. Run from the repository root.

```sh
make setup
make db-up
make db-migrate
make db-check
FACTORY_API_PORT=8001 make run
```

Restart an older API process to pick up the new routes. Use a free loopback port
and match it in the curl examples. The management API is local and unauthenticated.
Only submit short, non-sensitive job summaries. The dashboard still shows demo jobs.

```sh
api=http://127.0.0.1:8001/api
job=$(curl -fsS "$api/jobs" -H 'Content-Type: application/json' \
  -d '{"title":"Check pagination","description":"Verify empty pages","repository":"example/api"}' \
  | python3.12 -c 'import json,sys;print(json.load(sys.stdin)["id"])')
curl -fsS "$api/jobs?limit=10&offset=0"
curl -fsS "$api/jobs/$job"
run=$(curl -fsS -X POST "$api/jobs/$job/runs" \
  | python3.12 -c 'import json,sys;print(json.load(sys.stdin)["id"])')
curl -fsS "$api/runs/$run/transitions" -H 'Content-Type: application/json' -d '{"status":"running"}'
curl -fsS "$api/runs/$run/transitions" -H 'Content-Type: application/json' -d '{"status":"completed"}'
curl -fsS "$api/jobs/$job/runs"
curl -fsS "$api/jobs/$job/events"
```

These commands record state only. Stop the API with Ctrl-C, then run
`make db-stop`. Restart with `make db-up`. Keep the named volume and the
ignored password file together. See [operations and recovery](docs/specs/day-06.md)
and [transaction design](docs/adr/0002-postgresql-persistence.md).

For validation run `make check` and, separately, `make db-test-up`,
`make db-test`, then `make db-test-stop`. The last command discards only
temporary test data. Never point tests at a real application database.

## Local repository retrieval

For a fresh checkout run `make setup`, `make db-up`, `make db-migrate` and
`make db-check`. The first image build needs Docker BuildKit and network access
for Alpine build tools and checksum-verified pgvector source. For an existing
Day 6 volume, follow the [preservation procedure](docs/specs/day-07.md) first.

Run `make retrieval-demo` to upsert four synthetic chunks in development
PostgreSQL and print ranked references. It uses deterministic fixture vectors,
reads no repository files and needs no model. The IDs survive replays.
The dashboard still uses sample jobs and has no retrieval UI.

Run `make check`, then `make db-test-up`, `make db-test` and `make db-test-stop`
for offline and isolated database checks. The optional local embedding model
requires separate approval. See [Day 7](docs/specs/day-07.md) and
[ADR 0003](docs/adr/0003-vector-provenance.md).

## Local task revisions and approval records

After the database setup above, run `make db-migrate` and `make db-check`
and restart the local API. Revision 0003 adds record-only development
approvals. Anyone with local API access can supply an actor label. It proves
no identity, and every response denies execution. Do not send secrets, source
files, prompts or model output. The dashboard still shows demo jobs.

### Synthetic example with curl and jq

This writes a sample job, two revisions and an unverified decision on port
8001. The last request deliberately uses the old revision and should return 409.

```sh
api=http://127.0.0.1:8001/api/jobs
job=$(curl -fsS "$api" --json '{"title":"Synthetic task","description":"Example only","repository":"example/demo"}' | jq -r .id)
base="$api/$job"
submit_example() {
  jq -n --arg id "$job" --argjson n "$1" --arg objective "$2" '{
    expected_revision:$n, specification:{
      job_id:$id, objective:$objective, acceptance_criteria:["List findings"],
      repository:"example/demo", base_sha:("a"*40), paths:["docs/demo.md"],
      operations:["read_code"], verification:["manual_review"],
      resources:{duration_seconds:60,memory_mib:128,output_bytes:1024,file_changes:0}
    }}' | curl -fsS "$base/task-revisions" --json @-
}
first=$(submit_example 0 "Review documentation")
second=$(submit_example 1 "Review the example section")
record_example() {
  echo "$1" | jq '{expected_revision:.number,revision_id:.id,digest,
    decision:"approved",actor_label:"SyntheticReviewer"}' |
    curl -sS -w '\nHTTP %{http_code}\n' "$base/approvals" --json @-
}
record_example "$second"
record_example "$first"
```

See [Day 8 contracts](docs/specs/day-08.md) and [ADR 0004](docs/adr/0004-task-approvals.md).

## Day 9 local planner

Run `make db-migrate` after backing up existing development data. The following
read-only command prints binding, freshness and step structure for a saved ID.
Use the local fixture ID in the handoff only on the original development volume.

```sh
.venv/bin/python -m scripts.plan review "$PLAN_ID"
```

The next two commands each request **one live local generation**. Run individually
only with explicit approval and memory headroom. Check `memory_pressure -Q`,
`sysctl vm.swapusage` and `ollama ps` first. By default smoke uses synthetic input and never
persists. For generate, take the job UUID and current revision's id, number and
digest from the Day 8 task API and choose a fresh proposal UUID. Save that ID
for review. A validated, still-current proposal is the only write.

```sh
.venv/bin/python -m scripts.plan smoke --live
.venv/bin/python -m scripts.plan generate --job "$JOB_ID" --revision "$REVISION_ID" \
  --number "$NUMBER" --digest "$DIGEST" --plan-id "$PLAN_ID"
```

No execution or approval follows. See [verification](docs/specs/day-09.md)
and [planning boundaries](docs/adr/0005-planning.md).

Only synthetic smoke accepts `--persist` and `--correct-once`. The first creates
a fresh pending synthetic task even on failure and saves a proposal only after
validation and a locked freshness check. The second permits one additional
sequential generation on validation failure with sanitized feedback. Reserve
memory and authorization for both calls before enabling correction. Normal
generation remains single-shot. See the Day 9.1 results before repeating.

## Day 10 scoped snapshots

Run `make repository-demo` with Python 3.12 and /usr/bin/git. The demo creates
and removes an isolated synthetic repository. It needs no database or model.

Policy configuration lives in trusted Python wiring. No repository is enabled
by default. With operator-verified inputs and a private workspace root separate
from the trusted source root, the library usage is

```python
from factory.repositories.policy import Grant, Policy
from factory.repositories.workspace import Manager

grant = Grant(owner_name, local_source, approved_sha, ("src/demo.py",))
manager = Manager(Policy((trusted_root,), (grant,)), workspace_root)
async with manager.checkout(sessions, task_key, ("src/demo.py",)) as snapshot:
    data = snapshot.read("src/demo.py")
```

Use only canonical absolute Path objects and a task key from the current
revision. No checkout runs code. See [limits](docs/specs/day-10.md) and
[host assumptions](docs/adr/0006-repository-boundaries.md).

## Day 11.1 synthetic sandbox

Use the dedicated Colima profile only. First-time operators must follow
[ADR 0007](docs/adr/0007-execution-sandbox.md) to provision and pin the VM.
For an existing verified profile, start it if stopped and choose one suite.

```sh
colima start factory-sandbox --mount none --activate=false --ssh-config=false --ssh-agent=false --port-forwarder none
make sandbox-demo
# Equivalent opt-in pytest suite
make sandbox-live
docker --context colima-factory-sandbox ps -aq
colima stop factory-sandbox
```

Keep Docker Desktop as the default. Use `DOCKER_CONTEXT=desktop-linux` for
local database targets. The sandbox adapter pins its own Unix socket and
daemon ID. It accepts no arbitrary commands, generated code or host mounts.
See [measured results](docs/specs/day-11.md). The fixed probes establish
limited containment evidence only.

## Day 12 security evaluation

The [threat matrix](docs/security/day-12-threat-matrix.md) maps attacks to
specific controls and tests. The [evaluation](docs/security/day-12-results.md)
reports denials, allowed data flows, injected failures, synthetic canaries,
live containment evidence and untested risks. Follow the [reproduction
steps](docs/specs/day-12.md) without exposing raw inputs or operator pins.
Generated code execution remains disabled.

## Review-only patch proposals

Use a migrated development database (Alembic 0005). Both smoke commands
create a synthetic job and task, then persist only a validated proposal.
Run `make patch-demo` for mocked inference. With explicit operator approval
and the exact installed local model, `make patch-live` makes one live request.
Neither command runs the proposed code. To verify a stored fixture, run
`.venv/bin/python -m scripts.patch review UUID --synthetic`. Add `--diff`
only in a private terminal. The review includes source excerpts when requested.
See [Day 13](docs/specs/day-13.md) for grants, CLI details and evidence.

## Day 14 bounded test jobs

Run `make test-definitions` and `make execution-check` without executing a
proposal. [Operator procedure](docs/specs/day-14.md) covers planning,
request, verification, cancellation, recovery and result review. Only the two
pinned pricing inputs are eligible. A proposal, task decision or CLI request
cannot authorize execution. No real repository grant exists. The development
database is at 0007. Both one-use permits were consumed. See the
[live acceptance evidence](docs/security/day-14-results.md).

## Review dashboard

Run the API and frontend in separate terminals from the repository root.

```sh
.venv/bin/uvicorn factory.api.main:app --host 127.0.0.1 --port 18115 --no-access-log
```
```sh
cd frontend && FACTORY_API_PORT=18115 node_modules/.bin/vite --host 127.0.0.1 --strictPort --port 15115 --bypass-lock
```

Open [Reviews](http://127.0.0.1:15115/reviews). The local pricing opinion
is advisory even when every patched test passes. See the [CLI and API](docs/specs/day-15.md)
and [live results](docs/security/day-15-results.md). No inference on startup.

## LangGraph workflows

Use make workflow-demo for a disconnected simulation. The Day 17 CLI
stores pricing checkpoints in PostgreSQL and resumes only an exact operator
decision. Use .venv/bin/python -m scripts.workflow list for read-only discovery.
See [setup and CLI](docs/specs/day-17.md) and [acceptance status](docs/security/day-17-results.md).
The Day 16 export remains historical and cannot be resumed.

## Distributed workflows

Read the [queue guide](docs/specs/day-18.md) and
[recovery and cancellation guide](docs/specs/day-19.md). The trusted
operator starts workers explicitly. The dashboard has no dispatch controls.
PostgreSQL is required for live inference admission. Never reset a blocked
reservation based on lease expiry. The three acceptance gates and one
permitted local review are specific to the synthetic pricing task.

## Private integrations

See [artifact operations](docs/specs/day-20.md), [read-only GitHub setup](docs/specs/day-21.md)
and [outbound GitHub polling](docs/specs/day-22.md). Run make artifact-test
github-test offline. Use make github-poll for one snapshot or make github-watch with the maintenance worker for continuous polling. External checks are explicit. The dashboard
exposes verified summaries, events and pending suggestions. No public receiver
is configured by this implementation.

## Draft publication

See [the Day 23 runbook](docs/specs/day-23.md) for the read-only inspection
command, exact evidence requirements and separately authorized live steps.
The factory does not publish during startup, polling or tests.
