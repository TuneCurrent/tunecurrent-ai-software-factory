# Conditional private storage

Canonical artifact-v1 JSON uses allowlist-v1 UUIDs, hex digests and fixed
classifications. No free text is admitted. This cannot detect secrets disguised
as valid identifiers. Only the pinned review and evaluation have live adapters.
Use [conditional writes](https://developers.cloudflare.com/r2/api/s3/api/) and
compare downloaded bytes including length before committing. Fencing cannot stop
in-flight requests. Cancellation may leave an orphan for inspection.

```mermaid
flowchart LR
 Review --> Verification --> Summary --> Reservation --> ConditionalPUT --> GET --> FencedReference
```
```mermaid
flowchart LR
 PUT --> Crash --> LeaseExpiry --> Reclaim --> GET --> Compare --> Commit
```
