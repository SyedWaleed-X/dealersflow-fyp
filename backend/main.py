"""FastAPI entry point: `uvicorn backend.main:app` (the launcher does this for you)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api import audio, system, workflow
from backend.core.config import Settings, get_settings
from backend.db.session import make_engine, make_sessionmaker
from backend.workflow.graph import build_graph
from backend.workflow.service import open_sqlite_checkpointer


def create_app(settings: Settings | None = None) -> FastAPI:
    """Pass `settings` in tests to point the app at a temp data dir."""
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        saver = open_sqlite_checkpointer(settings.data_dir / "workflow.sqlite")
        app.state.workflow = build_graph(saver)
        # lazy engine: the API starts even when PostgreSQL is down; /api/system/database says so
        app.state.db = make_engine(settings.database_url)
        app.state.sessions = make_sessionmaker(app.state.db)
        yield
        await app.state.db.dispose()
        saver.conn.close()

    app = FastAPI(title="DealersFlow.AI API", version=system.API_VERSION, lifespan=lifespan)
    app.dependency_overrides[get_settings] = lambda: settings
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=settings.cors_origin_regex,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(system.router)
    app.include_router(audio.router)
    app.include_router(workflow.router)
    return app


app = create_app()
