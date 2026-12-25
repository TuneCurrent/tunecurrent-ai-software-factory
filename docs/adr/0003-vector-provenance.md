# ADR 0003 · Exact retrieval with revision provenance

Accepted on Day 7.

Each source_revisions row binds one case-sensitive owner/name and 40-character
lowercase Git commit SHA to a single model identifier and dimension. The
source_chunks foreign key inherits that embedding space. A unique B-tree
on source ID, path and ordinal supports filtered scans and safe replays.
UUIDs identify matches. SHA-256 covers each chunk's original UTF-8 bytes,
including line endings. Timestamps record creation. Re-indexing the same
location with different text or ranges aborts the transaction. Changing
chunk boundaries or embedding spaces requires a separate migration strategy.

Use vector(384) for both the optional MiniLM provider and the separately
identified fixture space. Reject incompatible inputs before calculating
distance. A tag can be reassigned upstream. Verify model provenance before
real ingestion and never reuse an identifier for changed weights. Future
production ingestion should pin model artifacts by digest and verify that
the caller's SHA and bytes match an approved Git tree.

Select a single revision by both repository and SHA. Rank its rows by exact
cosine distance, then path and ordinal. Smaller distances indicate closer
directions. Exact search scores the scoped candidates without an approximate
index. HNSW would trade recall, build cost and memory for potential latency
gains. Measure corpus size, filtered recall and latency before adopting it.

Source text is untrusted. Preserve attribution, isolate it from instructions
and never grant tools or permissions based on retrieved content. Only
explicitly approved, non-sensitive inputs are eligible. Pattern screening
cannot identify every secret. No crawler or ingestion endpoint is provided.
