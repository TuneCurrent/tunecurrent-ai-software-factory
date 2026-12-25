from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from asyncpg import PostgresError  # type: ignore[import-untyped]
from fastapi import FastAPI, HTTPException, Request
from sqlalchemy import URL
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from factory.config.settings import Settings
from factory.jobs import InvalidTransition, MissingRecord


def engine_for(config: Settings, *, schema: str = "public") -> AsyncEngine:
    password = config.postgres_password
    url = URL.create(
        "postgresql+asyncpg",
        username=config.postgres_user,
        password=password.get_secret_value() if password else None,
        host=config.postgres_host,
        port=config.postgres_port,
        database=config.postgres_db,
    )
    return create_async_engine(
        url,
        pool_size=3,
        max_overflow=1,
        pool_timeout=3,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={
            "timeout": 3,
            "command_timeout": 10,
            "server_settings": {"search_path": schema, "timezone": "UTC", "lock_timeout": "3000ms"},
        },
    )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    engine = engine_for(Settings())
    app.state.engine = engine
    try:
        yield
    finally:
        await engine.dispose()


async def session(request: Request) -> AsyncIterator[AsyncSession]:
    engine = getattr(request.app.state, "engine", None)
    if engine is None:
        raise HTTPException(503, "Database unavailable")
    if not request.client or request.client.host not in {"127.0.0.1", "::1"}:
        raise HTTPException(403, "Local access only")
    try:
        async with AsyncSession(engine, expire_on_commit=False) as db, db.begin():
            yield db
    except MissingRecord:
        raise HTTPException(404, "Record not found") from None
    except (InvalidTransition, IntegrityError):
        raise HTTPException(409, "Lifecycle conflict") from None
    except (SQLAlchemyError, OSError, PostgresError):
        raise HTTPException(503, "Database unavailable") from None
