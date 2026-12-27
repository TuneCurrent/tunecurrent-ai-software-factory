# Combined acceptance — waiting for plan review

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
Await the operator decision before proceeding. No live generation yet.
No new permit, sandbox run or source change. No merge or deployment.

The host reported 84 percent memory free. Ollama showed no loaded model.
Redis used about 11 MiB and development PostgreSQL about 27 MiB. The idle
remaining worker used about 146 MiB RSS. Chrome verified the real waiting
workflow and delivery data, keyboard navigation, mobile drawer and theme
toggle at 320, 390, 1024 and 1440 CSS pixels. No document overflow or axe
violations in those views. Ignored captures are .factory/day19/plan-WIDTH.png.
Final review link, live crash, recovery, duplicate and service restart
verification remain pending.
