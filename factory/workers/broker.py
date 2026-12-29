"""Dedicated local JSON transport. No result backend or remote control."""

import os
import re
import secrets
import stat
from pathlib import Path
from typing import Any

import redis
from celery import Celery  # type: ignore[import-untyped]
from kombu import Queue  # type: ignore[import-untyped]

QUEUE = "factory.workflow"


def credential(test: bool, create: bool = False) -> str:
    p = Path(".factory") / ("redis-test.conf" if test else "redis.conf")
    if p.parent.is_symlink() or p.parent.stat().st_mode & 0o022:
        raise PermissionError
    if create and not p.exists():
        with os.fdopen(os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as f:
            f.write(
                'maxmemory 128mb\nmaxmemory-policy noeviction\nsave ""\nappendonly no\nrequirepass '
                + secrets.token_hex(32)
                + "\n"
            )
    st = p.lstat()
    if (
        not stat.S_ISREG(st.st_mode)
        or st.st_nlink != 1
        or st.st_uid != os.getuid()
        or st.st_mode & 0o077
    ):
        raise PermissionError
    return str(re.findall(r"^requirepass ([a-f0-9]{64})$", p.read_text(), re.M)[0])


def broker_host(test: bool) -> str:
    return "host.docker.internal" if not test and os.getenv("FACTORY_KIND") == "1" else "127.0.0.1"


def connection(test: bool) -> Any:
    return redis.Redis(
        host=broker_host(test),
        port=56379 + test,
        password=credential(test),
        max_connections=2,
        socket_connect_timeout=2,
        socket_timeout=2,
        retry_on_timeout=False,
    )


def app_for(test: bool) -> Any:
    app = Celery(
        "factory",
        broker=f"redis://:{credential(test)}@{broker_host(test)}:{56379 + test}/0",
        set_as_current=False,
        fixups=[],
    )
    app.conf.update(
        task_serializer="json",
        accept_content=["json"],
        result_accept_content=["json"],
        task_ignore_result=True,
        worker_enable_remote_control=False,
        worker_redirect_stdouts=False,
        task_create_missing_queues=False,
        task_queues=(Queue(QUEUE), Queue("factory.maintenance")),
        task_default_queue=QUEUE,
        worker_prefetch_multiplier=1,
        worker_concurrency=1,
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        broker_pool_limit=2,
        task_publish_retry=False,
        broker_connection_timeout=3,
        broker_connection_max_retries=3,
        broker_connection_retry_on_startup=True,
        broker_transport_options={
            "visibility_timeout": 420,
            "socket_connect_timeout": 2,
            "socket_timeout": 3,
            "max_connections": 6,
            "max_retries": 0,
        },
    )
    return app
