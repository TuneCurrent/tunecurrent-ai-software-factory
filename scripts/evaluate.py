"""Explicit live mode only. Store measurements, never generated text."""

import asyncio
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from factory.config.settings import Settings
from factory.database import engine_for
from factory.evaluation import EXPECTED, VERSION, offline, prompt, response_format, score
from factory.llm.client import OllamaClient
from factory.llm.models import GenerateRequest
from factory.releases import digest


def cmd(*argv: str) -> str:
    return subprocess.check_output(argv, text=True, timeout=5, stderr=subprocess.DEVNULL).strip()


def memory() -> dict[str, Any]:
    pressure = int(cmd("sysctl", "-n", "kern.memorystatus_vm_pressure_level"))
    swap = float(re.findall(r"used =\s*([0-9.]+)M", cmd("sysctl", "vm.swapusage"))[0])
    free = int(re.findall(r"(\d+)%", cmd("memory_pressure", "-Q"))[-1])
    ps = cmd("ollama", "ps").splitlines()[1:]
    placement = re.findall(r"\d+% (?:GPU|CPU)", " ".join(ps))
    return dict(
        pressure=pressure,
        swap_mib=swap,
        free_percent=free,
        free_gib=shutil.disk_usage(".").free // 2**30,
        loaded=bool(ps),
        processor=placement,
    )


def safe(m: dict[str, Any], baseline: float) -> bool:
    return bool(
        m["pressure"] == 1
        and m["free_percent"] >= 20
        and m["free_gib"] >= 20
        and m["swap_mib"] < 12288
        and m["swap_mib"] - baseline < 3072
    )


async def save(
    e: AsyncEngine, kind: str, mode: str, body: dict[str, Any], config: dict[str, Any]
) -> UUID:
    uid = uuid4()
    async with e.begin() as db:
        await db.execute(
            text("""insert into factory_reports(id,kind,mode,revision,config,body)
 values(:id,:kind,:mode,:sha,:config,:body)"""),
            dict(
                id=uid,
                kind=kind,
                mode=mode,
                sha=cmd("git", "rev-parse", "HEAD"),
                config=digest(json.dumps(config, sort_keys=True).encode()),
                body=json.dumps(body, allow_nan=False),
            ),
        )
    return uid


async def live(e: AsyncEngine) -> dict[str, Any]:
    cfg = Settings(ollama_queue_timeout=1, ollama_read_timeout=90)
    if (
        cfg.postgres_host != "127.0.0.1"
        or cfg.postgres_db != "factory"
        or cfg.postgres_port != 55436
        or cfg.ollama_url.host != "127.0.0.1"
    ):
        raise ValueError
    rows: list[dict[str, Any]] = []
    start = memory()["swap_mib"]
    async with OllamaClient(cfg) as client:
        model = await client.model_digest()
        for kind in ("plan", "coding", "review"):
            before = memory()
            async with e.connect() as db:
                busy = await db.scalar(
                    text("select count(*) from factory_inference where phase!='done'")
                )
            if busy or not safe(before, start) or model != await client.model_digest():
                break
            lock = Path(".factory/day27") / ("sent-" + kind)
            lock.touch(exist_ok=False, mode=0o600)
            t = time.monotonic()
            try:
                async with asyncio.timeout(100):
                    reply = await client.generate(
                        GenerateRequest(
                            prompt=prompt(kind),
                            format=response_format(kind),
                            num_predict=180,
                            num_ctx=2048,
                            keep_alive=90,
                        )
                    )
                duration = time.monotonic() - t
                after = memory()
                row = dict(
                    kind=kind,
                    wall=duration,
                    before=before,
                    after=after,
                    tokens_s=reply.tokens_per_second,
                    **reply.model_dump(exclude={"response"}),
                    **score(kind, reply.response),
                )
                rows.append(row)
                print(json.dumps(row), flush=True)
                if not safe(after, start):
                    break
            except Exception as exc:
                rows.append(
                    dict(kind=kind, valid=False, blocking=True, failures=[type(exc).__name__])
                )
                break
    return dict(
        model_digest=model,
        model=cfg.ollama_model,
        context=2048,
        count=len(rows),
        passed=sum(r["valid"] for r in rows),
        blocking=len(rows) != 3 or any(r["blocking"] for r in rows),
        cases=rows,
    )


async def run(mode: str) -> None:
    e = engine_for(Settings())
    try:
        body = await live(e) if mode == "live" else offline()
        body["suite"] = VERSION
        uid = await save(
            e,
            "evaluations",
            mode,
            body,
            dict(
                version=VERSION,
                expected=EXPECTED,
                formats=[response_format(k) for k in ("plan", "coding", "review")],
                prompts=[prompt(k) for k in ("plan", "coding", "review")],
                context=2048,
                limit=180,
            ),
        )
        print(uid, body["passed"], body["count"], body["blocking"], flush=True)
        if mode == "live":
            from factory.integrations.storage import client
            from scripts.artifacts import export

            await export(async_sessionmaker(e), client(), uuid4(), evaluation=uid)
    finally:
        await e.dispose()


if __name__ == "__main__":
    if sys.argv[1:] == ["--live"]:
        asyncio.run(run("live"))
    elif sys.argv[1:] == ["--record"]:
        asyncio.run(run("mock"))
    elif not sys.argv[1:]:
        summary = offline()
        print(summary["passed"], summary["count"])
        if summary["passed"] != summary["count"]:
            raise SystemExit(1)
    else:
        raise SystemExit(2)
