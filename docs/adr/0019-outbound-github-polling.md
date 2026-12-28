# Outbound GitHub polling

Supersedes ADR 0018 for intake. The operator chose polling to avoid any
inbound service. Reuse the bounded GET client, PostgreSQL transaction,
semantic uniqueness and fenced maintenance worker. No schema change.
The GitHub connection SHA now records the main polling baseline. Only
polling advances it after initialization. See the Day 22 spec for limits.

```mermaid
flowchart LR
 Watcher -->|HTTPS GET| GitHub
 Watcher --> Snapshot --> Inbox --> Outbox --> Redis --> Worker
 Worker --> Revalidation --> PendingReview
```
