"""FastAPI entry point: `uvicorn backend.main:app` (the launcher does this for you).

Startup (week 4): the async pool for reads, the sync psycopg pool for the voice pipeline, the
workflow graph with its checkpoints in PostgreSQL (SQLite file if PostgreSQL is down at
startup, so the API still starts and says why), and the voice worker thread.
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import psycopg
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from psycopg_pool import PoolTimeout
from sqlalchemy.exc import DBAPIError, InterfaceError

from backend.api import audio, notes, system, workflow
from backend.core.config import Settings, get_settings
from backend.db.schema import sync_dsn
from backend.db.session import make_engine, make_sessionmaker, make_sync_pool
from backend.pipeline import make_deps
from backend.workflow.graph import build_graph
from backend.workflow.service import open_postgres_checkpointer, open_sqlite_checkpointer
from backend.workflow.worker import Worker

log = logging.getLogger("dealersflow")


def create_app(settings: Settings | None = None, *, start_worker: bool = False) -> FastAPI:
    """Pass `settings` in tests to point the app at a temp data dir. Only the served app
    (`app` below) starts the worker thread: an app built in a test must never claim real
    jobs from the dev database; tests drive `app.state.worker.run_once()` by hand."""
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # lazy engine: the API starts even when PostgreSQL is down; /api/system/database says so
        app.state.db = make_engine(settings.database_url)
        app.state.sessions = make_sessionmaker(app.state.db)
        app.state.pg = make_sync_pool(settings.database_url)
        app.state.pg.open(wait=False)
        sqlite = None
        try:
            # a refused connection fails in milliseconds here, instead of the pool's long wait
            psycopg.connect(sync_dsn(settings.database_url), connect_timeout=3).close()
            app.state.pg.wait(timeout=8)
            saver = open_postgres_checkpointer(app.state.pg)
            app.state.checkpoints = "postgres"
        except (PoolTimeout, psycopg.OperationalError) as e:
            log.warning("PostgreSQL not ready (%s): workflow checkpoints go to SQLite", e)
            saver = sqlite = open_sqlite_checkpointer(settings.data_dir / "workflow.sqlite")
            app.state.checkpoints = "sqlite"
        app.state.workflow = build_graph(saver)
        app.state.deps = make_deps(settings, app.state.pg)
        app.state.worker = Worker(app.state.workflow, app.state.pg, app.state.deps)
        if start_worker and app.state.checkpoints == "postgres":
            app.state.worker.start()
        yield
        app.state.worker.stop()
        app.state.pg.close()
        await app.state.db.dispose()
        if sqlite is not None:
            sqlite.conn.close()

    app = FastAPI(title="DealersFlow.AI API", version=system.API_VERSION, lifespan=lifespan)
    app.dependency_overrides[get_settings] = lambda: settings
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=settings.cors_origin_regex,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # A read route with PostgreSQL down is a 503 with the fix, not a 500 with a stack trace.
    # asyncpg's socket errors can arrive unwrapped (OSError / TimeoutError).
    @app.exception_handler(InterfaceError)
    @app.exception_handler(DBAPIError)
    @app.exception_handler(OSError)
    @app.exception_handler(TimeoutError)
    async def db_down(request: Request, exc: Exception) -> JSONResponse:
        if not request.url.path.startswith(("/api/notes", "/api/leads")):
            raise exc
        return JSONResponse({"detail": notes.DB_DOWN}, status_code=503)

    app.include_router(system.router)
    app.include_router(audio.router)
    app.include_router(workflow.router)
    app.include_router(notes.router)
    return app


app = create_app(start_worker=True)
