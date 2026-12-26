"""No grant issuance command. Execution requires the protected operator file."""

import argparse
import asyncio
import json
from typing import NoReturn
from uuid import UUID

from sqlalchemy.ext.asyncio import async_sessionmaker

from factory.config.settings import Settings
from factory.database import engine_for
from factory.testing import jobs
from factory.testing.runtime import definition


async def dispatch(
    action: str, uid: UUID, proposal: UUID | None, variant: str
) -> dict[str, object]:
    cfg = Settings()
    if (cfg.postgres_host, cfg.postgres_port, cfg.postgres_user, cfg.postgres_db) != (
        "127.0.0.1",
        55436,
        "factory",
        "factory",
    ):
        raise ValueError
    engine = engine_for(cfg)
    s = async_sessionmaker(engine)
    try:
        if action == "cancel":
            await jobs.cancel(s, uid)
        if action in ("run", "recover"):
            await jobs.run(s, uid, recover=action == "recover")
        async with s.begin() as db:
            if action in ("plan", "request"):
                if proposal is None:
                    raise ValueError
                p = await jobs.proposal(db, proposal)
                if action == "plan":
                    await jobs.materialize(db, p, variant)
                    return dict(plan=jobs.plan(p, variant), binding=jobs.binding(p, variant))
                row = await jobs.request(db, uid, p, variant)
            else:
                row, p = await jobs.load(db, uid)
            result: dict[str, object] = dict(
                job=str(uid), phase=row.phase, binding=row.binding, plan=jobs.plan(p, row.variant)
            )
            if action == "verify":
                result["authorized"] = str((await jobs.check(db, row, p)).authorization)
            if action == "review" or row.evidence:
                result.update(jobs.review(row))
                result["status"] = json.loads(row.evidence or "")["result"]["status"]
            return result
    finally:
        await engine.dispose()


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        self.exit(2, '{"error":"invalid_arguments"}\n')


def main() -> int:
    parser = Parser(allow_abbrev=False)
    parser.add_argument("--human", action="store_true")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("definitions")
    for name in ("plan", "request", "verify", "run", "status", "cancel", "review", "recover"):
        cmd = sub.add_parser(name, allow_abbrev=False)
        if name != "plan":
            cmd.add_argument("job", type=UUID)
        if name in ("request", "plan"):
            cmd.add_argument("proposal", type=UUID)
            cmd.add_argument("variant", choices=("original", "patched"))
        if name == "run":
            cmd.add_argument("--live", action="store_true", required=True)
    args = parser.parse_args()
    try:
        result = (
            definition()
            if args.action == "definitions"
            else asyncio.run(
                dispatch(
                    args.action,
                    getattr(args, "job", UUID(int=0)),
                    getattr(args, "proposal", None),
                    getattr(args, "variant", ""),
                )
            )
        )
    except Exception:
        print('{"error":"denied_or_unavailable"}')
        return 2
    print(json.dumps(result, sort_keys=True, indent=2 if args.human else None))
    return int(args.action in ("run", "recover", "review") and result.get("status") != "passed")


if __name__ == "__main__":
    raise SystemExit(main())
