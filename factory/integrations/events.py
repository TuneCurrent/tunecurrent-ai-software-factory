import hmac
import json
import re
from hashlib import sha256
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from factory.integrations.github import REPO


def positive(value: Any) -> int:
    if type(value) is not int or not 0 < value < 2**63:
        raise ValueError
    return int(value)


def parse(
    raw: bytes, signature: str, secret: bytes, event: str, hook: str
) -> dict[str, Any] | None:
    if (
        len(secret) < 32
        or not re.fullmatch("sha256=[a-f0-9]{64}", signature)
        or not hmac.compare_digest(signature, "sha256=" + hmac.digest(secret, raw, "sha256").hex())
    ):
        raise HTTPException(401)
    p = json.loads(raw)
    if not isinstance(p, dict) or not event:
        raise ValueError
    if event not in ("issues", "pull_request", "push", "ping"):
        return None
    if p["repository"]["full_name"] != REPO:
        raise HTTPException(403)
    repo = positive(p["repository"]["id"])
    sender = positive(p["sender"]["id"])
    action = p.get("action", event)
    number = None
    sha = None
    if event in ("issues", "pull_request"):
        issue = event == "issues"
        if action not in (("opened", "edited", "reopened") if issue else ("opened", "synchronize")):
            return None
        obj = p["issue" if issue else event]
        number = positive(obj["number"])
        if not issue:
            sha = obj["head"]["sha"]
        identity = [positive(obj["id"]), number, obj["updated_at"], sha]
        if issue:
            identity.extend([obj.get("title"), obj.get("body")])
    elif event == "push":
        if p["ref"] != "refs/heads/main" or p.get("deleted"):
            return None
        sha = p["after"]
        if not re.fullmatch("[0-9a-f]{40}", p["before"]):
            raise ValueError
        identity = [p["before"], sha]
    else:
        if str(positive(p["hook_id"])) != hook:
            raise ValueError
        identity = [hook]
    if event in ("push", "pull_request") and not re.fullmatch("[0-9a-f]{40}", sha or ""):
        raise ValueError
    if event in ("push", "ping") and action != event:
        raise ValueError
    synthetic = p.get("factory_synthetic") is True
    semantic = sha256(
        json.dumps([repo, event, action, identity, synthetic], sort_keys=True).encode()
    ).hexdigest()
    return dict(
        repo=repo,
        sender=sender,
        action=action,
        kind=event,
        num=number,
        sha=sha,
        synthetic=synthetic,
        semantic=semantic,
        digest=sha256(raw).hexdigest(),
    )


async def ingest(engine: AsyncEngine, delivery: UUID, data: dict[str, Any]) -> dict[str, str]:
    async with engine.begin() as db:
        return await record(db, data, delivery)


async def record(
    db: AsyncConnection, data: dict[str, Any], delivery: UUID | None = None
) -> dict[str, str]:
    await db.execute(text("select pg_advisory_xact_lock(180002)"))
    if not await db.scalar(
        text("""select true from github_connection
where repository=:name and repo_id=:repo"""),
        dict(name=REPO, repo=data["repo"]),
    ):
        raise HTTPException(403)
    if delivery is None:
        existing = await db.scalar(
            text("select id from github_inbox where semantic=:semantic"), data
        )
        if existing:
            return {"status": "duplicate", "event": str(existing)}
    prior = (
        await db.execute(
            text("""select d.digest,i.semantic from github_deliveries d
join github_inbox i on i.id=d.event where d.id=:d"""),
            dict(d=delivery),
        )
    ).first()
    if prior and (prior.digest != data["digest"] or prior.semantic != data["semantic"]):
        raise HTTPException(409)
    event = await db.scalar(
        text("""update github_inbox set duplicates=duplicates+1
where semantic=:semantic returning id"""),
        data,
    )
    result = "duplicate"
    if not event:
        if (
            await db.scalar(text("""select count(*) from github_outbox where phase!='done'"""))
            >= 64
        ):
            raise HTTPException(503)
        result = "accepted"
        event = uuid4()
        await db.execute(
            text("""insert into github_inbox
(id,semantic,kind,action,repo_id,sender,number,sha,synthetic,duplicates)
values(:id,:semantic,:kind,:action,:repo,:sender,:num,:sha,:synthetic,0)"""),
            dict(data, id=event),
        )
        if data["kind"] != "ping":
            await db.execute(
                text("""insert into github_outbox(event,phase,attempt,due)
 values(:id,'pending',0,now())"""),
                dict(id=event),
            )
    if delivery is not None and not prior:
        await db.execute(
            text("""insert into github_deliveries(id,event,digest)
values(:id,:event,:digest)"""),
            dict(id=delivery, event=event, digest=data["digest"]),
        )
    return {"status": result, "event": str(event)}
