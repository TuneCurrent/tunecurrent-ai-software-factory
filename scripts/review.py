import argparse
import asyncio
import json
from collections import Counter
from uuid import UUID, uuid4

import httpx
from sqlalchemy.ext.asyncio import async_sessionmaker

from factory.config.settings import Settings
from factory.database import engine_for
from factory.llm.client import OllamaClient
from factory.models.reviews import CodeReview
from factory.reviewing.service import generate, inspect

PRICING = UUID("85d666e3-a782-472d-abda-01ce01331830")


def mock(_: httpx.Request) -> httpx.Response:
    draft = dict(
        assessment="insufficient_evidence",
        summary="The evidence is insufficient to assess the pricing objective.",
        arithmetic="unclear",
        signature="unclear",
        scope="unclear",
        test_support="unclear",
        findings=[],
        limitation="Integration behavior remains unknown.",
    )
    return httpx.Response(
        200,
        json=dict(model="qwen4:latest", done=True, done_reason="stop", response=json.dumps(draft)),
    )


async def run(args: argparse.Namespace) -> None:
    cfg = Settings()
    engine = engine_for(cfg)
    s = async_sessionmaker(engine)
    try:
        rid = args.review_id
        if args.action != "inspect":
            transport = httpx.MockTransport(mock) if args.mock else None
            async with OllamaClient(cfg, transport=transport) as client:
                await generate(s, client, args.proposal_id, rid, cfg.ollama_max_output_tokens)
        async with s.begin() as db:
            row = await db.get(CodeReview, rid)
            if row is None:
                raise ValueError
            r, state = await inspect(db, row)
            print(
                json.dumps(
                    dict(
                        review=str(rid),
                        proposal=str(row.proposal_id),
                        state=state,
                        evidence_digest=r.evidence_digest,
                        review_digest=r.digest(),
                        model=r.model,
                        model_digest=r.model_digest,
                        origin=r.origin,
                        metrics=r.metrics.model_dump(),
                        assessment=r.opinion.assessment,
                        severity=Counter(x.severity for x in r.opinion.findings),
                        validated=True,
                        persisted=True,
                        requires_human_review=True,
                    )
                )
            )
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("inspect").add_argument("review_id", type=UUID)
    gen = sub.add_parser("generate")
    gen.set_defaults(mock=False)
    gen.add_argument("--proposal-id", type=UUID, required=True)
    gen.add_argument("--review-id", type=UUID, required=True)
    smoke = sub.add_parser("smoke")
    smoke.set_defaults(proposal_id=PRICING, review_id=uuid4())
    group = smoke.add_mutually_exclusive_group(required=True)
    group.add_argument("--live", action="store_true")
    group.add_argument("--mock", action="store_true")
    smoke.add_argument("--persist", action="store_true", required=True)
    try:
        asyncio.run(run(parser.parse_args()))
    except Exception as exc:
        raise SystemExit(json.dumps({"error": type(exc).__name__})) from None


if __name__ == "__main__":
    main()
