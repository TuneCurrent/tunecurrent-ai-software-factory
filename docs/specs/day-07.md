# Day 7 · Local vector retrieval

## Image selection and preservation

The upstream pgvector/pgvector:0.8.2-pg17-trixie manifest advertised linux/arm64
and linux/amd64. Its Debian userspace differs from the existing Alpine cluster.
The factory instead builds tunecurrent-factory-postgres:17.12-vector0.8.2
from the original multi-architecture postgres:17-alpine digest
`sha256:84962f84a57fd2e6333de040999ad81cb6497e10bbf428579955fec06c5db325`.
The [Dockerfile](../../deploy/postgres/Dockerfile) pins
[pgvector v0.8.2](https://github.com/pgvector/pgvector/tree/v0.8.2) by archive
checksum. Only the compiled extension installation is copied to the runtime.
Build tools come from Alpine repositories. The final image is built locally.

For existing data, before changing containers, verify the base digest, PG_VERSION,
mount name and creation time, data directory, UID/GID and architecture. Record
the Alembic revision, table counts and representative IDs. Preserve .factory/db.env.
Stop writers. Use the [Day 6 backup procedure](day-06.md#backup-and-recovery)
and restore the dump to a clean db-test instance using the new build. Compare
records before migration. In the disposable database run

```sh
docker compose --env-file .factory/db.env exec -T db-test psql -U factory -d factory_test -v ON_ERROR_STOP=1 -c "CREATE EXTENSION IF NOT EXISTS vector VERSION '0.8.2'; SELECT extversion FROM pg_extension WHERE extname='vector';"
```

Run make db-test for fresh and populated upgrade coverage. If any compatibility
check differs, stop and obtain approval for logical migration to separate
storage. Never mount the original data under an unverified server. When all
checks pass, run make db-up, recheck the original volume and history, then
make db-migrate and make db-check. Do not regenerate missing credentials.
Revision 0002 adds the extension and two tables. An explicitly authorized
downgrade to 0001 drops the retrieval tables and retains the shared extension.
Keep the compatible image for recovery. Never downgrade automatically.

## Recorded rehearsal and deployment

On ARM64 both images reported PostgreSQL 17.12, Alpine 3.25.1, PG_VERSION 17,
UID/GID 70 and /var/lib/postgresql/data. The postgres and entrypoint SHA-256
hashes matched byte for byte. The original server lacked vector. A new private
custom dump (.factory/day7-before.dump) restored into tmpfs with revision 0001,
one completed job, one completed run and four events. Job and run UUIDs matched.
The extension test returned cosine distance 1 for orthogonal vectors. The
restored copy upgraded to 0002 with no schema drift before development changed.

The development container was replaced using the tested image. Its named
tunecurrent-factory-db_factory_data volume retained creation time
2026-12-25T20:48:50Z. After migration and restart the same job and run IDs,
states and four events remained. Alembic check found no new operations.
Ports 55436 and 55437 remain loopback only, with 384 MiB and 0.75 CPU per service.

## Library and demo

- Revision validates owner/name and full SHA syntax. read_file opens only a
  named regular file under an approved trusted root, rejecting symlinks.
  chunk accepts explicit bytes, preserves UTF-8 and reports one-based inclusive
  ranges. Defaults are 1,000 characters with up to one overlap line. Limits are
  256 KiB per file, 4,096 characters per chunk, 32 overlap lines and 256 chunks.
  Long lines are rejected. Overlap shrinks as needed for forward progress.
- index(session, revision, batch) owns a transaction on an idle async session
  for 1–256 chunk/embedding pairs. search(session, revision, query, top_k)
  uses the caller's read session and returns up to 20 attributed matches,
  default five. See [ADR 0003](../adr/0003-vector-provenance.md).
- make retrieval-demo uses synthetic SHAs and fixture:topics-v1. For the
  restore-a-job fixture, docs/storage.md lines 1–2 scored 0 and docs/dashboard.md
  line 1 scored 1. Other repository and revision matches stayed isolated.
  Four vectors survived restart. Replaying produced identical IDs and distances.
  This verifies database ranking only. No semantic quality was measured.

## Optional embedding provider

Only qwen4:latest was installed during verification. No embedding model was
downloaded. After explicit user approval and a free-space check, the optional
[all-minilm:22m](https://ollama.com/library/all-minilm:22m) installation is

```sh
OLLAMA_HOST=127.0.0.1:11434 ollama pull all-minilm:22m
```

This is separate from setup, CI and the demo. OllamaEmbedding.embed uses local
POST /api/embed, one input, truncation disabled, 2 s connect, 20 s read,
30 s overall HTTP budget and a 64 KiB response cap. It shares the local
inference slot with generation. No retries, redirects or proxy inheritance.
The adapter requires the exact model tag and one finite nonzero 384-vector.
Token limits can still reject large chunks. Live model behavior is unverified.

## Validation

137 offline tests, eight real PostgreSQL tests and 23 frontend tests passed.
The original six job cases retain their 0001 fixture and assertions. The
fixture migration target is pinned because head advanced. Two additional
cases use fresh databases on db-test only and check empty-to-head and
populated 0001-to-head paths, schema drift, isolation, ordering, replay,
mismatches, constraint violations and rollback. Stop the disposable service
after testing to release its temporary databases. No production data is read.
