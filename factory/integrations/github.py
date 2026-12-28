"""One explicitly authorized metadata scope. Never follow redirects."""

import asyncio
import json
import re
from typing import Any
from uuid import uuid4

import httpx
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from factory.config.settings import Settings
from factory.database import engine_for
from factory.integrations.storage import protected

URL = "https://api.github.com"
REPO = "TuneCurrent/tunecurrent-ai-music-feedback"


class Failure(Exception):
    pass


class Identity(BaseModel):
    id: int = Field(strict=True, gt=0)
    login: str = Field(pattern="^[a-zA-Z0-9-]{1,39}$")


class Repo(BaseModel):
    id: int = Field(strict=True, gt=0)
    full_name: str


def config() -> SecretStr:
    try:
        v = protected("github")

        def get(k: str) -> str:
            return v["FACTORY_GITHUB_" + k].get_secret_value()

        if get("API_URL") != URL or get("OWNER") + "/" + get("REPOSITORY") != REPO:
            raise Failure("policy")
        token = get("TOKEN")
        legacy = v.get("FACTORY_GITHUB_WEBHOOK_SECRET")
        if (
            not re.fullmatch("github_pat_[A-Za-z0-9_]{60,120}", token)
            or legacy is not None
            and token == legacy.get_secret_value()
        ):
            raise Failure("credentials")
        return SecretStr(token)
    except (OSError, KeyError, ValueError):
        raise Failure("credentials") from None


class Reader:
    def __init__(self, token: SecretStr, transport: httpx.AsyncBaseTransport | None = None):
        self.token = token
        self.transport = transport
        self.remaining: int | None = None
        self.disabled = False

    async def read(
        self, repo: str, pin: int | None = None, actor: int | None = None, *, poll: bool = False
    ) -> dict[str, Any]:
        if repo != REPO or self.disabled:
            raise Failure("policy")
        try:
            async with (
                asyncio.timeout(30),
                httpx.AsyncClient(
                    transport=self.transport, trust_env=False, timeout=6, follow_redirects=False
                ) as c,
            ):

                async def get(path: str) -> Any:
                    headers = {
                        "Authorization": "Bearer " + self.token.get_secret_value(),
                        "Accept": "application/vnd.github+json",
                        "X-GitHub-Api-Version": "2022-11-28",
                        "Accept-Encoding": "identity",
                    }
                    async with c.stream("GET", URL + path, headers=headers) as r:
                        left = r.headers.get("x-ratelimit-remaining")
                        if left and left.isdecimal():
                            self.remaining = int(left)
                        if r.status_code == 401:
                            self.disabled = True
                            raise Failure("authentication")
                        if (
                            r.status_code == 429
                            or r.status_code == 403
                            and (left == "0" or "retry-after" in r.headers)
                        ):
                            raise Failure("limited")
                        if r.status_code != 200:
                            raise Failure(
                                {403: "forbidden", 404: "missing"}.get(r.status_code, "remote")
                            )
                        if r.headers.get("content-encoding", "identity") != "identity":
                            raise Failure("encoding")
                        data = bytearray()
                        async for chunk in r.aiter_bytes(16384):
                            if len(data) + len(chunk) > 1048576:
                                raise Failure("oversized")
                            data.extend(chunk)
                        return json.loads(data)

                user = Identity.model_validate(await get("/user"))
                if actor and actor != user.id:
                    raise Failure("account")
                root = "/repos/" + REPO
                project = Repo.model_validate(await get(root))
                if project.full_name != REPO or pin and project.id != pin:
                    raise Failure("identity")
                sha = (await get(root + "/commits?sha=main&per_page=1"))[0]["sha"]
                if (
                    not re.fullmatch("[a-f0-9]{40}", sha)
                    or (await get(root + "/git/commits/" + sha))["sha"] != sha
                ):
                    raise Failure("commit")
                if poll:
                    from factory.integrations.poll import observations

                    records = []
                    for kind in ("issues", "pulls"):
                        for page in range(1, 7):
                            query = (
                                f"/{kind}?state=open&sort=updated&direction=desc"
                                f"&per_page=20&page={page}"
                            )
                            items = await get(root + query)
                            if (
                                not isinstance(items, list)
                                or len(items) > 20
                                or (page == 6 and items)
                            ):
                                raise Failure("page_limit")
                            records.extend(observations(project.id, kind, items))
                            if len(items) < 20:
                                break
                    return dict(records=records, sha=sha, remaining=self.remaining)
                counts = {}
                for kind in ("issues", "pulls"):
                    items = await get(root + "/" + kind + "?per_page=3&state=all")
                    if (
                        not isinstance(items, list)
                        or len(items) > 3
                        or any(type(i["number"]) is not int for i in items)
                    ):
                        raise Failure("page")
                    counts[kind] = len(items)
                return dict(
                    account=user.login,
                    actor=user.id,
                    repository=REPO,
                    repo_id=project.id,
                    sha=sha,
                    remaining=self.remaining,
                    **counts,
                )
        except Failure:
            raise
        except (TimeoutError, httpx.TimeoutException):
            raise Failure("timeout") from None
        except Exception:
            raise Failure("invalid_response") from None


async def check(e: AsyncEngine) -> dict[str, Any]:
    async with e.connect() as db:
        row = (await db.execute(text("select * from github_connection"))).one_or_none()
    try:
        reader = Reader(config())
        try:
            await reader.read("unauthorized/example")
        except Failure:
            pass
        else:
            raise Failure("policy")
        info = await reader.read(REPO, row.repo_id if row else None, row.actor if row else None)
    except Failure as f:
        async with e.begin() as db:
            await db.execute(text("update github_connection set status=:s"), dict(s=str(f)))
        raise
    async with e.begin() as db:
        if not await db.scalar(
            text("""insert into github_connection
  (id,repository,repo_id,account,actor,status,verified,remaining,sha,method)
  values(:id,:repository,:repo_id,:account,:actor,'connected',now(),:remaining,:sha,'fine_grained_pat')
  on conflict(repository) do update set status='connected',verified=now(),
  remaining=excluded.remaining,account=excluded.account
  where github_connection.repo_id=excluded.repo_id and github_connection.actor=excluded.actor
  returning id"""),
            dict(info, id=uuid4()),
        ):
            raise Failure("identity")
    return info


async def main() -> None:
    e = engine_for(Settings())
    try:
        print(await check(e))
    finally:
        await e.dispose()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Failure as f:
        raise SystemExit(str(f)) from None
    except Exception:
        raise SystemExit("unavailable") from None
