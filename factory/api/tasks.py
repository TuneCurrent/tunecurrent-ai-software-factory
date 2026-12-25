from collections.abc import Callable, Coroutine
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute

from factory.api.jobs import DB, Limit, Offset, Record
from factory.contracts import Approval, Decision, Specification, Submission
from factory.jobs import MissingRecord
from factory.models.tasks import ApprovalState, TaskRevision
from factory.tasks import Tasks, checked_spec


class ContractRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def bounded(request: Request) -> Response:
            if request.method == "POST":
                body = bytearray()
                async for part in request.stream():
                    if len(body) + len(part) > 65536:
                        raise HTTPException(413, "Contract too large")
                    body.extend(part)

                async def receive() -> dict[str, object]:
                    return {"type": "http.request", "body": bytes(body), "more_body": False}

                request = Request(request.scope, receive)
            try:
                return await handler(request)
            except RequestValidationError:
                raise HTTPException(422, "Invalid task request") from None

        return bounded


router = APIRouter(
    prefix="/api/jobs/{job_id}", tags=["Local task records"], route_class=ContractRoute
)


class RevisionView(Record):
    number: int
    digest: str
    specification: Specification
    state: Approval
    execution_not_authorized: Literal[True] = True


class AuditView(Record):
    job_id: UUID
    revision_id: UUID
    digest: str
    state: Approval
    actor_label: str | None
    verified_principal: None
    sequence: int
    execution_not_authorized: Literal[True] = True


def view(row: TaskRevision, state: ApprovalState) -> RevisionView:
    return RevisionView(
        id=row.id,
        created_at=row.created_at,
        number=row.number,
        digest=row.digest,
        specification=checked_spec(row),
        state=state.state,
    )


@router.post("/task-revisions", status_code=201)
async def submit(job_id: UUID, body: Submission, db: DB) -> RevisionView:
    return view(*await Tasks(db).submit(job_id, body))


@router.get("/task-revisions")
async def revisions(
    job_id: UUID, db: DB, limit: Limit = 25, offset: Offset = 0
) -> list[RevisionView]:
    return [view(*row) for row in await Tasks(db).revisions(job_id, limit, offset)]


@router.get("/task-revisions/{revision_number}")
async def revision(job_id: UUID, revision_number: int, db: DB) -> RevisionView:
    if not 1 <= revision_number <= 2147483647:
        raise HTTPException(422, "Invalid revision")
    rows = await Tasks(db).revisions(job_id, 1, 0, revision_number)
    if not rows:
        raise MissingRecord
    return view(*rows[0])


@router.get("/approvals")
async def history(job_id: UUID, db: DB, limit: Limit = 25, offset: Offset = 0) -> list[AuditView]:
    return [AuditView.model_validate(row) for row in await Tasks(db).history(job_id, limit, offset)]


@router.post("/approvals", status_code=201)
async def decide(job_id: UUID, body: Decision, db: DB) -> AuditView:
    return AuditView.model_validate(await Tasks(db).decide(job_id, body))
