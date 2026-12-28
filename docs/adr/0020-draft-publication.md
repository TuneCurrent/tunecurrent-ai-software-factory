# Explicit single-patch publication

Keep the polling client GET-only. A separate CLI accepts one operator-reviewed
music patch, never an arbitrary repository, URL, ref, command or file. The
binding digest identifies the decision and must be confirmed by the operator.
It is public metadata, not authentication. The local operator account and
protected credential are trusted. There is no worker or HTTP trigger.

The GitHub adapter uses [Git trees](https://docs.github.com/en/rest/git/trees),
[commit objects](https://docs.github.com/en/rest/git/commits),
[references](https://docs.github.com/en/rest/git/refs) and
[draft pull requests](https://docs.github.com/en/rest/pulls/pulls).
A fixed timestamp, service identity with non-deliverable email, message,
parent and independently computed tree give one expected commit. Git SHA-1
is used solely for Git object interoperability. SHA-256 binds the review.
Repository policy requiring signed commits may prevent creation. Never relax it.

A local ledger records the last dispatched stage before each POST. No DB lock
spans HTTP. Each write checks the claim epoch, expiry, phase, review, repository
pin and artifact reference. Content-addressed objects can be looked up before
creation. A missing branch or draft after an ambiguous POST requires investigation.
Never retry those writes blindly. Cancellation cannot recall a dispatched
request. Review partial remote state manually. Even after a successful check,
GitHub may advance main concurrently. Revalidate before merge in a separate process.

This milestone uses an operator-scoped revision UUID and engineering review,
independent of the pricing workflow. Neither the polling candidate nor the
pricing workflow grants permission. No automatic merge, deploy or ref update.

The default publication PAT is distinct. An explicit per-invocation flag
allows reusing the configured PAT with operator approval. This choice does
not persist and adds no write endpoints to polling. The operator accepts
the increased impact of disclosure when sharing a write-capable PAT.
