# ADR 0011 — Separate measured evidence from advisory review

Accepted. Rebuild the pricing snapshot and verify the Day 13 proposal and
Day 14 outcomes at generation and retrieval. Old execution rows lack an
origin column. Pin previously witnessed evidence hashes for live attribution.
Never infer origin from a successful exit or a model statement.

Use canonical sorted compact JSON and SHA-256 for the evidence manifest and
complete versioned review. Only the operator CLI can generate a review.
Release the read transaction before inference. Lock the job and reconstruct
the manifest in a new transaction before insertion. An identical save is
idempotent. A conflicting UUID fails and generation rejects existing IDs.
Revision 0007 adds code_reviews, a composite revision foreign key, proposal
foreign key, exact binding trigger, size and digest checks, denial flags and
an immutable update/delete/truncate guard. Keep original source out of the
record. The API rechecks source and exposes the diff only on explicit request.

Closed opinions trade expressiveness for predictable output and prevent
arbitrary instructions and secrets being echoed. The trusted catalog, CLI,
factory checkout, database operator and local machine remain assumptions.
Hashes detect inconsistency but cannot authenticate a compromised operator.
No AI result grants execution, merge or deployment authority.
