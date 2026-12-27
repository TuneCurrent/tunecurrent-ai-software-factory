# ADR 0014 — PostgreSQL intent, Redis transport and Celery consumers

PostgreSQL is authoritative. Revision 0009 adds workflow_outbox,
workflow_deliveries, factory_inference and factory_workers. LangGraph owns
graph progression. Celery 5.6.3 uses redis-py 5.3.1 and two independent solo
processes with concurrency and prefetch one. Each delivery opens its own
event loop, SQL pools and HTTP client. No inherited connections or result
backend. Remote control and gossip are disabled. Only factory.advance is
registered. No sandbox queue exists. Maintenance is reserved and unconsumed.

```mermaid
flowchart LR
 CLI -->|atomic intent and decision| DB[(PostgreSQL)]
 DB --> Publisher
 Publisher --> Redis
 Redis --> W1[Worker 1]
 Redis --> W2[Worker 2]
 W1 --> Lease
 W2 --> Lease
 Lease --> Graph[LangGraph]
 Graph --> DB
 Graph --> Slot[Global inference reservation]
 Slot --> Ollama
```

A per-workflow signed, versioned JSON envelope references immutable IDs.
The consumer compares it against the stored body and signature before
ownership. One transaction accepts intent and inserts an outbox event.
A publisher locks one eligible row with SKIP LOCKED, commits a 20-second
claim and sends outside the transaction. A conditional marker cannot
overwrite a completed delivery. A lost marker can cause duplicate sends.
Late acknowledgment, worker loss rejection and a 420-second visibility
timeout do not prove exactly-once effects. A solo worker uses cooperative
300-second asyncio cancellation. No prefork soft or hard kill is assumed.
Reconnect and publisher pools are bounded. Admission caps active workflows
at 16, outstanding dispatches at 64 and delivery observations at 16 per event.

All native OllamaClient generation including legacy direct CLI calls
takes a PostgreSQL reservation inside the process semaphore. The durable
slot is independent of workflow leases. A short transaction with advisory
lock 180001 serializes admission. A normal response closes only its own row.
Transport uncertainty blocks successors. A killed process can leave an
active reservation indefinitely. Inspect locally before manual reconciliation.
All production processes must use the same configured database. Independent
applications can bypass this factory boundary by calling native Ollama.
