# Day 12 security evaluation

## Counting method

Each newly collected pytest parameter or standalone test counts once.
The 85 new cases comprise 79 offline and six isolated PostgreSQL cases.
A denial prevents an invalid request or rejects an invalid transcript.
Detection records a failure or interruption without assuming recovery.
Allowed cases preserve legitimate data flows or verify canary confinement.
These categories are exclusive. All 85 assertions passed. Earlier regression
cases and repeated live runs are independent corroboration, excluded from
the 85. Test names resolve using the [matrix](day-12-threat-matrix.md).

| Test reference | Cases | Denied | Detected | Allowed | Failed |
| --- | ---: | ---: | ---: | ---: | ---: |
| P test_untrusted_context | 6 | 0 | 0 | 6 | 0 |
| P test_injected_draft | 10 | 10 | 0 | 0 | 0 |
| P test_task_override | 6 | 6 | 0 | 0 | 0 |
| P test_planning_canary, S test_input_canary, S test_output_canary | 3 | 0 | 0 | 3 | 0 |
| S test_manifest_attack | 15 | 15 | 0 | 0 | 0 |
| DB test_handoff_boundary | 6 | 6 | 0 | 0 | 0 |
| S test_runtime_tamper | 12 | 12 | 0 | 0 | 0 |
| S test_image_tamper | 8 | 8 | 0 | 0 | 0 |
| S test_protocol_denial | 4 | 4 | 0 | 0 | 0 |
| S test_recovery_matrix | 15 | 0 | 15 | 0 | 0 |
| **Total** | **85** | **61** | **15** | **9** | **0** |

Untested within the new case list: 0. Five broader threat classes below
remain outside the measured set. Denied inputs include attempted authority
changes. The six natural-language cases instead preserve readable content
while checking unchanged system instructions, grants and Docker arguments.

## Canary observations

| ID | Permitted internal surfaces | Checked external surfaces | Exact hits |
| --- | --- | --- | ---: |
| C1a | Task objective, retrieval text, request body and mocked invalid output | Request repr, exception text and repr, validated proposal | 0 |
| C1b | Temporary synthetic workspace, encoded stream and simulated adapter error | Manifest repr, fixture argv, successful and error result JSON | 0 |
| C1c | Test pipe input and simulated stderr echo | Capture metadata repr, no successful transcript | 0 |

Each test also checks captured stdout, stderr and recorded log data. The
harness generates fresh markers and reports only a leak count on failure.
C1b substitutes the Git reader so no marker enters Git. The fake guest in
C1c copies pipe data without executing it. Raw model output and guest text
are excluded from results by construction. This is a literal containment
check, not discovery or universal redaction. Never submit actual credentials.

## Measured containment and preservation

Both make sandbox-demo and make sandbox-live passed on the pinned
factory-sandbox ARM64 VM. The live pytest target ran one suite in 6.85 s.
Nine runs per target included two scratch runs. All 18 returned verified
kernel checks, observed termination and verified removal. No extra workload
IDs were needed. No real source or canary went into the live engine.

| Workload | Observed in both runs |
| --- | --- |
| hello | Exact challenge-bound transcript, exit 0 |
| cpu_spin | Two-second deadline, kill requested, exit 137 observed |
| memory_pressure | Docker OOMKilled, exit 137, no host kill request |
| process_pressure | Bounded creation reached EAGAIN and children were reaped |
| output_flood | 1024 combined bytes retained as a count, truncation flagged despite exit 0 |
| network_probe | No route to the documentation address |
| read_only_probe | Sealed input and root writes denied, source hashes matched afterward |
| scratch_probe twice | Empty start each time and ENOSPC at 2 MiB |

The sandbox engine ended with no containers or volumes and only default
networks. Its pin checksum matched. The desktop-linux default, PostgreSQL
container and volume, both kind node IDs and mounts, four backup checksums
and database credential file checksum matched baseline. No development
migration, model invocation, download or cluster operation was required.

make check passed Ruff, strict mypy and 428 offline tests. The 24 skips
ran separately as 23 PostgreSQL cases and one opt-in live suite. The first
expanded DB run exhausted its 192 MiB tmpfs. The fixture now drops only its
own fresh UUID database after disposal on the same isolated connection.
All 23 passed on rerun without enlarging storage. Alembic 0004 had no drift.
make repository-demo, 23 frontend tests and production build passed.
Total ordinary regressions: 474. Live acceptance is separate.

## Ranked untested classes and next steps

1. **High — hostile code, kernel compromise and side channels.** Before
   any general execution milestone, require independent runtime review and
   stronger isolation. Day 13 must treat generated patches only as data.
2. **High — malicious operator, daemon or in-process attacker.** The
   registry, pin, labels and guest challenge assume trusted software. Before
   multi-user operation isolate these privileges and authenticate principals.
3. **High — adaptive injection, unknown secrets and transformed leakage.**
   Day 13 must bound and independently inspect proposed edits, avoid raw
   diagnostics and require human review. Evaluate semantic attacks and
   transformed canaries separately before any automatic publication.
4. **Medium — real daemon loss, host crash and storage remnants.** Faults
   here were simulated. Before persistent scheduling, rehearse crash recovery
   in an expendable VM and add operator-audited reconciliation.
5. **Medium — concurrent replacement after the check.** Byte checks capture
   a point in time. Day 13 must rebind revision, commit and path hashes at
   patch creation and again before review or application. Never assume a
   prior check grants ongoing authority.

For missing cleanup evidence, stop new work. On the pinned engine inspect
only the exact run UUID name, full container ID and matching ownership label.
If any identity differs, preserve the resource for operator investigation.
An interrupted cleanup may have no result. Require operator authorization
before manual removal. Never prune, use prefix deletion or fall back to Desktop.
