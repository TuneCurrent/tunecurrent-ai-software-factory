"""Fixed events, W3C traceparent only. Never serialize payloads or exceptions."""

import asyncio
import json
import re
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, Request, Response
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator
from prometheus_client import Counter, Gauge, Histogram, generate_latest, start_http_server
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from factory.config.settings import Settings
from factory.database import engine_for

ROLE = "offline"
PROP = TraceContextTextMapPropagator()
EVENTS = {
    "http",
    "postgres.intent",
    "outbox",
    "redis.publish",
    "celery.consume",
    "postgres.result",
    "ollama.generate",
    "github.poll",
    "publisher",
    "workflow.stage",
    "r2.verify",
    "github.merge",
    "github.publish",
    "staging.verify",
    "staging.deploy",
    "staging.rollback",
    "workflow.delivery",
}
HTTP = Counter("factory_http_requests", "Responses", ["outcome"])
LATENCY = Histogram("factory_http_seconds", "Request duration")
CYCLES = Counter("factory_cycles", "Completed cycles", ["outcome"])
SQL = """select
(select count(*) from workflow_instances where status='running') active,
(select count(*) from release_approvals where state='pending' and expires>now()) pending,
(select count(*) from workflow_outbox where phase in ('pending','publishing','retry')) backlog,
(select extract(epoch from now()-min(created)) from workflow_outbox
 where phase in ('pending','publishing','retry')) oldest,
(select extract(epoch from now()-max(heartbeat)) from factory_workers
where stopped is null) heartbeat,
(select count(*) from factory_inference where phase='active') occupied,
(select count(*) from factory_inference where phase='ambiguous') ambiguous,
(select count(*) from artifact_exports where phase='committed') uploads,
(select count(*) from maintenance_probes where phase='done') probes,
count(*) filter(where phase='verified' and kind='merge') merges,
count(*) filter(where phase='rolled_back') rollbacks,
count(*) filter(where phase='failed') failed,
(select extract(epoch from o.updated-o.created) from release_operations o join release_approvals a
on a.id=o.approval where a.kind='deploy' order by o.updated desc limit 1) deploy_seconds
from release_operations join release_approvals on approval=release_approvals.id"""
GAUGES = {
    x: Gauge("factory_" + x, x)
    for x in (
        "active pending backlog oldest heartbeat occupied ambiguous uploads "
        "probes merges rollbacks failed deploy_seconds generation_seconds token_rate"
    ).split()
}


def configure(role: str) -> None:
    global ROLE
    ROLE = role
    if role == "operator":
        trace.set_tracer_provider(
            TracerProvider(resource=Resource({"service.name": "factory-operator"}))
        )
        return
    with suppress(Exception):
        provider = TracerProvider(resource=Resource({"service.name": "factory-" + role}))
        exporter = OTLPSpanExporter(
            endpoint="http://collector.factory-monitoring:4318/v1/traces", timeout=2
        )
        provider.add_span_processor(
            BatchSpanProcessor(
                exporter, max_queue_size=256, max_export_batch_size=32, schedule_delay_millis=500
            )
        )
        trace.set_tracer_provider(provider)
    if role not in {"api", "inference", "operator"}:
        from prometheus_client import REGISTRY

        for collector in [*GAUGES.values(), HTTP, LATENCY]:
            with suppress(KeyError):
                REGISTRY.unregister(collector)
        with suppress(OSError):
            start_http_server(9100)


def valid(value: str) -> bool:
    return bool(re.fullmatch("00-(?!0{32}-)[a-f0-9]{32}-(?!0{16}-)[a-f0-9]{16}-0[13]", value))


def parent() -> str:
    carrier: dict[str, str] = {}
    PROP.inject(carrier)
    return carrier.get("traceparent", "")


@contextmanager
def span(event: str, uid: UUID | None = None, link: str = "") -> Iterator[None]:
    if event not in EVENTS or (uid is not None and not isinstance(uid, UUID)):
        raise ValueError
    if ROLE == "offline":
        yield
        return
    start = time.monotonic()
    ctx = PROP.extract({"traceparent": link}) if valid(link) else None
    with trace.get_tracer("factory").start_as_current_span(
        event, context=ctx, record_exception=False, set_status_on_exception=False
    ) as current:
        outcome = "success"
        if uid:
            current.set_attribute("operation.id", str(uid))
        try:
            yield
        except BaseException:
            outcome = "error"
            current.set_status(trace.StatusCode.ERROR)
            raise
        finally:
            c = current.get_span_context()
            with suppress(Exception):
                print(
                    json.dumps(
                        dict(
                            timestamp=datetime.now(UTC).isoformat(),
                            severity="INFO" if outcome == "success" else "ERROR",
                            service=ROLE,
                            environment="kind",
                            event_type=event,
                            operation_id=str(uid) if uid else None,
                            trace_id=f"{c.trace_id:032x}",
                            span_id=f"{c.span_id:016x}",
                            duration_ms=round(1000 * (time.monotonic() - start)),
                            outcome=outcome,
                        )
                    ),
                    flush=True,
                )


def instrument(app: FastAPI) -> None:
    @app.middleware("http")
    async def measure(req: Request, call: Any) -> Response:
        with span("http"), LATENCY.time():
            resp: Response = await call(req)
            HTTP.labels("error" if resp.status_code >= 500 else "success").inc()
            return resp

    @app.get("/metrics", include_in_schema=False)
    async def metrics() -> Response:
        async with asyncio.timeout(4), app.state.engine.connect() as db:
            row = (await db.execute(text(SQL))).mappings().one()
            for name, value in row.items():
                GAUGES[name].set(float("nan") if value is None else float(value))
        if Path("generation.json").exists():
            for name, value in json.loads(Path("generation.json").read_text()).items():
                GAUGES[name].set(value)
        else:
            for n in ["generation_seconds", "token_rate"]:
                GAUGES[n].set(float("nan"))
        return Response(generate_latest(), media_type="text/plain; version=0.0.4")

    @app.post("/internal/probe", include_in_schema=False)
    async def probe(req: Request) -> dict[str, str]:
        if (
            not req.client
            or req.client.host != "127.0.0.1"
            or req.headers.get("host") != "127.0.0.1:8000"
            or req.headers.get("x-factory-probe") != "maintenance"
            or "origin" in req.headers
        ):
            raise HTTPException(403)
        uid = uuid4()
        with span("postgres.intent", uid):
            context = parent()
            async with app.state.engine.begin() as db:
                await db.execute(
                    text("""insert into maintenance_probes(id,traceparent,phase,due,attempt)
    values(:id,:ctx,'pending',now(),0)"""),
                    dict(id=uid, ctx=context),
                )
            return dict(
                operation=str(uid), trace=context.split("-")[1] if valid(context) else "unavailable"
            )


async def publish_probe(app: Any, e: AsyncEngine) -> None:
    async with e.begin() as db:
        row = (
            await db.execute(
                text("""update maintenance_probes set phase='sent',attempt=attempt+1,
  due=now()+interval '90 seconds' where id=(select id from maintenance_probes
  where phase in ('pending','sent') and due<=now() and attempt<3 order by created
  limit 1 for update skip locked) returning id,attempt,traceparent""")
            )
        ).first()
    if row:
        with span("outbox", row.id, row.traceparent), span("redis.publish", row.id):
            app.send_task(
                "factory.probe",
                args=[str(row.id), row.attempt, parent()],
                queue="factory.maintenance",
                retry=False,
            )


async def complete(uid: UUID, attempt: int, link: str) -> None:
    e = engine_for(Settings())
    try:
        with span("celery.consume", uid, link), span("postgres.result", uid):
            async with e.begin() as db:
                await db.execute(
                    text("""update maintenance_probes set phase='done'
    where id=:id and attempt=:attempt and phase='sent' and due>now()"""),
                    dict(id=uid, attempt=attempt),
                )
    finally:
        await e.dispose()


def register(app: Any) -> None:
    def probe(event: str, attempt: int, link: str) -> None:
        if type(attempt) is int and 1 <= attempt <= 3 and isinstance(link, str) and len(link) <= 55:
            asyncio.run(complete(UUID(event), attempt, link))

    app.task(name="factory.probe", shared=False)(probe)
