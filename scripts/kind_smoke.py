"""One synthetic request from the API pod. Never started by the server."""

import asyncio
import json
import time
from pathlib import Path

from opentelemetry import trace

from factory.config.settings import Settings
from factory.llm.client import OllamaClient
from factory.llm.models import GenerateRequest
from factory.telemetry import configure, parent, span


async def main() -> None:
    if Path("generation.json").exists():
        raise RuntimeError
    configure("inference")
    async with OllamaClient(Settings()) as c:
        with span("ollama.generate"):
            start = time.monotonic()
            r = await c.generate(
                GenerateRequest(prompt="Return only OK.", num_predict=8, num_ctx=1024)
            )
            elapsed = time.monotonic() - start
            print(parent(), elapsed, r.model_dump(exclude={"response"}), r.tokens_per_second)
            Path("generation.json").write_text(
                json.dumps(dict(generation_seconds=elapsed, token_rate=r.tokens_per_second))
            )
    getattr(trace.get_tracer_provider(), "force_flush", lambda: None)()


if __name__ == "__main__":
    asyncio.run(main())
