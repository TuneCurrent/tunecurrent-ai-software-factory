"""Exact reviewed inputs for the Day 23 operator command."""

import json
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from factory.integrations.github import REPO
from factory.integrations.publication import Blocked, Evidence, Target, prepare
from factory.integrations.storage import Summary
from scripts.music_pytest import UPDATED
from scripts.music_validation import (
    BASE,
    BEFORE,
    SOURCE,
    TEST,
    TEST_HASH,
    diff,
    digest,
    patched,
    read,
)

RID = 1501431853
PATCH = "6edb837c2dc68db4b5986ec43ed4f3c719be58889fd7cb348b905814b8c7e04d"
RECEIPT = "00a31337f92e9db74c5104426eeb7d54b29798b85e7b646e33c382ca2cad22fa"
TREE = "bb4d4aa63d168152d391d24912f7875223455fab"
PARENT_TREE = "917735fa61cf7712f5b5d8351fee288c9b572dd1"
TASK = uuid5(NAMESPACE_URL, f"{REPO}/{BASE}/ascii-mime-v1")
REVIEW = json.dumps(
    dict(
        task=str(TASK),
        repository=REPO,
        base=BASE,
        patch=PATCH,
        tests=RECEIPT,
        tree=TREE,
        assessment="Send for human review. ASCII case folding preserves the extension "
        "allowlist and size checks. Stored Content-Type retains original case. "
        "Check storage round trips before merge.",
        application_passed=58,
        application_skipped=24,
        application_input="f645b0c42b13a24321970582449f0e9429174ffedc59b7494fe11a0dd8157fda",
        merge_authorized=False,
    ),
    sort_keys=True,
)
REVIEW_HASH = digest(REVIEW.encode())
SUMMARY = Summary(
    source=uuid5(TASK, REVIEW_HASH), kind="review", digest=REVIEW_HASH, outcome="review_only"
)
EXPORT = uuid5(SUMMARY.source, "upload")
REFERENCE = uuid5(EXPORT, "reference")
PLAN = prepare(
    Evidence(
        repository=REPO,
        base=BASE,
        revision=TASK,
        patch=PATCH,
        review=REVIEW_HASH,
        tests=RECEIPT,
        reference=REFERENCE,
        passed=12,
    ),
    Target(repository=REPO, repo_id=RID, base=BASE),
)
BODY = PLAN.payload()
BODY["title"] = "Accept mixed-case ASCII audio MIME types"
BODY["body"] = (
    str(BODY["body"]) + "\n\nValidator module 12/12. Default suite 58 passed, 24 skipped."
    " Storage round trips remain unverified."
)
EXPECTED_COMMIT = "078f03bae3d43bb4bbced6b4ba38e3b7ab84ba8f"
BINDING = digest(
    json.dumps([str(PLAN.operation), RID, REVIEW, BODY, EXPECTED_COMMIT], sort_keys=True).encode()
)


def files() -> dict[str, str]:
    directory = Path(".factory/day23")
    for key, suffix in ((PATCH, ".patch"), (RECEIPT, ".json")):
        path = directory / (key + suffix)
        if path.is_symlink() or path.stat().st_size > 32768 or digest(path.read_bytes()) != key:
            raise Blocked("evidence_changed")
    original = read(SOURCE, BEFORE)
    candidate = patched(original)
    tests = read(TEST, TEST_HASH)
    lines = tests.splitlines(keepends=True)
    lines[11:11] = [
        b'        ("song.WAV", "Audio/WAV"),\n',
        b'        ("song.mp3", "AUDIO/MPEG"),\n',
    ]
    updated = b"".join(lines)
    if (
        digest(updated) != UPDATED
        or digest((diff(SOURCE, original, candidate) + diff(TEST, tests, updated)).encode())
        != PATCH
    ):
        raise Blocked("patch_changed")
    return {SOURCE: candidate.decode(), TEST: updated.decode()}
