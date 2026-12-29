# 0026 · Keep inference serial

Use monotonic intervals and report errors separately. Suppress p95 below
100 successes. Aggregate the four independent monitoring reads concurrently
with fixed local destinations and deadlines. The inference path remains
serial. The sampler avoids new external storage writes and generations.
