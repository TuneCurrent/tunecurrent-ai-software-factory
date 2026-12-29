import asyncio
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from sqlalchemy import text

from factory.api.jobs import DB, Offset
from factory.api.reviews import Private
from factory.integrations.storage import BUCKET, Conflict, Summary, client, verify

router = APIRouter(route_class=Private)
queries = {
    "performance": """select id as benchmark,created as historical_sample,revision,mode,config,
    b->'health'->>'median' api_median_ms,b->'dashboard'->>'median' dashboard_median_ms,
    b->'timeline'->>'median' timeline_median_ms,b->'workflow'->>'median' workflow_read_ms,
    b->'redis'->>'median' redis_ping_ms,b->'postgres'->>'median' postgres_ms,
    b->'inference'->>'median' inference_ms,b->'resources'->>'swap_mib' swap_mib,
    b->'resources'->>'free_percent' free_percent,b->>'recommended_inference_limit' inference_limit
    from (select *,body::jsonb b from factory_reports where kind='performance') r
    order by created desc""",
    "evaluations": """select id as run,mode,created,revision,config,
 b->>'suite' suite,b->>'model' model,b->>'model_digest' model_digest,
 b->>'count' cases,b->>'passed' passed,b->>'blocking' blocking,
 (b->>'passed')::int-lead((b->>'passed')::int) over
 (partition by config,mode,b->>'model_digest' order by created desc) as change_from_previous,
 (select string_agg(concat_ws(' ',x->>'kind',x->>'failures'),', ')
 from jsonb_array_elements(b->'cases') x where x->>'valid'='false' and mode='live') failures,
 (select sum((x->>'wall')::numeric) from jsonb_array_elements(b->'cases') x) seconds,
 (select sum((x->>'eval_count')::int) from jsonb_array_elements(b->'cases') x) output_tokens
 from (select *,body::jsonb b from factory_reports where kind='evaluations') r
 order by created desc""",
    "alerts": """select signal,severity,first_seen,last_seen,occurrences,acknowledged,resolved
    from operational_alerts order by resolved nulls first,last_seen desc""",
    "tasks": """select id,job_id,number,digest,created_at from task_revisions
    order by created_at desc""",
    "traces": """select created,id,phase,attempt,split_part(traceparent,'-',2) as trace
    from maintenance_probes order by created desc""",
    "approvals": """select id,kind,state,expires,digest,
body::jsonb->'target'->>'repository' repository,
coalesce(body::jsonb->'target'->>'head',body::jsonb->'target'->>'source') revision,
body::jsonb->'target'->>'tests' test_evidence,body::jsonb->'target'->>'reference' r2_reference,
case when state='pending' and expires>now() then 'Review in operator CLI'
else 'No pending decision' end required_action
from release_approvals order by created desc""",
    "deployments": """select o.id,a.kind,o.phase,o.updated as last_observation,o.result,
a.body::jsonb->'target'->>'cluster' cluster,a.body::jsonb->'target'->>'namespace' namespace,
a.body::jsonb->'target'->>'workload' workload,a.body::jsonb->'target'->>'source' revision,
a.body::jsonb->'target'->>'image' image,a.body::jsonb->'target'->>'manifest' manifest,
a.body::jsonb->'target'->>'previous' previous_manifest
from release_operations o join release_approvals a on a.id=o.approval
where a.kind in ('deploy','rollback') order by o.updated desc""",
    "observability": """select now() as observed,'responding' api,
(select max(heartbeat) from factory_workers where stopped is null) worker_heartbeat,
(select count(*) from workflow_outbox where phase in ('pending','retry','publishing')) backlog,
(select count(*) from factory_inference where phase!='done') occupied_slots,
(select count(*) from release_approvals where state='pending' and expires>now()) pending_approvals,
(select phase from release_operations order by updated desc limit 1) last_release_outcome,
(select count(*) from release_operations) release_operations,
(select updated from release_operations where phase in ('rolled_back','healthy')
 order by updated desc limit 1) last_verified_staging,
(select phase from maintenance_probes order by created desc limit 1) last_probe""",
    "artifacts": """select distinct on (o.object_key) split_part(o.object_key,'/',4) as artifact,
r.id as reference,e.source,e.digest as source_digest,o.sha256 as representation_digest,
e.size as bytes,e.workflow,o.retention,r.created as verified,e.epoch as attempts,e.result,
e.phase,'Cloudflare R2' as provider from artifact_objects o join artifact_references r
using(object_key) join artifact_exports e on e.id=r.operation
order by o.object_key,r.created desc""",
    "github": """select status,method,account,actor,repository,repo_id,verified,remaining,
sha as main_baseline
from github_connection""",
    "events": """select i.kind,i.action,g.repository,i.created as received,i.synthetic,
case when i.action='observed' then 'GitHub poll' else 'Signed webhook' end as source,
i.id as event,i.duplicates,coalesce(o.phase,'ping') as processing,
c.id as candidate from github_inbox i join github_connection g using(repo_id)
left join github_outbox o on i.id=o.event left join github_candidates c on c.event=i.id
order by i.created desc""",
    "candidates": """select concat(i.kind,' ',i.action) as title,g.repository,i.number,i.sha,
c.status,c.id as candidate,c.event,i.synthetic,i.duplicates,'unchecked' as freshness
from github_candidates c join github_inbox i on i.id=c.event
join github_connection g using(repo_id) order by c.created desc""",
    "metrics": """select (select count(*) from artifact_objects) as verified_objects,
(select coalesce(sum(e.size),0) from (select distinct object_key,size from artifact_exports
where phase='committed') e) as referenced_bytes,
(select count(*) from artifact_exports where phase in ('uploading','retry')) as pending_exports,
(select count(*) from artifact_exports where result='reconciled') as reconciled,
(select status from github_connection limit 1) as github,
count(*) as accepted_events,coalesce(sum(duplicates),0) as suppressed,
(select count(*) from github_candidates) as pending_review from github_inbox""",
}


@router.get("/api/ledger/{page}")
async def ledger(
    page: Literal[
        "performance",
        "evaluations",
        "alerts",
        "tasks",
        "traces",
        "approvals",
        "deployments",
        "observability",
        "metrics",
        "github",
        "events",
        "artifacts",
        "candidates",
    ],
    db: DB,
    offset: Offset = 0,
) -> list[dict[str, str]]:
    rows = await db.execute(text(queries[page] + " limit 25 offset :off"), dict(off=offset))
    result = [
        {k: str(v) if v is not None else "—" for k, v in row.items()} for row in rows.mappings()
    ]

    if page == "observability" and result:
        import os

        if os.getenv("FACTORY_KIND") == "1":
            import httpx

            await db.commit()
            async with httpx.AsyncClient(timeout=1, trust_env=False) as h:
                result[0]["cluster"] = "kind-tunecurrent-factory"
                try:
                    r = await h.get(
                        "http://prometheus.factory-monitoring:9090/api/v1/query",
                        params={"query": "up"},
                    )
                    r.raise_for_status()
                    up = {
                        x["metric"]["job"]
                        for x in r.json()["data"]["result"]
                        if x["value"][1] == "1"
                    }
                    expected = {"api", "workflow", "maintenance", "publisher", "poller"}
                    result[0]["scraped_services"] = f"{len(expected & up)} of 5"
                except (httpx.HTTPError, KeyError, ValueError, TypeError, IndexError):
                    result[0]["scraped_services"] = "unavailable"
                from factory.operations import MONITORS, unavailable

                statuses = await asyncio.gather(*(unavailable(h, name) for name in MONITORS))
                for name, down in zip(MONITORS, statuses, strict=True):
                    result[0][name] = "unavailable" if down else "reachable"
    return result


@router.get("/api/ledger/artifacts/{ref}")
async def content(ref: UUID, db: DB) -> Summary:
    row = (
        await db.execute(
            text("""select e.*,o.sha256 from artifact_references r
 join artifact_objects o using(object_key) join artifact_exports e on e.id=r.operation
 where r.id=:id and e.phase='committed' and r.object_key=e.object_key and o.bucket=:b"""),
            dict(id=ref, b=BUCKET),
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(404)
    a = Summary.model_validate_json(row.representation)
    if (
        a.key() != row.object_key
        or a.source != row.source
        or a.digest != row.digest
        or len(a.data()) != row.size
        or not a.key().endswith(row.sha256 + ".json")
    ):
        raise HTTPException(412)
    await db.commit()
    try:
        if await asyncio.to_thread(lambda: verify(client(), a)):
            return a
    except Conflict:
        pass
    except Exception:
        raise HTTPException(503) from None
    raise HTTPException(412)
