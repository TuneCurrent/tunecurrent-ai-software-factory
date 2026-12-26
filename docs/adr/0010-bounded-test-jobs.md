# ADR 0010 — Single-use operator permits for pricing tests

Accepted. Both live pricing controls passed their expected outcomes on the
pinned engine. Distinct permits were consumed and both records survived a
factory database restart. See [evidence](../security/day-14-results.md).

A reviewed change and a task decision cannot grant process authority.
Use a local, owner-only permit outside the repository. Bind its random
authorization UUID and expiration to a job UUID and SHA-256 of the complete
execution plan. The factory provides no permit issuance command. Neither
task input nor a job request chooses an executable, environment or limits.

Store the consumed permit in the same PostgreSQL row as the reservation.
A row lock, unique permit ID and unique partial index serialize consumption.
The commit moving pending to preparing spends the permit, including when
the client loses the commit response. Never retry the process automatically.
A separate transaction-scoped advisory lock on a dedicated connection
excludes recovery during normal operation. Loss of the lock cannot free
the durable reservation. An uncertain terminal record keeps the slot blocked.

Use the existing read-only snapshot manager and reconstruct one exact
content-addressed module in memory. Only the known original and correction
are eligible. This unusually narrow allowlist permits a simple in-guest
harness. Never generalize its same-interpreter trust to arbitrary generated
code. A broader workload needs a new threat model and independent grader.

A database trigger freezes terminal evidence and enforces phase edges.
Review checks canonical content, binding, permit and evidence integrity.
Hashes detect inconsistency, not privileged forgery. An isolated operator
account, factory code, PostgreSQL, daemon, kernel and pinned image remain
trusted. The file protocol cannot authenticate other users of the same
account. Changing a definition requires preserving its version for review.
