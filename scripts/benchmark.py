"""Bounded local probes. No model generation or task submission."""

import asyncio
import json
import math
import statistics
import sys
import time
from typing import Any

import httpx
from sqlalchemy import text

from factory.config.settings import Settings
from factory.database import engine_for
from factory.workers.broker import connection
from scripts.evaluate import cmd, memory, safe, save


def stats(ms: list[float], errors: int = 0, timeouts: int = 0) -> dict[str, Any]:
    row: dict[str, Any] = dict(samples=len(ms), errors=errors, timeouts=timeouts)
    if ms:
        row.update(min=min(ms), max=max(ms), mean=statistics.mean(ms), median=statistics.median(ms))
    if len(ms) >= 100:
        row["p95"] = sorted(ms)[math.ceil(len(ms) * 0.95) - 1]
    return row


async def measure(fn: Any, n: int) -> dict[str, Any]:
    ms = []
    errors = timeouts = 0
    for _ in range(n):
        start = time.perf_counter()
        try:
            async with asyncio.timeout(8):
                await fn()
        except (TimeoutError, httpx.TimeoutException):
            timeouts += 1
        except Exception:
            errors += 1
        else:
            ms.append(round(1000 * (time.perf_counter() - start), 3))
    return stats(ms, errors, timeouts)


async def benchmark(live: bool) -> dict[str, Any]:
    samples: dict[str, Any] = {}
    async with httpx.AsyncClient(
        base_url="http://127.0.0.1:18080",
        trust_env=False,
        timeout=5,
        transport=None if live else httpx.MockTransport(lambda r: httpx.Response(200, json={})),
    ) as h:

        async def get(path: str) -> None:
            r = await h.get(path)
            r.raise_for_status()
            r.json()

        for name, path in {
            "health": "/healthz",
            "dashboard": "/api/ledger/observability",
            "timeline": "/api/workflows/81ab14dd-1d38-4f96-b864-b9aaf133e31d/timeline",
            "workflow": "/api/workflows/81ab14dd-1d38-4f96-b864-b9aaf133e31d",
        }.items():
            samples[name] = await measure(lambda path=path: get(path), 12)
    if not live:
        return samples
    e = engine_for(Settings())
    try:
        async with e.connect() as c:

            async def ping() -> None:
                await c.scalar(text("select 1"))

            samples["postgres"] = await measure(ping, 20)
            body = json.loads(
                await c.scalar(
                    text("""select body from factory_reports
    where kind='evaluations' and mode='live' order by created desc limit 1""")
                )
            )
            samples["inference"] = stats([x["wall"] * 1000 for x in body["cases"] if "wall" in x])
            samples["active"] = await c.scalar(
                text("select count(*) from workflow_instances where status='running'")
            )
        with connection(False) as redis:

            async def pong() -> None:
                await asyncio.to_thread(redis.ping)

            samples["redis"] = await measure(pong, 20)
        m = memory()
        samples.update(
            resources=m,
            compressed_pages=next(
                x.split(":")[1].strip()
                for x in cmd("vm_stat").splitlines()
                if x.startswith("Pages occupied by compressor:")
            ),
            recommended_inference_limit=1,
        )
        from factory.operations import record

        async with e.begin() as db:
            await record(db, "resource_pressure", not safe(m, m["swap_mib"]))
        uid = await save(
            e, "performance", "live", samples, dict(version="latency-ms-v1", http=12, db=20)
        )
        print(uid)
        return samples
    finally:
        await e.dispose()


if __name__ == "__main__":
    if sys.argv[1:] not in ([], ["--live"]):
        raise SystemExit(2)
    report = asyncio.run(benchmark(bool(sys.argv[1:])))
    print(json.dumps(report))
    if any(isinstance(v, dict) and (v.get("errors") or v.get("timeouts")) for v in report.values()):
        raise SystemExit(1)
