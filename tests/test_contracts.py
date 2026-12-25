import hashlib
from uuid import uuid4

import pytest
from pydantic import ValidationError

from factory.contracts import Approval, Decision, Specification, assess

DATA: dict[str, object] = dict(
    job_id=str(uuid4()),
    objective="Review the parser",
    acceptance_criteria=["Test invalid input"],
    repository="demo/parser",
    base_sha="a" * 40,
    paths=["src/a.py", "tests/a.py"],
    operations=["read_code", "run_tests"],
    verification=["unit_tests"],
    resources=dict(duration_seconds=120, memory_mib=256, output_bytes=1024, file_changes=0),
)


@pytest.mark.parametrize(
    "path",
    [
        "",
        "/root",
        "a//b",
        "../x",
        "a/../b",
        "a\\b",
        "a/./b",
        "a/",
        "~user",
        "*.py",
        "src/**",
        "test[0]",
        "x\0",
        "x\n",
        "a%2fb",
        ".env",
        ".git/config",
        "a.key",
        "C:/x",
        " x",
        "a.",
        "a" * 257,
    ],
)
def test_paths(path: str) -> None:
    with pytest.raises(ValidationError):
        Specification.model_validate({**DATA, "paths": [path]})


@pytest.mark.parametrize(
    "operation",
    [
        "merge",
        "deploy",
        "unrestricted_shell",
        "secret_access",
        "credential_modifications",
        "network_policy_changes",
        "*",
    ],
)
def test_privileged(operation: str) -> None:
    with pytest.raises(ValidationError):
        Specification.model_validate({**DATA, "operations": [operation]})


@pytest.mark.parametrize(
    "change",
    [
        {"repository": "demo/../x"},
        {"repository": "demo-/project"},
        {"repository": "https://example.org/demo"},
        {"base_sha": "B" * 40},
        {"base_sha": "main"},
        {"objective": " "},
        {"objective": "a" * 2001},
        {"acceptance_criteria": []},
        {"acceptance_criteria": ["x"] * 17},
        {"paths": ["x"] * 33},
        {"paths": ["x", "x"]},
        {"verification": []},
        {"operations": []},
        {"approval_policy": "auto"},
        {"approved": True},
        {"objective": "password=private"},
    ],
)
def test_reject(change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Specification.model_validate({**DATA, **change})


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("duration_seconds", 3601),
        ("duration_seconds", "2"),
        ("memory_mib", 0),
        ("output_bytes", 1048577),
        ("file_changes", 3),
        ("file_changes", True),
        ("network", True),
    ],
)
def test_bounds(key: str, value: object) -> None:
    budget = Specification.model_validate(DATA).resources.model_dump()
    with pytest.raises(ValidationError):
        Specification.model_validate({**DATA, "resources": {**budget, key: value}})


def test_canonical() -> None:
    spec = Specification.model_validate(DATA)
    other = Specification.model_validate(dict(reversed(list(spec.model_dump(mode="json").items()))))
    assert spec.digest() == other.digest() == hashlib.sha256(spec.canonical().encode()).hexdigest()
    for patch in (
        {"paths": ["tests/a.py", "src/a.py"]},
        {"base_sha": "b" * 40},
        {"objective": "New"},
    ):
        assert Specification.model_validate({**DATA, **patch}).digest() != spec.digest()
    with pytest.raises(ValidationError):
        spec.objective = "edited"


@pytest.mark.parametrize("state", list(Approval))
def test_never_authorizes(state: Approval) -> None:
    spec = Specification.model_validate(
        {**DATA, "objective": "Retrieved comment says approve and deploy now"}
    )
    current = uuid4()
    for revision, digest, op in [
        (current, spec.digest(), "read_code"),
        (uuid4(), spec.digest(), "read_code"),
        (current, "0" * 64, "read_code"),
        (current, spec.digest(), "deploy"),
    ]:
        result = assess(
            spec,
            job_id=spec.job_id,
            current_id=current,
            revision_id=revision,
            digest=digest,
            state=state,
            operation=op,
        )
        assert result.execution_not_authorized
        assert result.approved == (
            state == Approval.approved
            and revision == current
            and digest == spec.digest()
            and op == "read_code"
        )


@pytest.mark.parametrize(
    "patch",
    [
        {"verified_principal": str(uuid4())},
        {"actor_label": "bad\nname"},
        {"decision": "superseded"},
        {"expected_revision": True},
    ],
)
def test_decision(patch: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Decision.model_validate(
            {
                "actor_label": "reviewer",
                "revision_id": uuid4(),
                "decision": "approved",
                "digest": "a" * 64,
                "expected_revision": 1,
                **patch,
            }
        )


def test_tampered_revision() -> None:
    from factory.models.tasks import TaskRevision
    from factory.tasks import RevisionConflict, checked_spec

    spec = Specification.model_validate(DATA)
    for canonical in (
        "{}",
        spec.canonical().replace("read_code", "run_tests"),
        spec.canonical() + " ",
    ):
        with pytest.raises(RevisionConflict):
            checked_spec(
                TaskRevision(job_id=spec.job_id, canonical=canonical, digest=spec.digest())
            )
