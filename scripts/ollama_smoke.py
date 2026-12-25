import asyncio
from time import monotonic

from factory.config.settings import Settings
from factory.llm.client import OllamaClient, OllamaError
from factory.llm.models import GenerateRequest


async def main() -> None:
    settings = Settings()
    request = GenerateRequest(
        prompt="Count from one to ten.", num_predict=min(32, settings.ollama_max_output_tokens)
    )
    async with OllamaClient(settings) as client:
        start = monotonic()
        result = await client.generate(request)
        print(
            f"wall_s={monotonic() - start:.3f} load_ns={result.load_duration} "
            f"generation_ns={result.eval_duration} tokens={result.eval_count} "
            f"tokens_per_second={result.tokens_per_second}"
        )


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except OllamaError as error:
        raise SystemExit(str(error)) from None
