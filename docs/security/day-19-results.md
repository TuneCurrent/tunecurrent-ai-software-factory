# Combined acceptance — completed review only

The 0009 archive restored into disposable storage. Fresh and populated
0010 upgrades passed Alembic checks. All original 52 application rows
and 9 further Day 17 rows across 17 tables matched their prior ordered
fingerprints after the development upgrade. Historical report, backup,
key and credential checksums matched before migration.

## Regression verification

make check passed Ruff, formatting, strict mypy and 698 offline cases.
Repository and workflow demos passed. 93 PostgreSQL, 3 distributed,
14 additional reliability and 53 frontend cases passed. Total 861 unique
cases. Frontend production build succeeded. Disposable services stopped.
Real worker tests used mock HTTP on isolated storage. A worker exited
with code 87 after a committed mock review. A replacement reconciled
the original event and preserved one inference and review. Other cases
covered cancellation before and after publication, at a gate, at the
reservation boundary and in a completion race. Broker failure exhausted
three persisted attempts. Invalid signatures did not retry. Ambiguous
inference blocked the next reservation. A publisher lost its post-send
marker and the duplicate caused no second logical progression.

## Combined live run

- Workflow and thread 81ab14dd-1d38-4f96-b864-b9aaf133e31d
- Revision 7290aef7-c357-4419-aea3-360f244c707c, number 1
- Existing proposal 85d666e3-a782-472d-abda-01ce01331830
- Event 8014c8b2-1d8b-52c5-8045-da07fbc4f8c4
- Message 620e131f-c1b8-443e-9f64-01b28030ebc1
- Checkpoint 1f202336-df9a-6998-8002-77589028e633
- Plan interrupt 20fbaa8121cd19244484590c26bd2da6
- State digest e309b3d56c856722384a0661ce7cb75ce910dafa774c327d19c3a8aebe9e6fc7

Two actual solo workers were ready. The CLI created the workflow at epoch
1. Worker 69e828da processed the message at epoch 2 and released ownership.
After its verified termination, another CLI read the identical stored
state. Worker 761b06b5 was observed available. No compatible plan exists.
The CLI waited for the operator before advancing.
No new permit, sandbox run or source change. No merge or deployment.

The host reported 84 percent memory free. Ollama showed no loaded model.
Redis used about 11 MiB and development PostgreSQL about 27 MiB. The idle
remaining worker used about 146 MiB RSS. Chrome verified the real waiting
workflow and delivery data, keyboard navigation, mobile drawer and theme
toggle at 320, 390, 1024 and 1440 CSS pixels. No document overflow or axe
violations in those views. Ignored captures are .factory/day19/plan-WIDTH.png.

## Operator decisions and worker replacement

The signed commands below were applied exactly once in this run. The CLI
acquired epochs 3, 5 and 7 to enqueue the decisions. Worker 761b06b5 reused
the selected pricing patch at epoch 4. The worker exited before a new CLI
read the exact patch checkpoint. Worker 32bb3162 reached evidence at epoch 6.
Both prior execution records matched the original verified controls including
cleanup. Original had five failures. Patched had five passes. Neither skipped
a test. No new permit or execution was issued.

| Gate | Interrupt | Command |
|---|---|---|
| Plan | 20fbaa8121cd19244484590c26bd2da6 | 5068ec2e-1209-410d-9cba-7a0d1497c676 |
| Patch | 08ba51713e4abfd0fc3c6975e2984af2 | d3b726f5-b87c-4b2b-95c7-8d6c4c094243 |
| Evidence | 6e1fecc12ef05a2d5d0f22d61644e238 | e56ed292-f3c2-4763-8a98-4fe4ef869d3d |

Patch checkpoint 1f20234a-bf82-682c-8004-bdf8d7952dcc and evidence
checkpoint 1f20235f-ca11-69ae-8005-9ca54515e356 preceded the live review.
The operator explicitly authorized supplying the existing pair and the
single live generation, controlled crash, recovery and service restarts.

## Live recovery

At epoch 8 the cold qwen4:latest model ran on native Ollama. Before
generation memory_pressure reported 84 percent free and swap occupancy
8543.69 MiB of 10240 MiB. After generation ollama ps showed 24 GB, 100%
GPU and MLX. The one recorded inference 7ad6637a-5876-4e64-a3b2-81f5b6bd38dd
took 17.732 s wall time, 10.524 s loading, 5.579 s evaluating 526 prompt
tokens and 1.560 s producing 59 tokens at 37.83 tokens/s.

- Model digest `8669a5d169d3bcf633bb3b7fa6e2cfde3ec41d81468e213e4a1738958d256d91`
- Operation and review `0b85ba7c-7160-564a-a731-2f367cb328da`
- Evidence digest `9ef782a7c4fd00101d375ea8eac770201444347ae3c8d795521549978e5b8bf3`
- Review digest `05b2a656d0c928ba57bbdd4b50af0f277308b55419c3161ad788ffc9d2a8409e`

The worker exited with 87 after commit. Independent inspection found a
current, validated advisory review with no_blocking_findings. Redis had one
unacknowledged delivery. Checkpoint 1f202369-30b5-679c-8007-ce98c0bb1c1f
remained at verify_test_evidence with no review. After expiry, an explicit
reconciliation of event b31b8068-85e4-5040-9750-80a3fb657e8e delivered the
same message to worker 9fa0e3a3. Epoch 9 reused the existing operation.
The final checkpoint 1f20236a-fb58-6034-8009-4708294e22aa records
completed_review_only. A further exact duplicate was classified duplicate.
There was one terminal event, one new review and one inference reservation.
This result does not guarantee exactly-once external execution.

## Restart and preservation

The factory PostgreSQL and Redis services restarted with zero pending
outbox events. Fingerprints of native checkpoints, writes, blobs, commands,
ownership, events, operations, outbox, deliveries and reviews matched.
CLI inspection of the final workflow and review matched byte for byte.
Two replacement workers and the restarted one-shot publisher caused no
replay. Acceptance workers then stopped. All 52 prior application rows,
the 9 earlier workflow rows, database volume, original containers, kind
nodes, daemon pin and protected files matched. Sandbox inventory stayed empty.

Chrome showed 28 timeline events at 320, 390, 1024 and 1440 CSS pixels.
Verified keyboard operation, theme switching, mobile drawer, reconciled
review identity, rate and direct link to the correct review and patched
result. No document overflow or axe violations in these views. Ignored
screenshots are .factory/day19/final-WIDTH.png. Automated checks cover
only these views. No execution, merge or deployment is authorized.

In a separate disposable exercise, authenticated Redis held one published
message with no consumer. Restarting the test broker reduced queue depth
from one to zero. PostgreSQL retained the signed intent. Explicit recovery
republished the same event and a new worker reached plan review on the
second publication. Both disposable services stopped. This exercise is
additional evidence outside the 861 regression count.
