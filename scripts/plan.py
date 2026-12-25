"""Explicit localhost planning. No execution, approval or repository tools."""

import argparse
import asyncio
import json
from time import monotonic
from uuid import UUID, uuid4

from asyncpg import PostgresError  # type: ignore[import-untyped]
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import async_sessionmaker

from factory.config.settings import Settings
from factory.contracts import Specification
from factory.database import engine_for
from factory.jobs import InvalidTransition, MissingRecord
from factory.llm.client import OllamaClient, OllamaError
from factory.planning.models import Binding
from factory.planning.service import propose, request_for, review, validated_response
from factory.planning.validate import PlanError


def synthetic() -> tuple[Binding, Specification]:
    spec = Specification.model_validate(
        dict(
            job_id=UUID(int=1),
            objective="Inspect the synthetic parser for invalid input handling",
            acceptance_criteria=["Identify parser edge cases"],
            repository="example/parser",
            base_sha="a" * 40,
            paths=["parser.py"],
            operations=["read_code"],
            verification=["manual_review"],
            resources=dict(duration_seconds=60, memory_mib=128, output_bytes=4096, file_changes=0),
        )
    )
    return Binding(
        plan_id=uuid4(),
        job_id=spec.job_id,
        revision_id=UUID(int=2),
        revision_number=1,
        task_digest=spec.digest(),
    ), spec


async def run(args: argparse.Namespace) -> None:
    settings = Settings()
    limit = settings.ollama_max_output_tokens
    if args.action == "smoke":
        key, spec = synthetic()
        async with OllamaClient(settings) as client:
            start = monotonic()
            metrics = await client.generate(request_for(spec, (), limit))
            elapsed = monotonic() - start
            failure = None
            try:
                validated_response(metrics, key, spec, (), client.injected_transport)
            except PlanError as exc:
                failure = exc
            print(
                json.dumps(
                    dict(
                        wall_seconds=elapsed,
                        load_ns=metrics.load_duration,
                        evaluation_ns=metrics.eval_duration,
                        prompt_tokens=metrics.prompt_eval_count,
                        output_tokens=metrics.eval_count,
                        tokens_per_second=metrics.tokens_per_second,
                        validated=failure is None,
                        persisted=False,
                    )
                )
            )
            if failure is not None:
                raise failure
        return
    engine = engine_for(settings)
    sessions = async_sessionmaker(engine)
    try:
        if args.action == "generate":
            key = Binding(
                plan_id=args.plan_id,
                job_id=args.job,
                revision_id=args.revision,
                revision_number=args.number,
                task_digest=args.digest,
            )
            async with OllamaClient(settings) as client:
                plan = await propose(sessions, client, key, limit)
            status = "proposed"
        else:
            async with sessions() as db:
                saved = await review(db, args.plan_id)
            plan, status = saved.plan, saved.status
        result = plan.model_dump(mode="json", include=set(Binding.model_fields))
        result.update(
            origin=plan.origin,
            review_status=status,
            validated=True,
            requires_human_review=True,
            execution_not_authorized=True,
        )
        if args.action == "review":
            result["structure"] = [
                dict(
                    id=s.id,
                    operation=s.operation,
                    dependencies=s.depends_on,
                    path_count=len(s.paths),
                    criteria=s.criteria,
                    verification=s.verification,
                )
                for s in plan.proposal.steps
            ]
        print(json.dumps(result))
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("generate", help="One local generation for an exact task")
    create.add_argument("--job", type=UUID, required=True)
    create.add_argument("--revision", type=UUID, required=True)
    create.add_argument("--number", type=int, required=True)
    create.add_argument("--digest", required=True)
    create.add_argument("--plan-id", type=UUID, required=True)
    actions.add_parser("review").add_argument("plan_id", type=UUID)
    actions.add_parser("smoke").add_argument("--live", action="store_true", required=True)
    args = parser.parse_args()
    try:
        asyncio.run(run(args))
    except (OllamaError, PlanError) as exc:
        raise SystemExit(str(exc)) from None
    except (SQLAlchemyError, PostgresError, OSError, ValueError, InvalidTransition, MissingRecord):
        raise SystemExit("Check the database, configuration and exact revision binding") from None


if __name__ == "__main__":
    main()
