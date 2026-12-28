# Independent metadata authority

```mermaid
flowchart LR
 PAT --> Account --> Allowlist --> PinnedRepository --> Metadata
```
```mermaid
flowchart LR
 Revocation --> Unavailable --> OperatorReplacement --> Verification --> Restart
```
Explicit GET only with no proxy inheritance, redirects, refresh or fallback.
An exact repository name plus numeric pin never grants checkout, execution or
publication rights. First successful verification establishes the pin.
