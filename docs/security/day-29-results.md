# Benchmark results

Model 8669a5d169d3bcf633bb3b7fa6e2cfde3ec41d81468e213e4a1738958d256d91
on 100% GPU. Three Day 28 samples reused, no further calls.

| Case | Wall s | Load s | Prompt tokens / s elapsed | Output tokens / s elapsed | Tokens/s |
|---|---:|---:|---:|---:|---:|
| Plan cold |14.563|10.024|102 / 2.907|68 / 1.589|42.79|
| Edit warm |1.649|0.0016|103 / 0.405|66 / 1.210|54.54|
| Review warm |1.464|0.0004|112 / 0.351|65 / 1.083|60.04|

Swap used rose 8824 to 10853.69 MiB. Free percentage 80 to 30 then 32.
Pressure stayed at 1. Post-run compressed pages 190875, 69 GiB disk free,
zero active runs. Baseline Docker node 2.446 of 7.748 GiB, DB 23.9 MiB,
Redis 11.57 MiB. API cgroup snapshot 166109184 bytes.

12 sequential HTTP samples per route before and after concurrent status
checks. Median ms for status 17.056 to 15.517, health 1.878 to 1.882,
timeline 7.741 to 7.910, workflow detail 24.997 to 23.748. 20 PostgreSQL
round trips median 0.373 ms after, Redis 0.322 ms. No errors or timeouts.
Small local samples do not establish a sustained improvement. Report
50c020c6-d2b5-4f7b-95ce-6784e2f07250. 871 offline tests passed.
