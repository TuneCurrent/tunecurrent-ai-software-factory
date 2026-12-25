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
from factory.contracts import Specification, Submission
from factory.database import engine_for
from factory.jobs import InvalidTransition, Jobs, MissingRecord
from factory.llm.client import OllamaClient, OllamaError
from factory.planning.models import Binding, Draft
from factory.planning.service import (
    current,
    propose,
    request_for,
    review,
    save_response,
    validated_response,
)
from factory.planning.validate import INTENTS, PlanError
from factory.tasks import Tasks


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


async def smoke(settings: Settings, persist: bool, correct: bool) -> None:
    key, spec = synthetic()
    engine = engine_for(settings) if persist else None
    sessions = async_sessionmaker(engine)
    try:
        if persist:
            async with sessions.begin() as db:
                job = await Jobs(db).create(
                    "Synthetic planner smoke", "Review only", spec.repository
                )
                spec = spec.model_copy(update={"job_id": job.id})
                revision, _ = await Tasks(db).submit(
                    job.id, Submission(expected_revision=0, specification=spec)
                )
                key = Binding(
                    plan_id=key.plan_id,
                    job_id=job.id,
                    revision_id=revision.id,
                    revision_number=revision.number,
                    task_digest=revision.digest,
                )
            async with sessions.begin() as db:
                spec = await current(db, key)
        request = request_for(spec, (), settings.ollama_max_output_tokens)
        # Restrict decoding to this single-operation fixture. Still validate independently.
        schema = Draft.model_json_schema()
        for field in ("steps", "assumptions", "risks"):
            schema["properties"][field]["maxItems"] = 1
        fields = schema["$defs"]["Step"]["properties"]
        fields["operation"] = {"type": "string", "enum": list(spec.operations)}
        fields["intent"]["enum"] = sorted(INTENTS[spec.operations[0]])
        for field in ("paths", "criteria", "verification"):
            fields[field]["maxItems"] = 1
        fields["paths"]["items"] = {"type": "string", "enum": list(spec.paths)}
        fields["verification"]["items"] = {"type": "string", "enum": list(spec.verification)}
        fields["criteria"]["items"] = {"type": "integer", "enum": [1]}
        for field in ("depends_on", "sources"):
            fields[field]["maxItems"] = 0
        instructions = (
            f"{request.system}\nFor this synthetic task return exactly one step S1, "
            "one assumption and one risk. Each of paths, verification and criteria has one item. "
            "Use empty arrays for depends_on and sources."
        )
        async with OllamaClient(settings) as client:
            for attempt in range(1, 3 if correct else 2):
                start = monotonic()
                metrics = await client.generate(
                    type(request).model_validate(
                        {**request.model_dump(), "system": instructions, "format": schema}
                    )
                )
                elapsed = monotonic() - start
                failure = None
                try:
                    validated_response(metrics, key, spec, (), client.injected_transport)
                except PlanError as exc:
                    failure = exc
                if failure is None and persist:
                    plan = await save_response(
                        sessions, key, spec, metrics, (), client.injected_transport
                    )
                    async with sessions() as db:
                        saved = await review(db, key.plan_id)
                        if saved.plan != plan or saved.status != "proposed":
                            raise PlanError("Stored proposal mismatch")
                print(
                    json.dumps(
                        dict(
                            attempt=attempt,
                            wall_seconds=elapsed,
                            load_ns=metrics.load_duration,
                            prompt_evaluation_ns=metrics.prompt_eval_duration,
                            evaluation_ns=metrics.eval_duration,
                            prompt_tokens=metrics.prompt_eval_count,
                            output_tokens=metrics.eval_count,
                            tokens_per_second=metrics.tokens_per_second,
                            validated=failure is None,
                            error=str(failure) if failure else None,
                            persisted=persist and failure is None,
                            plan_id=str(key.plan_id) if persist and not failure else None,
                        )
                    ),
                    flush=True,
                )
                if failure is None:
                    return
                if not correct or attempt == 2:
                    raise failure
                # PlanError contains only validator-owned messages, never model text.
                instructions += (
                    f"\nValidation failed: {failure}. Regenerate the complete object once."
                )
    finally:
        if engine is not None:
            await engine.dispose()


async def run(args: argparse.Namespace) -> None:
    settings = Settings()
    limit = settings.ollama_max_output_tokens
    if args.action == "smoke":
        await smoke(settings, args.persist, args.correct_once)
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
    smoke_parser = actions.add_parser("smoke")
    smoke_parser.add_argument(
        "--persist",
        action="store_true",
        help="Create a synthetic job and pending task, save only a validated proposal",
    )
    smoke_parser.add_argument(
        "--correct-once",
        action="store_true",
        help="Allow one additional generation on validation failure",
    )
    smoke_parser.add_argument("--live", action="store_true", required=True)
    args = parser.parse_args()
    try:
        asyncio.run(run(args))
    except (OllamaError, PlanError) as exc:
        raise SystemExit(str(exc)) from None
    except (SQLAlchemyError, PostgresError, OSError, ValueError, InvalidTransition, MissingRecord):
        raise SystemExit("Check the database, configuration and exact revision binding") from None


if __name__ == "__main__":
    main()
