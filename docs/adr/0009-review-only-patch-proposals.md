# ADR 0009 — Review-only patch proposals

Accepted 2026-12-26.

A model can invent paths, offsets, approvals and test results. Accept only
one exact inline substitution per selected file. Derive all authority,
provenance and diff metadata locally. Reject ambiguous matches, including
overlapping ones. This excludes multi-line refactors and file operations
but makes reconstruction independent of a patch tool or shell.

Store one bounded, immutable canonical record per UUID, tied to an immutable
task revision. Revalidate against Git on review. Loss of source access can
prevent verification. Treat the database and backups as confidential because
diffs contain excerpts. SHA-256 detects inconsistencies but cannot authenticate
a privileged database writer.

A valid proposal satisfies the edit contract. Syntax validation adds Python
parsing. Functional evidence requires separately authorized tests. Human
approval requires an independent decision about the exact change. Deployment
requires its own authority. Only the first two gates exist here, with an
additional static comparison for the synthetic example.
