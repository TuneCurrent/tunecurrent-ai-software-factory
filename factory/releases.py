"""Host-only release authority. No approval material is delivered to workloads."""

import hmac
import json
import os
import stat
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import Any, Literal
from uuid import UUID, uuid4

from pydantic import Field, model_validator
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from factory.contracts import Digest
from factory.planning.models import Strict


class Denied(Exception):
    pass


def key(init: bool = False) -> bytes:
    root = Path(".factory")
    if root.is_symlink() or root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o022:
        raise Denied
    p = root / "release.key"
    if init:
        with os.fdopen(os.open(p, os.O_EXCL | os.O_CREAT | os.O_WRONLY, 0o600), "wb") as f:
            f.write(os.urandom(32))
    with os.fdopen(os.open(p, os.O_NOFOLLOW | os.O_RDONLY | os.O_NONBLOCK), "rb") as f:
        st = os.fstat(f.fileno())
        if (
            not stat.S_ISREG(st.st_mode)
            or st.st_nlink != 1
            or st.st_uid != os.getuid()
            or st.st_mode & 0o777 != 0o600
            or st.st_size != 32
        ):
            raise Denied
        return f.read(32)


def digest(value: bytes) -> str:
    return sha256(value).hexdigest()


class Merge(Strict):
    kind: Literal["merge", "ready"]
    publication: UUID
    repo_id: int = Field(gt=0)
    repository: Literal["TuneCurrent/tunecurrent-ai-music-feedback"]
    number: Literal[1]
    head: str = Field(pattern="^[a-f0-9]{40}$")
    base: str = Field(pattern="^[a-f0-9]{40}$")
    branch: Literal["main"] = "main"
    strategy: Literal["merge"] = "merge"
    patch: Digest
    tests: Digest
    review: Digest
    reference: UUID


class Deployment(Strict):
    kind: Literal["deploy", "rollback"]
    repository: Literal["TuneCurrent/tunecurrent-ai-music-feedback", "synthetic"]
    repo_id: int = Field(ge=0)
    source: str = Field(pattern="^[a-f0-9]{40}$")
    build: Digest
    image: str = Field(pattern="^sha256:[0-9a-f]{64}$")
    provenance: Digest
    manifest: Digest
    cluster: UUID
    context: Literal["kind-tunecurrent-factory"] = "kind-tunecurrent-factory"
    namespace: Literal["factory-staging"] = "factory-staging"
    workload: Literal["rollout-demo", "music-staging"]
    environment: Literal["staging"] = "staging"
    verification: Literal["ready-image-http-v1"] = "ready-image-http-v1"
    previous: Digest | None


class Approval(Strict):
    version: Literal["release-v1"] = "release-v1"
    id: UUID
    target: Merge | Deployment
    operator: Digest
    created: datetime
    expires: datetime

    @model_validator(mode="after")
    def validate_time(self) -> "Approval":
        if (
            not self.created.tzinfo
            or not self.expires.tzinfo
            or not timedelta(0) < self.expires - self.created <= timedelta(hours=24)
        ):
            raise ValueError("expiry")
        return self

    def body(self) -> str:
        return json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))

    def checksum(self) -> str:
        return digest(self.body().encode())

    def sign(self, k: bytes, state: str) -> str:
        if len(k) != 32 or self.operator != digest(k):
            raise Denied
        return hmac.digest(
            k, ("release-v1/" + state + "/" + self.checksum()).encode(), "sha256"
        ).hex()


async def audit(conn: Any, a: Approval, k: bytes, state: str) -> None:
    sig = a.sign(k, state)
    await conn.execute(
        text("""insert into release_approval_events(id,approval,decision,signature)
 values(:event,:id,:state,:sig)"""),
        dict(event=uuid4(), id=a.id, state=state, sig=sig),
    )
    await conn.execute(
        text("update release_approvals set state=:state,signature=:sig where id=:id"),
        dict(state=state, sig=sig, id=a.id),
    )


async def request(e: AsyncEngine, k: bytes, target: Merge | Deployment) -> Approval:
    async with e.begin() as c:
        await c.execute(text("select pg_advisory_xact_lock(240001)"))
        now = await c.scalar(text("select clock_timestamp()"))
        a = Approval(
            id=uuid4(),
            target=target,
            operator=digest(k),
            created=now,
            expires=now + timedelta(hours=24),
        )
        for r in await c.execute(
            text("""select * from release_approvals where kind=:kind
  and state in ('pending','approved') for update"""),
            dict(kind=target.kind),
        ):
            old = validate(r, k)
            if old.target == target and old.expires > now:
                return old
            if old.expires <= now:
                await audit(c, old, k, "expired")
            elif isinstance(target, Merge):
                await audit(c, old, k, "superseded")
        await c.execute(
            text("""insert into release_approvals(id,kind,body,digest,signature,expires,state)
  values(:id,:kind,:body,:digest,:sig,:expires,'pending')"""),
            dict(
                id=a.id,
                kind=target.kind,
                body=a.body(),
                digest=a.checksum(),
                sig=a.sign(k, "pending"),
                expires=a.expires,
            ),
        )
        await audit(c, a, k, "pending")
        return a


def validate(r: Any, k: bytes) -> Approval:
    if not r:
        raise Denied
    a = Approval.model_validate_json(r.body)
    if (
        a.id != r.id
        or a.expires != r.expires
        or r.kind != a.target.kind
        or a.checksum() != r.digest
        or not hmac.compare_digest(a.sign(k, r.state), r.signature)
    ):
        raise Denied
    return a


async def decide(e: AsyncEngine, k: bytes, uid: UUID, checksum: str, decision: str) -> Approval:
    async with e.begin() as c:
        r = (
            await c.execute(
                text("select * from release_approvals where id=:id for update"), dict(id=uid)
            )
        ).first()
        if r is None:
            raise Denied
        a = validate(r, k)
        if a.checksum() != checksum or (r.state, decision) not in {
            ("pending", "approved"),
            ("pending", "rejected"),
            ("pending", "superseded"),
            ("approved", "superseded"),
            ("approved", "revoked"),
            ("approved", "consumed"),
        }:
            raise Denied
        if a.expires <= await c.scalar(text("select clock_timestamp()")):
            await audit(c, a, k, "expired")
        else:
            await audit(c, a, k, decision)
            if decision == "consumed":
                await c.execute(
                    text("""insert into release_operations(id,approval,phase,epoch,updated,result)
     values(:id,:id,'reserved',1,clock_timestamp(),'')"""),
                    dict(id=a.id),
                )
            return a
    raise Denied


async def fence(
    e: AsyncEngine, a: Approval, k: bytes, phase: str, new: str, result: str = "", epoch: int = 1
) -> None:
    allowed = {
        "merge": {"verified"},
        "deploy": {"healthy", "failed"},
        "rollback": {"rolled_back", "failed"},
    }
    if (phase, new) != ("reserved", "dispatched") and not (
        phase == "dispatched" and new in allowed.get(a.target.kind, set())
    ):
        raise Denied
    async with e.begin() as c:
        if not await c.scalar(
            text("""update release_operations set phase=:new,result=:result,
  updated=clock_timestamp() where id=:id and approval=:id and phase=:phase and epoch=:epoch
  and exists(select 1 from release_approvals where id=:id and digest=:digest and
  state='consumed' and signature=:sig and (:new!='dispatched' or expires>clock_timestamp()))
  returning id"""),
            dict(
                id=a.id,
                new=new,
                result=result,
                phase=phase,
                epoch=epoch,
                digest=a.checksum(),
                sig=a.sign(k, "consumed"),
            ),
        ):
            raise Denied
