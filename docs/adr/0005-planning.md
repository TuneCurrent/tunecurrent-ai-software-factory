# ADR 0005 — Review-only local planning

Accepted for Day 9.

An immutable task describes permitted work. A model can suggest how to
organize that work, but cannot decide its own authority. Use a manual CLI
with no browser route, tools or repository access. Keep task text and any
retrieved excerpts in untrusted user JSON, separate from static instructions.

Ollama receives the Draft schema. Closed choices for summary, intent, risks
and assumptions sacrifice nuance to exclude free-form commands. Independent
validation checks exact paths, operation-intent pairs, change budget, coverage
and citations. Sort dependency-ready batches by numeric step ID. Reject
malformed or truncated output without repair. A schema-valid plan can still
misinterpret requirements, cite irrelevant evidence or omit a real dependency.
A human must compare it with the task and source before relying on it.

Read the latest pending or approved revision and verify its canonical digest.
Release the transaction during generation. Lock the job and repeat the checks
before inserting the bound plan. Concurrent attempts can spend inference time
but the unique proposal ID permits only one insert. Derive superseded status
at read time for older or inactive tasks, preserving historical contents.
Review status has no effect on task decisions. Even accepted_for_review confers
no execution, merge or deployment rights. There is no review mutation endpoint.
