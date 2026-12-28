"""Exercise the draft contract against a live metadata pin, without repository writes."""

import asyncio
import json
from hashlib import sha256
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from factory.config.settings import Settings
from factory.database import engine_for
from factory.integrations.github import REPO, Failure, Reader, config
from factory.integrations.publication import Blocked, Evidence, Target, prepare


async def verified_target(engine: AsyncEngine, reader: Reader) -> Target:
    async with engine.connect() as db:
        pin = (
            await db.execute(
                text("""select repo_id,actor,sha from github_connection
  where repository=:repo and status='connected'"""),
                dict(repo=REPO),
            )
        ).one_or_none()
    if not pin:
        raise Blocked("repository_unavailable")
    live = await reader.read(REPO, pin.repo_id, pin.actor)
    if live["sha"] != pin.sha:
        raise Blocked("base_changed")
    return Target(repository=REPO, repo_id=pin.repo_id, base=pin.sha)


def fixture(target: Target) -> Evidence:
    key = f"factory/test-only/{target.repository}/{target.repo_id}/{target.base}"

    def digest(label: str) -> str:
        return sha256(f"{key}/{label}".encode()).hexdigest()

    return Evidence(
        repository=target.repository,
        base=target.base,
        revision=uuid5(NAMESPACE_URL, key + "/revision"),
        patch=digest("fixture patch"),
        review=digest("fixture review"),
        tests=digest("fixture test"),
        reference=uuid5(NAMESPACE_URL, key + "/fixture-reference"),
        passed=1,
        synthetic=True,
    )


async def main() -> None:
    engine = engine_for(Settings())
    try:
        target = await verified_target(engine, Reader(config()))
        preview = prepare(fixture(target), target)
        if preview.payload()["draft"] is not True or preview.publication_authorized:
            raise Blocked("invalid_preview")
        print(
            json.dumps(
                dict(
                    target=target.model_dump(),
                    operation=str(preview.operation),
                    preview=preview.payload(),
                    publication_authorized=False,
                    repository_tests_run=False,
                )
            )
        )
    finally:
        await engine.dispose()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (Blocked, Failure) as exc:
        raise SystemExit(str(exc)) from None
    except Exception:
        raise SystemExit("check_unavailable") from None
