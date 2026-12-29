"""Read-only verification by default. Host-only explicit incident acknowledgment."""

import asyncio
import sys

from sqlalchemy import text

from factory.config.settings import Settings
from factory.database import engine_for
from factory.operations import QUERY, TIMELINE, record
from factory.releases import Denied, key


async def main(args: list[str]) -> None:
    e = engine_for(Settings())
    try:
        async with e.begin() as db:
            if args:
                if len(args) != 3 or args[0] != "ack":
                    raise Denied
                key()
                if not await db.scalar(
                    text("""update operational_alerts set acknowledged=now()
 where signal=:s and first_seen::text=:t and acknowledged is null and resolved is null
 returning signal"""),
                    dict(s=args[1], t=args[2]),
                ):
                    raise Denied
                return
            for uid in await db.scalars(
                text("select id from workflow_instances order by created limit 25")
            ):
                rows = (await db.execute(text(TIMELINE), dict(w=uid, off=0))).all()
                print(uid, len(rows))
            print([s for s, active in await db.execute(text(QUERY)) if active])
            for active in [True, True, False]:
                await record(db, "synthetic", active)
            if not await db.scalar(
                text("""select occurrences=2 and resolved is not null
 from operational_alerts where signal='synthetic'""")
            ):
                raise RuntimeError
            await db.rollback()
    finally:
        await e.dispose()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
