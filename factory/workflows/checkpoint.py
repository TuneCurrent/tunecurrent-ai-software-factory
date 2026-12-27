"""The pinned saver funnels both aput and aput_writes through _cursor."""

import json
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID

from langgraph.checkpoint.base import get_serializable_checkpoint_metadata
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.types import Interrupt
from psycopg import AsyncConnection
from psycopg.rows import DictRow, dict_row
from psycopg_pool import AsyncConnectionPool
from sqlalchemy import URL, text
from sqlalchemy.ext.asyncio import AsyncSession

from factory.workflows.state import STAGES, Decision, Gate, State
from factory.workflows.store import Lease, Lost


class Codec:
    """JSON only. Reconstruct just the single known LangGraph control type."""

    def dumps_typed(self, obj: Any) -> tuple[str, bytes]:
        tag = "json1"
        if isinstance(obj, (tuple, list)) and len(obj) == 1 and isinstance(obj[0], Interrupt):
            tag = "interrupt1"
            obj = [obj[0].id, obj[0].value]
        data = json.dumps(obj, allow_nan=False).encode()
        self.loads_typed((tag, data))
        return tag, data

    def loads_typed(self, data: tuple[str, bytes]) -> Any:
        tag, b = data
        if len(b) > 32768:
            raise ValueError
        x = json.loads(b)
        if tag == "interrupt1":
            iid, v = x
            if not re.fullmatch("[a-f0-9]{32}", iid):
                raise ValueError
            Gate.model_validate_json(json.dumps(v))
            return (Interrupt(value=v, id=iid),)
        if tag != "json1":
            raise ValueError
        if x is None or x in STAGES:
            return x
        if isinstance(x, dict) and set(x) == {"payload"}:
            validate(x["payload"])
        elif isinstance(x, str):
            validate(x)
        elif isinstance(x, list) and len(x) == 1:
            Decision.model_validate_json(x[0])
        else:
            raise ValueError("unsupported channel")
        return x


def validate(raw: str) -> State:
    if len(raw) > 16384:
        raise ValueError
    s = State.model_validate_json(raw)
    if tuple(h.stage for h in s.history) != STAGES[: len(s.history)] or any(
        h.operation != s.operation(h.stage) for h in s.history
    ):
        raise ValueError
    return s


# Cover metadata, native JSON, channel blobs and pending writes in one bounded seal.
SEAL = (
    """SELECT encode(sha256(convert_to(string_agg(v,'|' ORDER BY v),'UTF8')),'hex') FROM ("""
    + " UNION ALL ".join(
        f"SELECT to_jsonb(t)::text v FROM factory_graph_v1.{table} t WHERE thread_id=:key"
        for table in ("checkpoints", "checkpoint_blobs", "checkpoint_writes")
    )
    + ") q"
)


async def verify(db: AsyncSession, w: UUID) -> None:
    row = (
        await db.execute(
            text(f"""SELECT version,seal,({SEAL}) actual FROM workflow_instances
 WHERE id=:w"""),
            dict(w=w, key=str(w)),
        )
    ).one()
    if row.version != "pricing-v1" or row.seal != row.actual:
        raise ValueError("checkpoint integrity")


class Saver(AsyncPostgresSaver):
    def __init__(self, pool: AsyncConnectionPool[AsyncConnection[DictRow]], lease: Lease):
        super().__init__(pool, serde=Codec())
        self.pool = pool
        self.lease = lease

    @asynccontextmanager
    async def _cursor(self, *, pipeline: bool = False) -> AsyncIterator[Any]:
        lease = self.lease
        async with (
            self.pool.connection() as conn,
            conn.transaction(),
            conn.cursor(binary=True) as cur,
        ):
            if pipeline:
                await cur.execute(
                    """SELECT 1 FROM public.workflow_ownership WHERE workflow=%s
      AND owner=%s AND epoch=%s AND expires>clock_timestamp() FOR UPDATE""",
                    (lease.w, lease.o, lease.e),
                )
                if not await cur.fetchone():
                    raise Lost
            yield cur
            if pipeline:
                sql = SEAL.replace(":key", "%s")
                await cur.execute(
                    "UPDATE public.workflow_instances SET seal=("
                    + sql
                    + "),updated=clock_timestamp() WHERE id=%s",
                    (str(lease.w),) * 3 + (lease.w,),
                )

    async def aput(self, config: Any, checkpoint: Any, metadata: Any, new_versions: Any) -> Any:
        self.bound(config)
        meta = dict(get_serializable_checkpoint_metadata(config, metadata))
        if set(meta) - {
            "source",
            "step",
            "parents",
            "thread_id",
            "langgraph_checkpoint_ns",
            "run_id",
        }:
            raise ValueError("unexpected metadata")
        if (
            meta.get("source") not in ("input", "loop")
            or meta.get("parents")
            or type(meta.get("step")) is not int
        ):
            raise ValueError("invalid metadata")
        for name in ("run_id", "thread_id"):
            if name in meta:
                UUID(str(meta[name]))
        for name, value in checkpoint["channel_values"].items():
            if name not in ("payload", "__start__") and not (
                name.startswith("branch:to:") and name[10:] in STAGES and value is None
            ):
                raise ValueError("unsupported topology")
        if "payload" in checkpoint["channel_values"]:
            if validate(checkpoint["channel_values"]["payload"]).task.workflow_id != self.lease.w:
                raise Lost
        return await super().aput(config, checkpoint, metadata, new_versions)

    async def aput_writes(
        self, config: Any, writes: Any, task_id: str, task_path: str = ""
    ) -> None:
        self.bound(config)
        await super().aput_writes(config, writes, task_id, task_path)

    def bound(self, config: Any) -> None:
        c = config["configurable"]
        if c["thread_id"] != str(self.lease.w) or c.get("checkpoint_ns", "") != "":
            raise Lost

    async def adelete_thread(self, thread_id: str) -> None:
        raise Lost


@asynccontextmanager
async def pool(url: URL) -> AsyncIterator[AsyncConnectionPool[AsyncConnection[DictRow]]]:
    if url.host != "127.0.0.1" or not (
        (url.port, url.database) == (55436, "factory")
        or url.port == 55437
        and re.fullmatch("plan_[a-f0-9]{32}", url.database or "")
    ):
        raise Lost
    p: AsyncConnectionPool[AsyncConnection[DictRow]] = AsyncConnectionPool(
        kwargs=dict(
            host=url.host,
            port=url.port,
            dbname=url.database,
            user=url.username,
            password=url.password,
            connect_timeout=3,
            row_factory=dict_row,
            prepare_threshold=0,
            options="-c search_path=factory_graph_v1 -c statement_timeout=10000 "
            "-c lock_timeout=3000",
        ),
        open=False,
        min_size=1,
        max_size=2,
        timeout=4,
    )
    async with p:
        await p.wait(5)
        yield p
