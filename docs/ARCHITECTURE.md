# Architecture

## Running today

Uvicorn serves factory.api.main on port 8000. Pydantic Settings validates
configuration at import. Both GET probes are process-local. In kind, a ClusterIP
Service routes port 80 to a single non-root pod in software-factory. The pod
has a read-only root filesystem and no mounted service account token.
factory-monitoring hosts the local stack and factory-staging hosts only rollout-demo. The sandbox remains separate.
Namespaces alone do not isolate untrusted execution.

## Intended design

A React dashboard submits work to FastAPI. LangGraph coordinates planning,
coding, testing and review. PostgreSQL stores runs and checkpoints, pgvector
supports retrieval, Redis brokers Celery tasks and Cloudflare R2 stores artifacts.
Use stable task IDs and idempotent writes before enabling retries. Route all
runtime inference through one shared slot to native macOS Ollama with
qwen4:latest. Verify host routing from kind before use. Pod loopback cannot
reach the Mac. No paid model API is required.

## Required before runtime execution

Allowlist repositories and operations. Treat source, issues, model output and
retrieval as data that cannot change policy. Validate structured tool arguments
outside the model. Use disposable isolated workspaces with CPU, memory, time and
network limits, denied egress by default, scoped short-lived credentials and no
host mounts, Docker socket or unrestricted host access. Redact logs and audit
tool decisions. Bound transient retries with backoff and a terminal failure
state. Require human approval of the exact revision before merge and again
before deployment. These controls are design requirements, not an implemented sandbox.

## Day 2 verification

The standalone host diagnostic checks metadata only. Native generation worked
on the Mac. A factory pod reached Ollama metadata via host.docker.internal:11434
with the server still bound to Mac loopback. This unauthenticated path requires
isolation before untrusted execution. See [network findings](OLLAMA.md).
No application client, pod configuration or probe dependency was added.

## Day 3 inference boundary

factory.llm is a Python library separate from FastAPI. All clients in one
process share a bounded semaphore with one permit. Async waiters try a
nonblocking acquisition every 10 ms until their deadline. This supports
multiple event loops without blocking a thread. Ordering is not guaranteed.
The permit covers HTTP and validation and is released in finally. Cancellation
while queued owns no permit. No fairness or cross-process exclusion is implied.

Keep one inference process until a shared coordinator can enforce a single
slot across workers and replicas. Future workflows own bounded, idempotent
retry policies. The client makes a single attempt. See [usage](OLLAMA.md#day-3-client).

## Day 4 dashboard

The Vite single-page app uses React Router, strict TypeScript, Tailwind's
Vite plugin, a local shadcn/ui Card, Lucide and self-hosted Inter. Lightweight
SVG charts use typed fixtures in frontend/src/data.ts. Filters belong to the
jobs page. Only the theme preference persists in browser local storage.
No browser requests reach FastAPI, GitHub or Ollama. Future static hosting
must route deep links to index.html.

## Day 5 health checks

On Overview and Settings the browser reads three exact same-origin paths.
Vite proxies only /healthz, /readyz and /api/system/model-status to loopback
FastAPI. The development proxy is not bundled in production. No CORS change,
browser Ollama URL, management authentication or public listener is provided.
Keep this interface local until authenticated management access exists.

The metadata handler performs bounded GETs on demand, separate from inference
and from application startup. No background model checker runs. The dashboard
tracks attempt, observation and last success per source. Provider reachability
can be verified by version even when tag inventory fails. See the
[Day 5 contract](specs/day-05.md). Job persistence starts on Day 6.

## Day 6 persistence

The local FastAPI management routes use factory.jobs.Jobs, typed models in
factory/models/jobs.py and async SQLAlchemy with asyncpg. UUID keys and
timezone-aware timestamps identify jobs, attempts and append-only API events.
A caller-owned transaction locks the job before changing state. The API does
not execute work. See [ADR 0002](adr/0002-postgresql-persistence.md).

The development database uses dedicated Compose storage. No schema migration
or DB connection is required at API startup. The browser proxy still permits
only the three Day 5 status paths. Jobs in the dashboard remain synthetic.
The local bootstrap role owns the schema. Separate restricted runtime and
migration roles and authentication are required before wider deployment.

## Day 7 retrieval

factory/retrieval separates explicit source validation, embedding and SQL
storage. Revision 0002 enables pgvector 0.8.2 on the same PostgreSQL 17.12
Alpine base and adds revision-scoped chunks. Search is exact and attributed.
Only synthetic data has been indexed. No frontend, public route, background
job or autonomous repository access exists. See [ADR 0003](adr/0003-vector-provenance.md)
and the [preservation evidence](specs/day-07.md).

## Day 8 task contracts

factory/contracts.py validates specifications and provides a pure, always
execution-denying assessment. factory/tasks.py serializes mutations on the
job row under caller-owned transactions. Revision 0003 adds task_revisions,
task_approval_states and task_decisions. The existing job lifecycle is
independent. Local decisions have no verified principal. See [ADR 0004](adr/0004-task-approvals.md).

## Day 9 proposal lifecycle

The local scripts.plan CLI calls factory.planning.service. Only the service
reads task records and saves validated proposals. The model receives no
credentials or tools. The existing process-wide Ollama gate serializes calls
within one process. Avoid concurrent CLI processes. Optional trusted Match
objects enter through the Python service only. Persist resolved citations,
never excerpt text. Review returns the typed proposal and effective status.
The CLI prints structural metadata only. Revision 0004 adds implementation_plans
with a composite task reference and database guards on immutable content.
See [ADR 0005](adr/0005-planning.md) for the transaction and review boundaries.

## Day 10 repository access

The trusted host supplies an immutable repository policy independent of plans.
Manager.checkout reads a current task, isolates Git metadata, verifies exact
committed objects and copies the intersection of requested and authorized
files only when all requests qualify. It rechecks freshness under a job lock.
Git and filesystem work is synchronous inside this local context manager.
No web route, queue, checkout registry or runtime authority was added.
The workspace is disposable. [ADR 0006](adr/0006-repository-boundaries.md)
defines the trust boundary and [Day 10](specs/day-10.md) describes the manifest.

## Day 11 trusted fixtures

The local sandbox demo invokes a fixed Docker adapter. Creation and actual
kernel controls must both pass before input transfer. The read probe streams
verified bytes to sealed memory files. Writable scratch is a separate tmpfs.
The result contains only bounded control evidence. There is no connection
from approvals, plans, models, the API or workers. No new database objects.
Day 11.1 routes every sandbox call to the private Unix socket of the
factory-sandbox Colima profile. The operator pins its daemon UUID outside
the checkout. The adapter checks that ID, VM name, remapped data root,
architecture, cgroup version and security options before creation. The guest
checks exact UID/GID ranges and all five capability sets before accepting input.
Docker Desktop remains the database and kind engine. No automatic fallback.
See [ADR 0007](adr/0007-execution-sandbox.md).

## Day 12 boundary hardening

A snapshot handoff requires the original active manager instance's snapshot,
exact task binding and revalidated bytes. The Docker preflight additionally
pins the ARM64 config ID and default environment fingerprint. An ephemeral
challenge binds guest markers to the current attach session. Cleanup requires
a matching removal receipt and an empty exact-ID listing. Neither the
challenge nor a development approval authenticates a principal. See
[ADR 0008](adr/0008-adversarial-test-boundaries.md) for limitations.

## Review-only patches

The local CLI resolves a current immutable task through the existing repository
policy and reads a bounded selection from a verified disposable checkout.
A single gated Ollama request returns untrusted edit data. The validator
reconstructs proposed bytes in memory, checks syntax and derives file hashes
and unified diff. No database transaction spans inference. The service
revalidates source and task before committing an immutable proposal.
Review repeats provenance and reconstruction checks. No path connects this
store to the fixed synthetic runner. See [ADR 0009](adr/0009-review-only-patch-proposals.md)
and [Day 13 evidence](specs/day-13.md).

## Authorized bounded tests

```text
Day 13 immutable proposal + fresh synthetic Git snapshot
               ↓ independent revalidation
pricing-v1 plan + operator file → PostgreSQL reservation
               ↓ verified immutable bytes
dedicated Colima → kernel checks → sealed input → fixed harness
               ↓ checked exit, bounded protocol, verified removal
frozen evidence → independent CLI review
```

The Day 11 runner remains fixed and separate. The new local CLI uses shared
isolation and transfer primitives. No public trigger or execution from a task.
See [ADR 0010](adr/0010-bounded-test-jobs.md) and the
[Day 14 lifecycle](specs/day-14.md). Cleanup uncertainty blocks new work.

## Day 15 advisory reviews

The operator CLI verifies task, optional plan, patch and terminal evidence,
then requests a structured local assessment outside the transaction. It
rechecks identity under the job lock and saves immutable evidence and
opinion at revision 0007. Loopback GET routes serve the review workspace.
Only the explicit diff endpoint returns source. See [ADR 0011](adr/0011-review-evidence-and-dashboard.md).

## Day 16 orchestration

LangGraph coordinates existing stage services in a trusted operator process.
In-memory interrupts separate model calls from development decisions. Test
evidence is read-only. The API rechecks a sanitized export and owns no
workflow registry. See [ADR 0012](adr/0012-langgraph-workflow-orchestration.md).

## Day 17 durable pricing workflows

[ADR 0013](adr/0013-durable-checkpoints-and-recovery.md) supersedes Day 16
process-local ownership for the live pricing path. PostgreSQL public tables
hold instances, ownership, commands, operations and events. The isolated
factory_graph_v1 schema holds the native graph checkpoints. The loopback
API reads summaries and never resumes workflows. The old local export is
historical. See [operator procedure](specs/day-17.md).

## Redis, Celery and reliability

The [distributed topology](adr/0014-distributed-workers-and-outbox.md)
and [crash matrix](adr/0015-idempotency-cancellation-and-retries.md)
define the delivery contract. All factory processes share the local database.
A signed PostgreSQL intent precedes every broker publication. A worker must
independently acquire a lease and validate current evidence. Queue credentials
remain in private configuration. Service observations are read-only.

## Integration boundary at 0013

See ADRs 0016–0018. PostgreSQL owns export leases and references, repository
pins, delivery receipts, processing intent and human review candidates.
Redis carries event UUIDs. The local dashboard reads paginated /api/ledger
routes with no-store protection. Only committed references can request
verified redacted content. ADR 0019 replaces webhook ingress with outbound polling. Historical receipts remain available.
No credentials are needed by ordinary CI or probes.

## Day 23 local publication path

The local operator CLI implements ADR 0020. A publication is a separate
operation with a fixed content binding and five bounded lease epochs.
Each attempt must verify the private R2 representation and current main
head. The publisher defaults to a separate PAT with explicit per-command reuse available. No background
process or API can approve or initiate publication. See specs/day-23.md.

## Release gates and operations at 0015

See ADRs 0021–0023. The trusted operator controls release decisions.
Ingress policies select the five factory roles and isolate rollout-demo.
Only Prometheus pod traffic is allowed by the application ingress rule.
Loopback forwarding uses the Kubernetes API. External dependencies remain
host-managed. No blanket application egress isolation is claimed.

### Approval lifecycle
```mermaid
flowchart LR
 Pending --> Approved --> Consumed
 Pending --> Rejected
 Approved --> Revoked
 Pending --> Expired
 Pending --> Superseded
```

### Merge reconciliation
```mermaid
flowchart LR
 Evidence --> Preflight --> Decision --> Intent --> Recheck --> PUT
 PUT --> Readback --> ParentsAndTree --> Verified
 Readback --> Investigation
```

### Kubernetes layout
```mermaid
flowchart LR
 Browser --> Forward --> API
 API --> PostgreSQL
 Publisher --> Redis --> Workers --> PostgreSQL
 Workers --> NativeOllama
 Poller --> GitHub
 API --> R2
```

### Staging lifecycle
```mermaid
flowchart LR
 Build --> Manifest --> Approval --> Dispatch --> Rollout --> Verify
 Verify --> Healthy
 Verify --> Failed
```

### Rollback
```mermaid
sequenceDiagram
 Operator->>Ledger: Confirm healthy build and failed revision
 Operator->>Ledger: Consume exact rollback authorization
 Operator->>Staging: Patch named workload
 Staging-->>Operator: Ready image and HTTP result
 Operator->>Ledger: Fence and record outcome
```

### Metrics
```mermaid
flowchart LR
 Grafana --> Prometheus
 Prometheus --> API
 Prometheus --> Workers
 Prometheus --> Publisher
 Prometheus --> Poller
```

### Trace propagation
```mermaid
flowchart LR
 HTTP --> Intent --> Publisher --> Celery --> Worker --> Result
 API --> Collector
 Publisher --> Collector
 Worker --> Collector --> Jaeger
```

### Log correlation
```mermaid
flowchart LR
 OperationUUID --> JSON
 SpanID --> JSON
 TraceID --> JSON
 TraceID --> Jaeger
```

## Operational data at 0016

### Factory
```mermaid
flowchart LR
 Dashboard --> FastAPI --> PostgreSQL
 Publisher --> Redis --> Celery --> PostgreSQL
 Celery --> Coordinator --> NativeOllama
 Poller --> GitHub
 HostOperator --> R2
 Prometheus --> FastAPI
 Prometheus --> Celery
 Grafana --> Prometheus
 FastAPI --> Collector --> Jaeger
```

### Workflow lifecycle
```mermaid
flowchart LR
 Task --> Plan --> ReviewGate --> Proposal --> PatchGate --> EvidenceGate --> AdvisoryReview
 ReviewGate --> Paused
 PatchGate --> Paused
 EvidenceGate --> Paused
```

### Workflow timeline
```mermaid
flowchart LR
 TaskDecision --> Revision
 Revision --> Workflow
 Workflow --> Events
 Workflow --> Operations
 Workflow --> Deliveries
 Events --> OrderedPage
 Operations --> OrderedPage
 Deliveries --> OrderedPage
```

### Incident lifecycle
```mermaid
stateDiagram-v2
 [*] --> Observed
 Observed --> Observed: deduplicate
 Observed --> Acknowledged: host operator
 Observed --> Resolved: clear
 Acknowledged --> Resolved: clear
 Resolved --> Observed: recurrence
```

### Evaluation
```mermaid
flowchart LR
 Fixture --> Mock --> Score
 Fixture --> Guard --> LocalModel --> Score
 Score --> Report --> SanitizedDigest
 SanitizedDigest --> R2
```

### Inference coordination
```mermaid
flowchart LR
 Client --> AdvisoryLock --> Reservation --> Generation
 Generation --> Done
 Generation --> Ambiguous --> Investigation
```

### Recovery
```mermaid
flowchart LR
 Intent --> Outbox --> Delivery --> Lease --> Checkpoint
 Redelivery --> Fence --> Checkpoint
 Fence --> RejectDuplicate
```

### Backup
```mermaid
flowchart LR
 Inventory --> Dump --> DisposableRestore --> Compare --> Rehearse --> Verify
 FreshDatabase --> Rehearse
```

Release, rollback, metrics and tracing diagrams are in the preceding section.
