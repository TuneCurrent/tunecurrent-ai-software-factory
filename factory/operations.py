"""Fixed-cardinality local incidents, sampled independently of dispatch."""

import asyncio
from typing import Any

import httpx
from sqlalchemy import text

from factory.config.settings import Settings
from factory.database import engine_for
from factory.workers.broker import connection

SIGNALS = {
    "workflow_failure": "select 1 from workflow_instances "
    "where status in ('failed','waiting_for_operator_investigation')",
    "dispatch_exhausted": "select 1 from workflow_outbox "
    "where phase in ('exhausted','investigate')",
    "dispatch_overdue": """select 1 from workflow_outbox where phase in
 ('pending','retry','publishing','published') and eligible<now()-interval '5 minutes'""",
    "worker_stale": """select 1 where not exists(select 1 from factory_workers
 where stopped is null and heartbeat>now()-interval '90 seconds')""",
    "review_pending": """select 1 from workflow_instances where status like 'waiting%'
 union all select 1 from release_approvals where state='pending' and expires>now()""",
    "artifact_failure": "select 1 from artifact_exports "
    "where phase in ('failed','conflict','investigate')",
    "github_auth": "select 1 from github_connection where status!='connected'",
    "github_poll_stale": "select 1 from github_connection "
    "where verified<now()-interval '12 minutes'",
    "inference_ambiguous": "select 1 from factory_inference where phase='ambiguous'",
    "release_failure": """select 1 from (select distinct on (a.body::jsonb->'target'->>'workload')
 phase from release_operations o join release_approvals a on a.id=o.approval
 where kind in ('deploy','rollback') order by a.body::jsonb->'target'->>'workload',
 o.updated desc) latest where phase in ('failed','investigate')""",
}
MONITORS = {
    "prometheus": "9090/-/ready",
    "grafana": "3000/api/health",
    "jaeger": "16686/api/services",
    "collector": "4318/v1/traces",
}
QUERY = " union all ".join(f"select '{name}',exists({sql})" for name, sql in SIGNALS.items())


async def record(db: Any, signal: str, active: bool) -> None:
    if signal not in {*SIGNALS, *MONITORS, "redis", "database", "resource_pressure", "synthetic"}:
        raise ValueError
    severity = (
        "information"
        if signal == "review_pending"
        else "warning"
        if signal in {*MONITORS, "github_poll_stale", "synthetic"}
        else "critical"
    )
    if active:
        await db.execute(
            text("""insert into operational_alerts as a
 (signal,severity,first_seen,last_seen,occurrences) values(:s,:v,now(),now(),1)
 on conflict(signal) do update set last_seen=now(),resolved=null,
 first_seen=case when a.resolved is null then a.first_seen else now() end,
 acknowledged=case when a.resolved is null then a.acknowledged end,
 occurrences=case when a.resolved is null then a.occurrences+1 else 1 end"""),
            dict(s=signal, v=severity),
        )
    else:
        await db.execute(
            text("""update operational_alerts set resolved=now()
 where signal=:s and resolved is null"""),
            dict(s=signal),
        )


async def unavailable(h: httpx.AsyncClient, n: str) -> bool:
    try:
        r = await h.get(f"http://{n}.factory-monitoring:{MONITORS[n]}")
        return not (r.is_success or n == "collector" and r.status_code == 405)
    except httpx.HTTPError:
        return True


async def scan(outage: bool) -> None:
    e = engine_for(Settings())
    try:
        async with httpx.AsyncClient(timeout=2, trust_env=False) as h:
            statuses = dict(
                zip(
                    MONITORS,
                    await asyncio.gather(*(unavailable(h, n) for n in MONITORS)),
                    strict=True,
                )
            )
        try:
            statuses["redis"] = not await asyncio.to_thread(connection(False).ping)
        except Exception:
            statuses["redis"] = True
        async with e.begin() as db:
            if outage:
                await record(db, "database", True)
            statuses["database"] = False
            for name, active in await db.execute(text(QUERY)):
                statuses[name] = active
            for name, active in statuses.items():
                await record(db, name, active)
    finally:
        await e.dispose()


TIMELINE = """select * from (
select created as observed,'workflow created' as activity,id as event,revision_id as reference,
 null::float as seconds from workflow_instances where id=:w
union all select created,kind,id,reference,null from workflow_events where workflow=:w
union all select created,stage||' started',id,attempt,null from workflow_operations
 where workflow=:w
union all select completed,stage||' '||phase,id,artifact,extract(epoch from completed-created)
 from workflow_operations where workflow=:w and completed is not null
union all select created,'dispatch queued',id,message,null from workflow_outbox
 where workflow=:w
union all select created,'worker delivery',id,worker,null from workflow_deliveries
 where workflow=:w
union all select finished,'delivery '||outcome,id,worker,extract(epoch from finished-created)
 from workflow_deliveries where workflow=:w and finished is not null
union all select created,'failure '||category,id,event,null from workflow_failures
 where workflow=:w
union all select created,'cancellation',id,null,null from workflow_cancellations
 where workflow=:w
union all select created,'decision recorded',id,checkpoint,null from workflow_commands
 where workflow=:w
union all select created,'artifact export requested',id,source,null from artifact_exports
 where workflow=:w
union all select d.created_at,'task '||d.state,d.id,d.revision_id,null from task_decisions d
 join workflow_instances w on w.revision_id=d.revision_id where w.id=:w
) events order by observed,event,activity limit 25 offset :off"""
