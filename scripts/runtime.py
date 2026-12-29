"""Single-process entry points with role-specific secrets copied to memory."""

import asyncio
import logging
import os
import signal
import sys
import time
from argparse import Namespace
from pathlib import Path

from sqlalchemy import text

from factory.config.settings import Settings
from factory.database import engine_for
from factory.workers.broker import app_for, connection


async def ready(role: str) -> None:
    if role == "api" and os.getenv("FACTORY_KIND") == "1":
        Path("/app/ui/index.html").read_bytes()
        next(Path("/app/ui/assets").glob("*.js")).stat()
    e = engine_for(Settings())
    try:
        async with e.connect() as c:
            if await c.scalar(text("select version_num from alembic_version")) != "0016":
                raise RuntimeError
        if role not in {"api", "poller"}:
            connection(False).ping()
    finally:
        await e.dispose()


async def tick(role: str) -> None:
    if role == "poller":
        from factory.integrations.poll import main

        await main(False)
    else:
        from scripts.distributed import control, settings
        from scripts.events import run

        cfg, k = settings(None)
        with app_for(False) as app:
            await control(Namespace(mode="publish"), cfg, k, app)
            await run(app)


def start(role: str) -> None:
    from factory.telemetry import CYCLES, configure, instrument, span

    configure(role)
    if os.getenv("FACTORY_KIND") == "1":
        os.umask(0o077)
        root = Path(".factory")
        root.mkdir(mode=0o700, exist_ok=True)
        for p in Path("/run/private").glob("*"):
            if not p.name.startswith("."):
                (root / p.name).write_bytes(p.read_bytes())
    if role == "api":
        import uvicorn
        from fastapi.responses import FileResponse
        from fastapi.staticfiles import StaticFiles

        from factory.api.main import app

        instrument(app)
        app.mount("/assets", StaticFiles(directory="/app/ui/assets"))

        @app.get("/{page:path}", include_in_schema=False)
        def ui(page: str) -> FileResponse:
            from fastapi import HTTPException

            if page.startswith("api/"):
                raise HTTPException(404)
            return FileResponse("/app/ui/index.html")

        uvicorn.run(app, host="0.0.0.0", port=8000, proxy_headers=False, access_log=False)
    elif role in ("workflow", "maintenance"):
        from scripts import distributed, events

        logging.disable(logging.CRITICAL)
        sys.argv = ["worker", "worker"]
        (distributed if role == "workflow" else events).main()
    elif role in ("publisher", "poller"):
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
        last_scan = 0.0
        outage = False
        while True:
            if role == "publisher" and time.monotonic() - last_scan >= 60:
                from factory.operations import scan

                last_scan = time.monotonic()
                try:
                    asyncio.run(asyncio.wait_for(scan(outage), 12))
                    outage = False
                except Exception:
                    outage = True
                    print('{"event_type":"incident_scan_unavailable"}')
            try:
                with span("github.poll" if role == "poller" else "publisher"):
                    asyncio.run(asyncio.wait_for(tick(role), 90))
                CYCLES.labels("success").inc()
            except Exception:
                CYCLES.labels("error").inc()
            Path("pulse").touch()
            time.sleep(300 if role == "poller" else 10)
    else:
        raise ValueError


if __name__ == "__main__":
    try:
        if sys.argv[1] == "ready":
            asyncio.run(ready(sys.argv[2]))
        else:
            start(sys.argv[1])
    except Exception:
        raise SystemExit("runtime unavailable") from None
