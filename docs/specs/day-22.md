# Pull-based GitHub intake

This supersedes the inbound design. No callback, public DNS, tunnel, webhook
secret or GitHub write permissions are required. Use the protected configuration
in day-21.md. Run make github-check once to establish the account and repository
pins and initial main SHA. Subsequent checks preserve the poll baseline.

With development PostgreSQL available, run make github-poll to reconcile one
snapshot into the inbox and outbox. This command performs no publication.
For continuous operation with Redis available use two local terminals.

```sh
.venv/bin/python -m scripts.events worker
```

```sh
make github-watch
```

The foreground watcher polls immediately and waits five minutes after each
cycle. It publishes up to eight due maintenance messages per cycle. Stop
with Ctrl-C. No launch service is installed. On failure the process exits.
Resolve connectivity or rate limiting, verify the pinned account, rotate a
revoked PAT per day-21, then restart. To publish one due record manually use
.venv/bin/python -m scripts.events publish. Use matching publisher and worker
versions. Claims expire after 60 seconds and stop after three attempts.
Investigate exhausted rows manually. Old messages without an attempt cannot
commit. Only a current attempt can record failure or pending_review.

## Snapshot guarantees

GET requests are restricted to the pinned repository and authenticated user.
Scan open issues and open PRs ordered by latest update. The issues endpoint
also returns PRs, which count toward its 100-item cap but are skipped there.
Read up to five pages of 20 per endpoint plus an overflow probe. Reject
overflow, oversized responses and incomplete reads before advancing state.
The first pull includes already open items. Subsequent observations use issue
ID, number, update timestamp and content digest, PR ID, number and head SHA,
or the previous and current main SHA. Input text is untrusted and discarded.
For main observations the stored sender identifies the polling account,
not the commit author. Never infer approval from sender identity.

The durable semantic key suppresses repeated snapshots across restarts.
Up to 64 outstanding intents are allowed. Deferred items are reconsidered
on the next scan if still visible. A poll captures current state only.
It can miss intermediate commits, briefly open items, repeated transitions
and PR edits without a head change. Check freshness before human review.
Historical synthetic deliveries are retained. Polls create no delivery IDs
or signature claims. The dashboard exposes observations and pending candidates.
No task conversion, model invocation, sandbox or publication is authorized.
