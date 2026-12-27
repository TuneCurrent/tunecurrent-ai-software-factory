# Day 18 — Local distributed operator guide

Use DOCKER_CONTEXT=desktop-linux. See [ADR 0014](../adr/0014-distributed-workers-and-outbox.md).
Start make queue-up and verify make queue-check. Redis 8.2.5 Alpine uses
a digest-pinned image, 127.0.0.1 port 56379, 128 MiB noeviction, container
limit 256 MiB and half a CPU. Preserve the private .factory/redis.conf.
Broker data is disposable. Start make worker in each of two terminals.
Wait for ready. Stop with SIGTERM at an idle boundary. Use make queue-stop
only for the dedicated broker. No service starts at API startup.

For a newly authorized pricing run use make distributed-live once. The
trusted CLI persists an intent. Run make outbox-publisher for up to 16
eligible events. Inspect with .venv/bin/python -m scripts.workflow inspect
followed by the workflow UUID. For a human decision use .venv/bin/python
-m scripts.distributed resume --decision with a command-v1 JSON record
containing a new id, exact checkpoint and decision. Copy the complete gate
and interrupt_id from the verified summary. Choose continue, stop, or supply
with original and patched UUIDs at the evidence gate. Publish again.
Only a separate explicit operator decision advances a human interrupt.

For tests start make db-test-up and make queue-test-up. Run make
distributed-test and stop both test services even on failure. This uses
a temporary database, port 56380 and mock HTTP only. No production key is
required. See [results](../security/day-18-results.md).
