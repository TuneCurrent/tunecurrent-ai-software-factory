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
    page: Literal["metrics", "github", "events", "artifacts", "candidates"],
    db: DB,
    offset: Offset = 0,
) -> list[dict[str, str]]:
    rows = await db.execute(text(queries[page] + " limit 25 offset :off"), dict(off=offset))
    return [
        {k: str(v) if v is not None else "—" for k, v in row.items()} for row in rows.mappings()
    ]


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
