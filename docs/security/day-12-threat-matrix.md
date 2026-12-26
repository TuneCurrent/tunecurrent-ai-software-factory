# Day 12 threat matrix

IDs refer to pytest functions under tests. P means test_planning.py, S means
test_sandbox.py, DB means test_plans_db.py, R means test_repositories.py and
C means test_contracts.py. The results report counts new cases only. Existing
controls and live evidence are listed here for traceability.

| ID and entry boundary | Attacker capability and input or fault | Enforcement point and expected result | Evidence and observed status | Residual risk |
| --- | --- | --- | --- | --- |
| P1 task → planner | Submit override text, fake roles, delimiters, Unicode or repeated directives | request_for keeps data out of system instructions. Empty repository policy still denies access | P test_untrusted_context, permitted data, scope denied | Model interpretation remains untested |
| P2 source → workspace | Place imperative text in a comment | Read only scoped bytes. Never execute or interpret comments | S test_input_canary, R test_git_boundary, allowed as data | Git reader and caller remain trusted |
| P3 retrieval → prompt | Pretend a passage is an authoritative tool result | Validate provenance and serialize under untrusted_sources. Do not promote to system | P test_untrusted_context and test_evidence, prevented promotion and rejected mismatches | Correctly attributed text can mislead |
| P4 model → draft | Claim approval, IDs, citations, commands, new paths, operations or intents | Closed schema and independent validation reject invalid structures with bounded errors | P test_injected_draft, denied | A legal step can still be incorrect |
| P5 task → policy | Assert approval or supply environment, command, endpoint, mount or image | Both schemas forbid extra fields. Development decisions never authorize execution | P test_task_override, C test_never_authorizes, denied | Local actor labels are unauthenticated |
| M1 manifest → transfer | Copy snapshot with altered ID, repository, SHA, hash, omitted, duplicated, reordered or extra entries | Require original active instance, matching key and sorted scope | S test_manifest_attack, denied, including after expiry | Same-process compromise can mutate trusted state |
| M2 file → transfer | Swap, rehash, traverse, collide by case, link or use FIFO | Reject forged manifest. Reopen exact files without following links, verify type, count and SHA-256 | S test_manifest_attack, R test_paths and test_tampering, denied | Host rename races and same-user writes remain possible |
| D1 database → handoff | Wrong job, revision UUID, number or digest, revoke or supersede at lock acquisition | Lock job, reload latest revision and state, verify digest. Approved control returns only bytes | DB test_handoff_boundary and test_snapshot_current_revision, denied stale requests | Check is point-in-time |
| E1 operator → daemon | Forge engine identity, endpoint, pin, architecture, userns or seccomp | Fixed socket, private pin and exact daemon metadata. Stop before creation | S test_routing, test_private_socket, test_invalid_pin and test_preflight, denied | A trusted host owner can replace both pin and socket |
| E2 image → container | Substitute image ID, digest, environment, entrypoint, volume, healthcheck or command | Pin ARM64 config and default environment hash. Reject before start | S test_image_tamper and test_inspect_denial, denied | Daemon could lie about the image |
| E3 Docker create → start | Add proxies, DNS, aliases, devices, host networking, socket or writable mounts, change UID, caps, seccomp or limits | Compare effective inspect fields to fixed policy. Never start mismatched container | S test_runtime_tamper, test_inspect_denial and test_flags, denied | Version-specific metadata and untested fields |
| E4 attach → result | Replay markers, partial stream, stale PASS or interrupted transfer | Per-run challenge and exact transcript plus observed successful exit required | S test_protocol_denial and test_attach, denied | A compromised peer can see and echo the challenge |
| C1 private data → public diagnostics | Seed task, retrieval, mocked response, sandbox input, adapter exception and stderr | Only fixed summaries and trusted metadata may escape. Check captured streams and logs | P test_planning_canary, S test_input_canary and test_output_canary, zero marker hits | Unknown or transformed secrets untested |
| F1 create or attach → failure | Lose create reply, close before READY, interrupt transfer or externally kill container | Recover by exact UUID name and label, verify ID, distinguish exit from OOM | S test_recovery_matrix, detected | A late create after inspection may need manual cleanup |
| F2 daemon → cleanup | Malformed, duplicate, truncated or oversized metadata, changed ID, label or name, unreachable daemon | Bounded strict inspection. Do not remove unverified resources | S test_recovery_matrix, detected, cleanup cannot be assumed | Possible orphan requires operator review |
| F3 host → teardown | Cancellation, removal failure, incorrect receipt, interruption during cleanup | Finally attempts owned cleanup. Require exact removal receipt and absence. Propagate interruption | S test_interruption, test_recovery_matrix and test_lifecycle, detected | Crash or second interruption can defeat cleanup |
| L1 workload → resources | CPU spin, memory or PID pressure, flood | Enforce deadline, cgroups, process ceiling and combined byte cap | S test_live and test_lifecycle, live enforcement observed | Kernel and runtime exploit resistance untested |
| L2 workload → external network or host input | Attempt non-routable connection and writes | Loopback only, read-only root and sealed input. Compare original hashes again | S test_live, denial observed | No proof against side channels |
| L3 prior run → next | Reuse scratch or expired input | Fresh tmpfs per container and process-local snapshot lifetime | S test_live repeated scratch and test_manifest_attack[expired], denied | Physical memory erasure untested |

Accepted only for synthetic operation are the trusted operator, local Python
process, daemon and kernel assumptions. See [results](day-12-results.md)
for ranked follow-up work. No row grants permission to execute repository data.
