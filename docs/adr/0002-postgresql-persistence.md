# ADR 0002 · PostgreSQL transactions for local job history

Accepted on Day 6.

Use native PostgreSQL via Compose so development and CI exercise the same
row locks, constraints and transaction behavior. The development volume
survives container restarts. Tests use a separate database, credentials,
loopback port and temporary filesystem. No cluster dependencies are required.

FastAPI creates a lazy async SQLAlchemy engine per process. A function-scoped
dependency owns one transaction per request and commits before a success
response leaves the handler. Exceptions and cancellations unwind the transaction
and close the session. Other callers of Jobs must own their own transaction.
The pool allows three connections plus one overflow. Database outages affect
job endpoints only. Alembic owns all schema changes.

A queued job receives an explicit first attempt. Lock the job FOR UPDATE
before allocating max(attempt_number)+1 or locking the selected run. Re-read
the locked state before validation. The job mirrors its latest run. Record
job_created, run_created and transitioned events in the same transaction.
A partial unique index permits one active attempt per job and a composite
foreign key keeps each event's run on its own job.

Queued runs can start or cancel. Running runs can complete, fail or cancel.
Terminal runs never reopen. Only a failed or cancelled job permits a new
manual attempt. Completed jobs stay closed. No retries occur automatically.
Competing terminal writes serialize, so only one can succeed. No idempotency
key or task dispatch exists yet. Re-read history before resubmitting after a
lost response. Offset pagination can shift during concurrent inserts.
