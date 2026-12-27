# ADR 0015 — Reconcile before repeating work

Use a workflow UUID for the thread, a command UUID for a single signed
decision, UUIDv5 for its outbox event and logical advance, a stored message
UUID and fresh delivery UUIDs. Each inference reservation has its own ID.
The existing Day 16 deterministic review operation UUID also identifies
the immutable review by design. Its checksum and the input digest are
checked independently. A duplicate identity with changed content fails.

```mermaid
sequenceDiagram
 participant Operator
 participant DB as PostgreSQL
 participant Publisher
 participant Redis
 Operator->>DB: Commit signed command and outbox event
 Publisher->>DB: Lock eligible intent and commit bounded claim
 Publisher->>Redis: Publish JSON reference
 Publisher->>DB: Conditional publication marker
 Note over Publisher,Redis: A lost marker permits duplicate delivery
```

```mermaid
sequenceDiagram
 participant A as Worker A
 participant DB
 participant B as Worker B
 A->>DB: Acquire epoch n
 A->>DB: Persist interrupt and release
 Note over A: Process exits
 DB->>DB: Operator binds decision to checkpoint and interrupt
 B->>DB: Acquire later epoch and verify signed decision
 B->>DB: Lock ownership during each protected write
 A--xDB: Stale epoch rejected
```

```mermaid
stateDiagram-v2
 Pending --> Publishing
 Publishing --> Published
 Publishing --> Retry: broker failure
 Retry --> Publishing: eligible and budget remains
 Retry --> Exhausted: budget spent
 Published --> Completed
 Published --> Investigation: uncertain effects
 Pending --> Cancelled
 Published --> Cancelled: operator wins lock
 Published --> Investigation: cancellation during inference
```

```mermaid
flowchart TD
 All[Factory generation] --> Local[Process semaphore]
 Local --> DB[Short serialized PostgreSQL admission]
 DB -->|existing active| Wait[Bounded wait]
 DB -->|ambiguous| Stop[Operator investigation]
 DB -->|free| Reserve[Commit active slot]
 Reserve --> Ollama
 Ollama -->|verified response| Done[Close matching slot]
 Ollama -->|unknown| Stop
```

The publisher alone retries transient publication failures. Three total
attempts with 1 and 2 second exponential delays plus up to one second jitter,
capped at 30 seconds within a 120 second automatic window. A separate
explicit recovery dispatch can reconcile a lost published message. Never
redrive an ambiguous model operation. Revision 0010 stores immutable
cancellation identity and bounded failure observations per publication.
The cancellation transaction locks ownership before the instance, advances
the epoch, marks pending intents cancelled, preserves artifacts and records
the decision. Completed workflows reject cancellation. Heartbeat loss
cancels local work. HTTP cancellation cannot prove remote computation stopped.

| Interruption | Durable evidence and recovery |
|---|---|
| Command committed before publish | Eligible outbox row. Publish the original identity. |
| Published before marker | Claim can expire. Deduplicate against PostgreSQL. |
| Delivery before reservation | No authorized side effect. Validate intent and acquire a fresh epoch. |
| Reservation before checkpoint load | Let the lease expire and inspect the checkpoint. |
| Worker stops during ownership | New owner fences stale writes and verifies all prior receipts. |
| Review reservation before dispatch | Dispatch marker commits before the HTTP request. If present, assume uncertainty. |
| Dispatch before response | Active or ambiguous slot blocks inference. Investigate. |
| Response before artifact | Dispatched receipt without a review requires investigation. Never regenerate automatically. |
| Artifact before checkpoint | Completed operation and review commit together. Verify and reuse under a new epoch. |
| Checkpoint before acknowledgment | Reconcile signed history, command and terminal state. No second inference. |
| Acknowledgment before outbox reconciliation | Inspect durable outcome. Explicitly reconcile lost transport only with safe receipts. |
| Cancellation versus completion | Ownership row orders both. Preserved committed artifacts remain read-only. |

See ADR 0013 for checkpoint fencing and crash sequence and ADR 0014 for
the complete topology. PostgreSQL transactions cannot commit an Ollama
request atomically. Neither a broker acknowledgment nor a saved checkpoint
guarantees exactly-once external execution.
