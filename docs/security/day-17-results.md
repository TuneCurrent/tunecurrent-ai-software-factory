# Day 17 intermediate acceptance

The clean baseline matched origin/main at 4e43df2. Inspected Day 15 and 16
reviews and independently matched both Day 14 bounded reviews against the
original canonical fingerprints. Desktop context, existing container IDs,
volume, dedicated pin, empty sandbox and both kind nodes matched. PostgreSQL
17.12 was at 0007. Protected .factory/day17/pre.dump was listed and restored
into a separate database on the disposable tmpfs service. Fresh and restored
upgrades installed all ten library migration steps and passed Alembic checks.
All 52 rows in 12 existing tables matched before and after both populated
upgrades. Development is now at 0008. No development downgrade or restore.

make check passed 688 offline cases, Ruff and strict mypy. Repository and
in-memory workflow demos passed. make db-test passed 92 cases. The race
used independent connections behind a barrier. One acquired ownership.
Controlled expiry allowed a higher epoch. The live stale owner failed
renewal, release, audit, checkpoint and pending writes. A separate simulated
inference lost ownership before commit and produced no review. Isolated
faults exercised rollback, heartbeat, command writes, lock timeout,
checkpoint interruption and post-commit reuse. The child-process check
read a persisted interrupt. These are test fixtures, not live acceptance.
make frontend-check passed 48 cases and the production build succeeded.

## Live pause at plan review

Workflow/thread 60d9f82a-20e9-4f85-94fa-c9bc1a7d47b4 started in process
63434, epoch 1. Confirmed that process exited. Independent process 63466
acquired epoch 2 and recovered an identical summary, then released ownership.
The entire checkpoint binding matched on both reads.

- Checkpoint 1f2019a6-5c1a-6fd0-8002-e8fc9f58d3da
- Interrupt cd23eb26be4b1664b95f4286972505ad
- State digest f897402b5adc7fdfb7c4ceffd15eed11ad978402d3304e8c91471855d498b8fb
- No compatible plan. Existing pricing proposal independently checked.
- Zero decisions, no new review, no model requests, permits or sandbox runs.

The focused 15 PostgreSQL tests passed again with payload inspection.
Chrome showed six events and the waiting state at 320, 390, 1024 and 1440 px.
No document overflow or axe violations on those views. Exercised keyboard
theme switching and mobile drawer. Local captures .factory/day17/gate-WIDTH.png.
See [combined results](day-19-results.md) for the final live recovery and restart.

## Combined milestone intermediate acceptance

The combined brief replaces the standalone live inference exercise. Preserved
the original paused workflow. A disposable child process exited with code 87
after a mocked review committed. Another owner reconciled the artifact after
controlled lease expiration with zero additional mock calls. The full suite
passed 688 offline, 93 PostgreSQL and 48 frontend cases. The combined live
exercise requires a new distributed workflow and separate decisions.
