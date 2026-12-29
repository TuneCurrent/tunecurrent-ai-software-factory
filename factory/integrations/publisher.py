"""Single reviewed draft. No ref updates, merges, arbitrary repositories or retries."""

import json
import re
from collections.abc import Awaitable, Callable
from datetime import datetime
from hashlib import sha1
from typing import Any

import httpx
from pydantic import SecretStr

from factory.integrations.github import REPO, URL, config
from factory.integrations.music import BODY, EXPECTED_COMMIT, PARENT_TREE, RID, TREE, files
from factory.integrations.publication import Blocked
from factory.integrations.storage import protected
from scripts.music_validation import BASE

BRANCH = str(BODY["head"])
REF = "heads/" + BRANCH
OWNER = REPO.split("/")[0]
ROOT = "/repos/" + REPO
MESSAGE = "Accept mixed-case ASCII audio MIME types"
AUTHOR = {
    "name": "TuneCurrent Factory",
    "email": "factory@tunecurrent.invalid",
    "date": "2026-12-28T23:38:20Z",
}
STAMP = int(datetime.fromisoformat(AUTHOR["date"]).timestamp())
IDENT = f"{AUTHOR['name']} <{AUTHOR['email']}> {STAMP} +0000"
RAW = f"tree {TREE}\nparent {BASE}\nauthor {IDENT}\ncommitter {IDENT}\n\n{MESSAGE}\n".encode()
COMMIT = sha1(f"commit {len(RAW)}\0".encode() + RAW, usedforsecurity=False).hexdigest()
STAGES = ("tree", "commit", "branch", "draft")
type Guard = Callable[[str], Awaitable[None]]


def credential(*, use_existing: bool = False) -> SecretStr:
    if use_existing:
        return config()
    token = protected("publication")["FACTORY_GITHUB_PUBLICATION_TOKEN"]
    if (
        not re.fullmatch("github_pat_[A-Za-z0-9_]{60,120}", token.get_secret_value())
        or token == config()
    ):
        raise Blocked("publication_credential")
    return token


class Publisher:
    def __init__(self, token: SecretStr, transport: httpx.AsyncBaseTransport | None = None):
        self.token = token
        self.transport = transport

    async def publish(self, guard: Guard, resume: str) -> int:
        from factory.telemetry import span

        with span("github.publish"):
            return await self._publish(guard, resume)

    async def _publish(self, guard: Guard, resume: str) -> int:
        if COMMIT != EXPECTED_COMMIT:
            raise Blocked("commit_changed")
        content = files()
        if resume not in ("reserved", *STAGES):
            raise Blocked("phase")
        headers = {
            "Authorization": "Bearer " + self.token.get_secret_value(),
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "Accept-Encoding": "identity",
        }
        async with httpx.AsyncClient(
            headers=headers,
            transport=self.transport,
            trust_env=False,
            timeout=8,
            follow_redirects=False,
        ) as c:

            async def request(
                path: str, body: dict[str, Any] | None = None, missing: bool = False
            ) -> Any:
                async with c.stream(
                    "GET" if body is None else "POST", URL + ROOT + path, json=body
                ) as r:
                    if missing and r.status_code == 404:
                        return None
                    if r.status_code in (401, 403, 422, 429):
                        if (
                            r.status_code == 429
                            or "retry-after" in r.headers
                            or r.headers.get("x-ratelimit-remaining") == "0"
                        ):
                            raise Blocked("rate_limited")
                        if r.status_code == 403 and body is not None:
                            scope = "pull_requests" if path == "/pulls" else "contents"
                            raise Blocked(f"forbidden_403_{scope}_write")
                        raise Blocked(f"remote_rejected_{r.status_code}")
                    if r.status_code != (200 if body is None else 201):
                        method = "get" if body is None else "post"
                        code = r.status_code
                        raise Blocked(f"remote_uncertain_{method}_{code}")
                    if r.headers.get(
                        "content-encoding", "identity"
                    ) != "identity" or 'rel="next"' in r.headers.get("link", ""):
                        raise Blocked("remote_uncertain_encoding_or_pagination")
                    data = bytearray()
                    async for part in r.aiter_bytes(16384):
                        data.extend(part)
                        if len(data) > 1048576:
                            raise Blocked("oversized")
                    return json.loads(data)

            async def current() -> None:
                repo = await request("")
                if (
                    repo["id"] != RID
                    or repo["full_name"] != REPO
                    or repo["default_branch"] != "main"
                ):
                    raise Blocked("identity")
                if (await request("/git/ref/heads/main"))["object"]["sha"] != BASE:
                    raise Blocked("base_changed")

            async def create(stage: str, path: str, body: dict[str, Any]) -> Any:
                await current()
                await guard(stage)
                result = await request(path, body)
                if stage == "tree" and result.get("sha") != TREE:
                    raise Blocked("tree")
                if stage == "commit" and result.get("sha") != COMMIT:
                    raise Blocked("commit")
                if stage == "branch" and result.get("ref") != "refs/" + REF:
                    raise Blocked("branch_conflict")
                return result

            await current()
            if (await request("/git/commits/" + BASE))["tree"]["sha"] != PARENT_TREE:
                raise Blocked("parent_tree")
            created_commit = None
            treepath = "/git/trees/" + TREE + "?recursive=1"
            refpath = "/git/ref/" + REF
            ref = await request(refpath, missing=True)
            if ref is not None and (
                ref["object"]["sha"] != COMMIT or resume not in ("branch", "draft")
            ):
                raise Blocked("branch_conflict")
            if ref is None:
                if resume in ("branch", "draft"):
                    raise Blocked("branch_uncertain")
                if not await request(treepath, missing=True):
                    if resume == "commit":
                        raise Blocked("tree_uncertain")
                    await create(
                        "tree",
                        "/git/trees",
                        dict(
                            base_tree=PARENT_TREE,
                            tree=[
                                dict(path=k, mode="100644", type="blob", content=v)
                                for k, v in content.items()
                            ],
                        ),
                    )
                tree = await request(treepath)
                blobs = {
                    entry["path"]: entry["sha"]
                    for entry in tree["tree"]
                    if entry["type"] == "blob" and entry["mode"] == "100644"
                }
                if (
                    tree["sha"] != TREE
                    or tree["truncated"] is not False
                    or blobs.get("app/services/audio_validation.py")
                    != "d839dbd465012738e8eb12f491428e3b40f84c28"
                    or blobs.get("tests/unit/test_audio_validation.py")
                    != "7c386feca092946c5485ebc9a992f56786568312"
                ):
                    raise Blocked("tree")
                if not await request("/git/commits/" + COMMIT, missing=True):
                    created_commit = await create(
                        "commit",
                        "/git/commits",
                        dict(
                            message=MESSAGE + "\n",
                            tree=TREE,
                            parents=[BASE],
                            author=AUTHOR,
                            committer=AUTHOR,
                        ),
                    )
            commit = await request("/git/commits/" + COMMIT, missing=True)
            if commit is None:
                # Unreferenced objects may not be immediately readable by SHA.
                commit = created_commit
                if not commit or "parents" not in commit:
                    raise Blocked("remote_uncertain_commit")
            if (
                commit["sha"] != COMMIT
                or commit["tree"]["sha"] != TREE
                or [p["sha"] for p in commit["parents"]] != [BASE]
            ):
                raise Blocked("commit")
            if ref is None:
                await create("branch", "/git/refs", dict(ref="refs/" + REF, sha=COMMIT))

            async def check_ref() -> None:
                r = await request(refpath)
                if r["ref"] != "refs/" + REF or r["object"]["sha"] != COMMIT:
                    raise Blocked("branch_conflict")

            await check_ref()
            if (await request("/git/commits/" + COMMIT))["sha"] != COMMIT:
                raise Blocked("commit")
            query = f"/pulls?state=all&head={OWNER}:{BRANCH}&per_page=2"
            pulls = await request(query)
            if pulls == [] and resume != "draft":
                await check_ref()
                await create("draft", "/pulls", BODY)
                pulls = await request(query)
            if not isinstance(pulls, list) or len(pulls) != 1:
                raise Blocked("draft_uncertain")
            pr = pulls[0]
            if (
                pr["draft"] is not True
                or pr["state"] != "open"
                or pr["title"] != BODY["title"]
                or pr["body"] != BODY["body"]
                or pr["base"]["ref"] != "main"
                or pr["base"]["sha"] != BASE
                or pr["head"]["ref"] != BRANCH
                or pr["head"]["sha"] != COMMIT
                or any(pr[k]["repo"]["id"] != RID for k in ("head", "base"))
                or type(pr["number"]) is not int
                or pr["number"] < 1
            ):
                raise Blocked("draft_conflict")
            await current()
            await check_ref()
            return int(pr["number"])
