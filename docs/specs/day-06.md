# Day 6 · Durable job history

## Operation

Follow the [quick start](../../README.md#durable-job-history). The dedicated
tunecurrent-factory-db Compose project binds PostgreSQL 17 Alpine to
127.0.0.1:55436. Each service has a 384 MiB limit, 0.75 CPU, 48 MiB shared
buffers and at most 20 connections. Development stores data on the named
factory_data volume. The db-test profile uses port 55437 and tmpfs only.

make db-init generates distinct random passwords once in .factory/db.env
with restrictive permissions. Keep the file private and backed up separately.
Settings load that file, then .env, then environment overrides. Use the defaults
in .env.example for Compose. FACTORY_POSTGRES_PASSWORD is the application
credential. FACTORY_TEST_PASSWORD is reserved for the separate test service.
Do not print Compose configuration, credentials or connection URLs. Changing a
password file does not rotate credentials on an initialized volume. If login
fails, recover the original credentials and verify port and database first.

Only Alembic changes schema. Use make db-migrate for upgrade head and
make db-check to compare the schema with SQLAlchemy metadata. Check the
revision with `.venv/bin/alembic current`. Revision 0001 has no predecessor.
Only with explicit approval and a verified backup, `.venv/bin/alembic downgrade base`
drops all three history tables and their data. No startup or CI downgrade runs.

## Backup and recovery

From the repository root on a trusted host, with the development DB running

```sh
umask 077
backup=".factory/factory-$(date +%Y%m%d-%H%M%S).dump"
docker compose --env-file .factory/db.env exec -T db pg_dump -U factory -d factory -Fc > "$backup"
docker compose --env-file .factory/db.env exec -T db pg_restore -l < "$backup"
```

Keep a protected copy off the machine. Restore only trusted archives into a
new empty database. For a disposable rehearsal use a fresh db-test service
with no other test users. Stop it only when its temporary data can be lost.

```sh
make db-test-up
docker compose --env-file .factory/db.env exec -T db-test pg_restore --exit-on-error --no-owner -U factory -d factory_test < "$backup"
docker compose --env-file .factory/db.env exec -T db-test psql -U factory -d factory_test -c 'SELECT count(*) FROM jobs'
make db-test-stop
```

For actual recovery, stop writers, provision a separate persistent database,
restore there, verify revision, counts and event history, then switch the
application settings and restart. Preserve the original volume. Never run
volume pruning or down with volume removal as a recovery step.

## Contract

| Request | Result |
| --- | --- |
| POST /api/jobs | 201 queued job with job_created event |
| GET /api/jobs | Newest first, UUID descending as tie breaker |
| GET /api/jobs/{job_id} | Job snapshot |
| POST /api/jobs/{job_id}/runs | 201 queued attempt, no request body needed |
| GET /api/jobs/{job_id}/runs | Attempts in increasing number order |
| GET /api/jobs/{job_id}/events | Oldest first, UUID ascending as tie breaker |
| POST /api/runs/{run_id}/transitions | Updated run and atomic job/event changes |

All lists return arrays. Limit defaults to 25 (1–100), offset to 0 (0–100000).
Job title and description are required after trimming, up to 200 and 4000
characters. Optional repository is owner/name up to 255 characters. Send
`{"status":"running"}` or for example `{"status":"failed","error_code":"TEST_FAILED"}`.
Error codes are optional only on failure, uppercase ASCII letters, digits
and underscores starting with a letter, maximum 48 characters. Never include
prompts, credentials, output or logs. Text limits do not detect secrets.

Success is 200 unless indicated. Nonlocal callers receive 403, missing records
404, state or integrity conflicts 409, invalid input 422 and database failures
503. API health and readiness stay process-local. No API execution, scheduling,
browser job integration or public deployment is included.

## Evidence

On PostgreSQL 17.12 the empty development database upgraded to 0001 and
Alembic reported no drift. A completed job, one run and four events survived
independent API and DB restarts and a restore into disposable storage. With
PostgreSQL stopped, job reads returned 503 and both probes returned 200.
Offline Python checks passed 90 tests. Six opt-in PostgreSQL cases migrated
new schemas and tested sorting, history, conflicts, constraints, rollback
and cancellation. The test service is stopped after use. CI runs it through
Compose with fresh job-local credentials.
