"""No public execution entry point. DB validation and transfer are separate."""

import base64
import hashlib
import json

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from factory.contracts import Approval, Specification
from factory.jobs import Jobs
from factory.repositories.git import MAX_TOTAL
from factory.repositories.policy import paths_ok
from factory.repositories.workspace import Snapshot, TaskKey
from factory.retrieval.source import MAX_FILE
from factory.sandbox.models import Policy
from factory.tasks import Tasks, checked_spec


def encode(snapshot: Snapshot, key: TaskKey, spec: Specification, policy: Policy) -> bytes:
    snapshot.require_active()
    manifest = snapshot.manifest
    policy.check_budget(spec.resources)
    paths = tuple(p for p, _ in manifest.files)
    paths_ok(paths)
    if (
        manifest.task != key
        or key.job_id != spec.job_id
        or key.digest != spec.digest()
        or manifest.base_sha != spec.base_sha
        or manifest.repository != spec.repository
        or manifest.execution_not_authorized is not True
        or "read_code" not in spec.operations
        or not set(paths) <= set(spec.paths)
        or tuple(sorted(paths)) != paths
    ):
        raise ValueError("Manifest binding mismatch")
    total = 0
    records = []
    for path, digest in manifest.files:
        data = snapshot.read(path)
        total += len(data)
        if len(data) > MAX_FILE or total > MAX_TOTAL or hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("Invalid input bytes")
        records.append((path, digest, base64.b64encode(data).decode("ascii")))
    return json.dumps(records, separators=(",", ":")).encode()


async def verified_input(
    sessions: async_sessionmaker[AsyncSession], snapshot: Snapshot, key: TaskKey, policy: Policy
) -> bytes:
    """For trusted future callers only. Never launch anything from a DB task."""
    async with sessions.begin() as db:
        await Jobs(db).get(key.job_id, lock=True)
        rows = await Tasks(db).revisions(key.job_id, 1, 0)
        if rows:
            row, state = rows[0]
            if (row.id, row.number, row.digest) == (
                key.revision_id,
                key.number,
                key.digest,
            ) and state.state in (Approval.pending, Approval.approved):
                return encode(snapshot, key, checked_spec(row), policy)
        raise ValueError("Stale task")
