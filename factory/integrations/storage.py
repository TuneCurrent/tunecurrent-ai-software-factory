"""Narrow, conditional private storage. No arbitrary keys or URLs."""

import json
import os
import re
import stat
from hashlib import sha256
from typing import Any, Literal
from uuid import UUID

from botocore.config import Config  # type: ignore[import-untyped]
from botocore.exceptions import ClientError  # type: ignore[import-untyped]
from botocore.session import Session  # type: ignore[import-untyped]
from dotenv import dotenv_values
from pydantic import BaseModel, ConfigDict, Field, SecretStr

BUCKET = "tunecurrent-factory-artifacts"
PREFIX = "factory/v1/"
LIMIT = 1048576


def protected(name: Literal["r2", "github", "publication"]) -> dict[str, SecretStr]:
    if os.path.islink(".factory") or os.stat(".factory").st_mode & 0o022:
        raise PermissionError
    with os.fdopen(
        os.open(f".factory/{name}.env", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    ) as f:
        s = os.fstat(f.fileno())
        if (
            not stat.S_ISREG(s.st_mode)
            or s.st_uid != os.getuid()
            or s.st_nlink != 1
            or s.st_mode & 0o177
            or s.st_size > 8192
        ):
            raise PermissionError
        return {k: SecretStr(v) for k, v in dotenv_values(stream=f, interpolate=False).items() if v}


class Summary(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, hide_input_in_errors=True)
    schema_version: Literal["artifact-v1"] = "artifact-v1"
    policy: Literal["allowlist-v1"] = "allowlist-v1"
    kind: Literal["review", "evaluation", "workflow", "evidence"]
    source: UUID
    digest: str = Field(pattern="^[a-f0-9]{64}$")
    outcome: Literal["review_only", "passed", "failed", "completed"]
    execution_not_authorized: Literal[True] = True

    def data(self) -> bytes:
        value = Summary.model_validate(self.model_dump())
        return json.dumps(
            value.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
        ).encode()

    def key(self) -> str:
        env = "acceptance" if self.kind == "evaluation" else "development"
        return f"{PREFIX}{env}/{self.kind}/sha256/{sha256(self.data()).hexdigest()}.json"


class Conflict(Exception):
    pass


def client() -> Any:
    values = protected("r2")

    def get(k: str) -> str:
        return values["FACTORY_R2_" + k].get_secret_value()

    account = get("ACCOUNT_ID")
    endpoint = get("ENDPOINT_URL")
    if not (
        re.fullmatch("[a-f0-9]{32}", account)
        and endpoint == f"https://{account}.r2.cloudflarestorage.com"
        and get("REGION") == "auto"
        and get("BUCKET") == BUCKET
        and re.fullmatch("[a-fA-F0-9]{32}", get("ACCESS_KEY_ID"))
        and re.fullmatch("[a-fA-F0-9]{64}", get("SECRET_ACCESS_KEY"))
    ):
        raise PermissionError
    session = Session()
    for k in ("config_file", "credentials_file"):
        session.set_config_variable(k, os.devnull)
    return session.create_client(
        "s3",
        endpoint_url=endpoint,
        region_name="auto",
        aws_access_key_id=get("ACCESS_KEY_ID"),
        aws_secret_access_key=get("SECRET_ACCESS_KEY"),
        config=Config(
            signature_version="s3v4",
            proxies={},
            connect_timeout=4,
            read_timeout=8,
            retries={"total_max_attempts": 1},
            s3={"addressing_style": "path"},
            request_checksum_calculation="when_required",
            ignore_configured_endpoint_urls=True,
        ),
    )


def put(c: Any, s: Summary) -> str:
    try:
        c.put_object(
            Bucket=BUCKET,
            Key=s.key(),
            Body=s.data(),
            ContentType="application/json",
            IfNoneMatch="*",
        )
        return "created"
    except ClientError as e:
        if e.response["ResponseMetadata"]["HTTPStatusCode"] == 412:
            return "reused"
        raise


def verify(c: Any, s: Summary) -> bool:
    from factory.telemetry import span

    with span("r2.verify"):
        return verify_object(c, s)


def verify_object(c: Any, s: Summary) -> bool:
    try:
        r = c.get_object(Bucket=BUCKET, Key=s.key())
    except ClientError as e:
        if e.response["Error"]["Code"] == "NoSuchKey":
            return False
        raise
    try:
        if (
            r["ContentLength"] != len(s.data())
            or r["ContentType"] != "application/json"
            or r["Body"].read(LIMIT + 1) != s.data()
        ):
            raise Conflict
    finally:
        r["Body"].close()
    return True
