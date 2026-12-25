# Day 3 · Async local generation

Provide typed nonstreaming generation independent of API probes. Restrict the
origin and model, enforce output budgets and a 1 MiB identity response limit,
and release the single process slot on every exit. See [contract](../OLLAMA.md#day-3-client).

Baseline make check passed 14 tests. Final make check passed 49 including
35 new offline cases covering payloads, strict parsing, metrics, endpoint
restrictions, sanitized failures, no retries, serialization across clients,
queue timeout, both cancellation paths, recovery and disconnected probes.

Day 2 CI succeeded. make ollama-check confirmed 0.40.21 and qwen4:latest.
ollama ps was empty. memory_pressure -Q reported 81% free but sysctl
vm.swapusage reported 14,503 MiB used. Skipped live generation as a precaution.
This snapshot does not establish active swap traffic. No Day 3 latency or
throughput measurement was taken. No deployment or networking changes.
