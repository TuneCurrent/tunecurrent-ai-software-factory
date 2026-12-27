from collections.abc import Callable, Coroutine
from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from asyncpg import PostgresError  # type: ignore[import-untyped]
from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from factory.api.jobs import DB, Offset
from factory.jobs import MissingRecord
from factory.models.reviews import CodeReview
from factory.planning.models import Strict
from factory.reviewing.draft import CATALOG
from factory.reviewing.evidence import Facts, aggregate
from factory.reviewing.service import Record, inspect


class Private(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def local(req: Request) -> Response:
            try:
                if (
                    not req.client
                    or req.client.host not in ("127.0.0.1", "::1")
                    or req.url.hostname not in ("localhost", "127.0.0.1", "::1")
                    or req.headers.get("sec-fetch-site") == "cross-site"
                ):
                    raise HTTPException(403)
                response = await handler(req)
            except HTTPException as exc:
                response = JSONResponse(
                    {
                        "detail": {
                            403: "Local access only",
                            404: "Record not found",
                            503: "Database unavailable",
                            412: "Source unavailable",
                        }.get(exc.status_code, "Request failed")
                    },
                    status_code=exc.status_code,
                )
            except RequestValidationError:
                response = JSONResponse({"detail": "Invalid request"}, status_code=422)
            except MissingRecord:
                response = JSONResponse({"detail": "Record not found"}, status_code=404)
            except (SQLAlchemyError, PostgresError, OSError, TimeoutError):
                response = JSONResponse({"detail": "Database unavailable"}, status_code=503)
            except Exception:
                response = JSONResponse({"detail": "Integrity check failed"}, status_code=409)
            response.headers["Cache-Control"] = "no-store"
            return response

        return local


router = APIRouter(prefix="/api", route_class=Private)


class Summary(Strict):
    id: UUID
    proposal: UUID
    repository: str
    created: datetime
    assessment: str
    origin: str
    state: str
    findings: int


class Detail(Strict):
    review: Record
    checksum: str
    state: str
    descriptions: dict[str, tuple[str, str, str]]


class Patch(Strict):
    facts: Facts
    state: str
    latest: UUID | None


class Diff(Strict):
    diff: str
    digest: str


@router.get("/reviews")
async def listing(
    db: DB, limit: Annotated[int, Query(ge=1, le=20)] = 10, offset: Offset = 0
) -> list[Summary]:
    rows = (
        await db.scalars(
            select(CodeReview)
            .order_by(CodeReview.created_at.desc(), CodeReview.id)
            .offset(offset)
            .limit(limit)
        )
    ).all()
    items = []
    for row in rows:
        r, state = await inspect(db, row)
        items.append(
            Summary(
                id=r.id,
                proposal=row.proposal_id,
                repository=r.facts.repository,
                created=r.created,
                assessment=r.opinion.assessment,
                origin=r.origin,
                state=state,
                findings=len(r.opinion.findings),
            )
        )
    return items


@router.get("/reviews/{uid}")
async def detail(uid: UUID, db: DB) -> Detail:
    row = await db.get(CodeReview, uid)
    if not row:
        raise MissingRecord
    r, state = await inspect(db, row)
    return Detail(
        review=r,
        state=state,
        checksum=row.checksum,
        descriptions={x.topic: CATALOG[x.topic] for x in r.opinion.findings},
    )


@router.get("/patches/{uid}/review-summary")
@router.get("/patches/{uid}/test-evidence")
async def summary(uid: UUID, db: DB) -> Patch:
    f, _, state = await aggregate(db, uid)
    latest = await db.scalar(
        select(CodeReview.id)
        .where(CodeReview.proposal_id == uid)
        .order_by(CodeReview.created_at.desc())
        .limit(1)
    )
    return Patch(facts=f, state=state, latest=latest)


@router.get("/patches/{uid}/diff")
async def diff(uid: UUID, db: DB) -> Diff:
    f, p, state = await aggregate(db, uid)
    if state != "current":
        raise HTTPException(412)
    return Diff(diff=p.diff, digest=f.diff_hash)
