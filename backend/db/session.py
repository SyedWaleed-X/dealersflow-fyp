"""The app's async database pool: SQLAlchemy 2 + asyncpg, one engine per app.

    engine = make_engine(settings.database_url)      # lazy: nothing connects until first use
    sessions = make_sessionmaker(engine)
    async with sessions() as s:
        await s.execute(text("SELECT 1"))
    await engine.dispose()                           # the app lifespan does this on shutdown

In a route, take a session with `SessionDep`. Why asyncpg and not psycopg's async mode: on
Windows psycopg async refuses the default event loop, and asyncpg was faster in our spike
(RATIONALE G3). psycopg stays for the sync admin steps in schema.py and, from week 4, the
voice pipeline's writes next to LangGraph (make_sync_pool below).
"""

import time
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from backend.db.schema import sync_dsn

# A few voice notes a minute need very few connections; 5 + 5 overflow leaves PostgreSQL's
# default 100 connections for the checkpointer, admin tools and the tests.
POOL_SIZE = 5
MAX_OVERFLOW = 5
POOL_TIMEOUT_S = 10  # waiting for a free connection longer than this is a bug, say so
RECYCLE_S = 1800  # close connections older than 30 min, before a server or proxy drops them
CONNECT_TIMEOUT_S = 3


def app_url(url: str) -> str:
    """Any PostgreSQL URL from .env -> the asyncpg form SQLAlchemy needs."""
    scheme, sep, rest = url.partition("://")
    if not sep or not scheme.startswith("postgresql"):
        raise ValueError(f"DF_DATABASE_URL must start with postgresql://, got '{scheme}://'")
    return f"postgresql+asyncpg://{rest}"


def make_engine(
    url: str, *, pool_size: int = POOL_SIZE, max_overflow: int = MAX_OVERFLOW
) -> AsyncEngine:
    """The app's async engine (asyncpg pool); connects lazily."""
    return create_async_engine(
        app_url(url),
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_timeout=POOL_TIMEOUT_S,
        pool_recycle=RECYCLE_S,
        pool_pre_ping=True,  # a connection the server closed is replaced, not handed out
        connect_args={
            "timeout": CONNECT_TIMEOUT_S,
            "server_settings": {"application_name": "dealersflow-api"},
        },
    )


def make_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Session factory for the engine."""
    # expire_on_commit=False: reading an attribute after commit must not trigger hidden I/O,
    # which async sessions cannot do (SQLAlchemy asyncio docs, "preventing implicit IO")
    return async_sessionmaker(engine, expire_on_commit=False)


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """One async session per request (dependency)."""
    async with request.app.state.sessions() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]


def pool_status(engine: AsyncEngine) -> dict:
    """Pool size and connections in use, for the system page."""
    pool = engine.pool
    return {
        "size": pool.size(),
        "checked_out": pool.checkedout(),
        "overflow": pool.overflow(),
        "max": POOL_SIZE + MAX_OVERFLOW,
    }


async def ping(engine: AsyncEngine) -> dict:
    """One round trip through the pool. Never raises: the system page shows the error instead."""
    t0 = time.perf_counter()
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    # asyncpg's socket errors can arrive unwrapped (OSError), timeouts as TimeoutError
    except (SQLAlchemyError, OSError, TimeoutError) as e:
        first = str(e).strip().splitlines()[0] if str(e).strip() else type(e).__name__
        return {"ok": False, "error": first[:200], **pool_status(engine)}
    return {
        "ok": True,
        "ping_ms": round((time.perf_counter() - t0) * 1000, 2),
        **pool_status(engine),
    }


def make_sync_pool(url: str, *, max_size: int = 6) -> ConnectionPool:
    """psycopg pool for the voice pipeline: upload inserts, workflow nodes, LangGraph's saver.

    Sync on purpose: LangGraph's PostgresSaver is psycopg, and async psycopg refuses Windows'
    default event loop (RATIONALE G3). Rows come back as dicts and autocommit is on, which is
    what PostgresSaver requires. Call `.open(wait=False)` at startup: it connects in the
    background, so the API still starts when PostgreSQL is down.
    """
    return ConnectionPool(
        sync_dsn(url),
        min_size=1,
        max_size=max_size,
        open=False,
        timeout=POOL_TIMEOUT_S,
        kwargs={
            "autocommit": True,
            "prepare_threshold": 0,
            "row_factory": dict_row,
            "connect_timeout": CONNECT_TIMEOUT_S,
        },
    )
