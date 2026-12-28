# Durable, untrusted suggestions

```mermaid
flowchart LR
 Body --> SizeLimit --> HMAC --> JSON --> RepositoryPin --> Policy
```
```mermaid
flowchart LR
 Transaction --> Inbox
 Transaction --> Outbox --> Redis --> Celery --> PATCheck --> Candidate
```
```mermaid
flowchart LR
 Delivery --> DigestConflict --> Reject
 Delivery --> SameDigest --> Replay
 NewDelivery --> SemanticKey --> ExistingEvent
```
```mermaid
flowchart LR
 Candidate --> PendingReview --> Stop
 FutureHumanDecision --> SeparateTaskValidation
```

Delivery and semantic keys are retained indefinitely. Replay protection ends
if records are removed. The logical key includes repository, action and type,
issue identity, timestamp and hashed title/body inputs, PR head or push SHA
pair as applicable. Repeated identical edits in one timestamp can collapse.
Retain numeric references and fixed labels, discard prose, HTML, signature
and raw body. Synthetic markings are provenance hints, never proof of origin.
A candidate can be stale. Check freshness manually before any future decision.
