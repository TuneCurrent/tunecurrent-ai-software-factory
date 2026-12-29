# 0023 · Local bounded observability

Use OTLP HTTP inside the cluster with an SDK batch queue of 256, batches of
32 and a two-second exporter timeout. Drops are possible during outages or
saturation. No credentials, baggage, request bodies, source, model text or
exception messages belong in application spans. Explicit events use a fixed
vocabulary and UUIDs only in structured logs and traces. CLI release spans
stay on the host. Third-party startup output can still be plain text.

The maintenance outbox persists only the origin traceparent alongside its
operation and attempt. The publisher passes the next parent to Celery.
Accept sampled version 00 with flags 01 or 03 and nonzero bounded IDs.
No trace field grants authority. The existing signed workflow body stays
unchanged. Workflow stage spans are local to their delivery.

Prometheus scrapes ClusterIP targets every 15 seconds. API gauges aggregate
PostgreSQL state. Request and cycle counters are process-local. Worker
endpoints expose their own processes. Inference smoke measurements live
in the originating pod until replacement. Prometheus retains history up to
six hours or 160 MB in ephemeral storage. Jaeger keeps 1,500 traces in memory.
Grafana provisions six boards from scripts/monitor.py. The collector has
64 queued batches. No privileged host exporter or Kubernetes API credentials.
