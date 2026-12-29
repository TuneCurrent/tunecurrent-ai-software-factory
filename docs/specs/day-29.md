# Benchmark protocol

make benchmark uses a mock HTTP transport. make benchmark-live requires
the production dashboard forward, local database and Redis. It persists
summary timings and samples resource warnings. No model loading. Reuse
the last live evaluation. See [capacity](../PERFORMANCE.md).
