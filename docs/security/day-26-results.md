# Local evidence · 2026-12-29 UTC

make check passed Ruff, formatting, strict mypy and 802 offline tests including
five telemetry cases. Isolated PostgreSQL passed 101, distributed 8 and reliability
14. Frontend lint, typecheck, 59 tests and build passed. Four live kind checks
passed. Total 988 distinct cases across these suites. Test services stopped.

## Runtime

The final application image was built from Git base 64cf830 plus inputs
25169548f070e3c22e697bd3ed00cab6ce3fad532ec197324e17f8f924bcf6ea at
06:03:22 UTC. Docker ARM64 manifest
sha256:8be7f103aef5b5a8dfd371c53226458e311c7b864533ceb8f7a74430637847d9.
All five pods matched the CRI configuration and import digest
sha256:6a1d22e2130131bf3ec0ef164f06ae12e6a43eb15ef457155e560a733589df52.
API and workers recovered after replacement. PostgreSQL heartbeat advanced,
Redis readiness passed, R2 reference retrieval returned 200. All ten pods
were Ready. Node memory snapshot 2.489 GiB of 7.748 GiB. Metrics API absent.
The staging deny policy changed API-to-demo HTTP from 200 to blocked while
kubelet readiness and in-pod functional checks still passed.

| Monitor | Version | Running SHA256 |
| --- | --- | --- |
| Prometheus | 3.5.0 | 5a1d4a6d0adfd8f785bb0f1243f2a90457e508eaf5eb7e958aa5ea1463020fcb |
| Grafana | 12.1.1 | 084f3a553cf1777e85018b325d51228a6edb99d70730044bb6c56f5b04be3932 |
| Collector | 0.132.0 | 07133112ecec46c428e3ba8eb211b3cce5f8538bd096048d6ade04e5fed055b7 |
| Jaeger | 1.76.0 | b8c08df55098e747a670616f60e7647886066502a04180904352d3ce685e124f |

## Inference and telemetry

One cold synthetic generation from the API pod used native Ollama 0.40.21,
qwen4:latest 8669a5d169d3, 24 GB, MLX 100% GPU. Reservation
a74d0f08-9cae-4bbe-9534-1abf1c9b585f finished done. Wall 16.560 s,
server 16.506 s, load 13.439 s, 27 prompt tokens in 2.957 s, one output token
in 0.103 s. The 9.669 tokens/s sample cannot predict sustained throughput.
Free percentage fell from 70 to 24 and swap used rose from 2264.62 to
10650.94 MiB. Pressure level subsequently read 1. No second generation.
Jaeger returned ollama.generate on 3375716011386febe6975d401a319621.

Initial probe completed with fragmented traces because the SDK generated
flags 03. After correction, operation 9225d2b1-20e4-4431-bc40-0ffac934331a
completed on attempt one. Jaeger trace c8cc17dc8b06da8990a6275abe7b5f8f
linked HTTP, postgres.intent, outbox, redis.publish, celery.consume and
postgres.result. Three services logged that trace. The unused canary header
was absent in that trace and sampled logs. Five targets up, backlog zero,
two completed probes, one rollback. Grafana datasource health OK. Overview,
queue, inference, integrations, release and reliability boards rendered.

Chrome at 320, 390, 1024 and 1440 px covered approvals, deployments,
observability, artifacts and reviews. After correcting static file ownership
and link underlines, 20 axe scans reported zero violations or document
overflow. Exercised both themes and mobile keyboard navigation. 27 screenshots
in .factory/day26 include six boards and the distributed trace.

Remaining limits include ephemeral storage, no live outage or saturation
drill, no live factory merge, no music staging build and no automatic
reconciliation of uncertain staging writes. No Kubernetes CPU figures inferred.
