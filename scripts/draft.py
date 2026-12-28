import argparse
import asyncio
import json
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from factory.config.settings import Settings
from factory.database import engine_for
from factory.integrations.publication import Blocked, preflight


async def run(workflow: UUID, reference: UUID) -> None:
    e = engine_for(Settings())
    try:
        async with AsyncSession(e) as db, db.begin():
            await db.execute(text("set transaction isolation level repeatable read, read only"))
            preview = await preflight(db, workflow, reference)
            print(json.dumps(dict(preview=preview.payload(), publication_authorized=False)))
    finally:
        await e.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("workflow", type=UUID)
    parser.add_argument("reference", type=UUID)
    args = parser.parse_args()
    try:
        asyncio.run(run(args.workflow, args.reference))
    except Blocked as exc:
        raise SystemExit(str(exc)) from None
    except Exception:
        raise SystemExit("preflight_unavailable") from None
