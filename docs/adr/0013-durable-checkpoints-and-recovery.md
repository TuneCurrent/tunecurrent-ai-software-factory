# ADR 0013 — Durable local pricing workflow

Use LangGraph 1.3.6 and langgraph-checkpoint-postgres 3.3.0. Revision 0008
installs the pinned ten migration steps in factory_graph_v1. Ordinary indexes
on the new empty tables replace concurrent builds inside the transaction.
The migration restores public search_path. Runtime never calls setup.
Alembic compares all public tables. Check the isolated schema separately
against the pinned migrations before changing saver versions.

```mermaid
flowchart LR
 CLI --> Auth[OS file ownership and signed command]
 Auth --> Lease[PostgreSQL lease]
 Lease --> Graph[Pricing StateGraph]
 Graph --> Saver[AsyncPostgresSaver]
 Saver --> Checkpoints[(factory_graph_v1)]
 Graph --> Services[Existing evidence checks and advisory review]
 Services --> Ledger[(public ledger and immutable records)]
 Dashboard --> API[Loopback GET]
 API --> Ledger
 API --> Checkpoints
```

Thread ID equals workflow UUID. The root checkpoint namespace is empty inside
the versioned schema. Graph pricing-v1 accepts workflow-v1 and command-v1.
UUIDv5 operation IDs retain the Day 16 version, revision, digest and stage.
JSON-only json1 and interrupt1 blobs allow typed decisions and one Interrupt.
Native checkpoint JSON retains versions, parents, branches and metadata.
A SHA-256 fingerprint covers all three per-thread checkpoint tables, including
pending writes. It detects accidental changes. A database superuser remains
trusted. No pickle fallback. Only the local synthetic pricing reuse path can
enter durable execution. No fresh plans, fresh patches, permits or dispatch.

```mermaid
sequenceDiagram
 participant A as Owner A
 participant DB as PostgreSQL
 participant B as Owner B
 A->>DB: Acquire epoch 1
 A->>DB: Renew every 5 seconds
 B->>DB: Acquire during lease
 DB-->>B: Denied
 Note over DB: 30 seconds without renewal
 B->>DB: Lock row and acquire epoch 2
 A->>DB: Attempt write with epoch 1
 DB-->>A: Rejected
```

Expiry cannot prove a process stopped. Serialize on the ownership row and
compare owner, epoch and server expiry in the mutation transaction. When both
are needed, lock job before ownership, then workflow instance. Renew in a
separate task. Task failure cancels local work but cannot guarantee Ollama
stopped. Never hold that lock while generating. SQLAlchemy uses asyncpg.
The separate psycopg pool has 1–2 connections, 3 s connect and lock timeouts,
4 s checkout, 10 s statement timeout. Both saver upserts use the pinned
pipeline cursor hook. It locks the public lease inside the same psycopg
transaction as the writes and fingerprint. Reaudit this internal hook before
any dependency upgrade. The CLI does not expose saver administrative methods.

```mermaid
sequenceDiagram
 participant G as Review node
 participant DB as PostgreSQL
 participant R as Recovery process
 G->>DB: Commit dispatched marker
 G->>G: Single local inference
 G->>DB: Commit immutable review and completed operation
 Note over G: Acceptance fault exits before graph write
 R->>DB: Take new epoch after expiry
 R->>DB: Compare task, grant, evidence, operation and review
 R->>DB: Record reuse and advance checkpoint without inference
```

The graph and application use separate transactions. Graph lag is expected.
Before reservation, normal validation suffices. Review reservation and
dispatch marker commit together before inference. An unresolved dispatch,
including response loss before persistence, requires investigation. There
is no exactly-once guarantee for the external model. A completed receipt
allows readback only. Applied history reconciles an interrupted command
without repeating it. Terminal records allow inspection only.

```mermaid
stateDiagram-v2
 [*] --> Owned
 Owned --> Waiting
 Waiting --> Recovering: authenticated CLI
 Recovering --> Waiting: same interrupt, no decision
 Recovering --> Owned: exact signed decision
 Owned --> Investigation: ambiguous dispatch
 Recovering --> Blocked: stale or conflicting inputs
 Owned --> Cancelled: operator stop
 Owned --> ReviewOnly: verified review
 ReviewOnly --> [*]
```

The local operator is a trusted OS account with a private 0600 key.
HMAC binds the command UUID, exact checkpoint, gate, revision, artifact and
state digest. The account, checkout and PostgreSQL service are trusted.
Same-user processes can read the key. There is no remote identity provider.
Reject conflicts and wrong gates. Commands progress from accepted to applying
to applied only after checkpoint history confirms consumption. Rejected or
unresolved outcomes grant nothing. Bound active workflows at 16 and events
at 128 per workflow. Exhaustion fails closed and requires manual review.
