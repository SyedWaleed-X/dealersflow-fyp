"""Health and system info. /health stays cheap (no I/O) so launchers can poll it."""

import shutil
from functools import lru_cache
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool

from backend.core import gpu
from backend.core.config import LLMProvider, Settings, get_settings
from backend.db import schema, session

API_VERSION = "0.2.0"
router = APIRouter()
SettingsDep = Annotated[Settings, Depends(get_settings)]


@router.get("/health")
def health(settings: SettingsDep) -> dict:
    return {"status": "ok", "version": API_VERSION, "model_mode": settings.model_mode.value}


@router.get("/api/system/config")
def config(settings: SettingsDep) -> dict:
    return settings.public_summary()


@lru_cache(maxsize=1)
def _cached_probe() -> gpu.GpuReport:
    return gpu.probe()


@router.get("/api/system/gpu")
def gpu_report(refresh: bool = False) -> dict:
    # plain def -> FastAPI runs it in the threadpool, so the 2-5 s torch import doesn't block
    if refresh:
        _cached_probe.cache_clear()
    return _cached_probe().as_dict()


@router.get("/api/system/dependencies")
async def dependencies(settings: SettingsDep) -> dict:
    """What the configured mode needs from the outside world, checked live."""
    result: dict = {"ffmpeg": shutil.which("ffmpeg") is not None}
    if settings.llm is LLMProvider.OLLAMA:
        result["ollama"] = await _ollama_status(settings)
    return result


async def _ollama_status(settings: Settings) -> dict:
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            resp = await client.get(f"{settings.ollama_url}/api/tags")
            resp.raise_for_status()
    except httpx.HTTPError as e:
        return {"reachable": False, "model_pulled": False, "error": type(e).__name__}
    names = {m.get("name") for m in resp.json().get("models", [])}
    return {"reachable": True, "model_pulled": settings.ollama_model in names}


@router.get("/api/system/database")
async def database(request: Request, settings: SettingsDep) -> dict:
    """PostgreSQL reachable? pgvector there? schema applied? And the app's pool, live."""
    info = await run_in_threadpool(schema.probe, settings.database_url)  # psycopg is sync
    info["pool"] = await session.ping(request.app.state.db)
    return info


@router.get("/api/system/database/ping")
async def database_ping(request: Request) -> dict:
    """Cheap enough to poll: one SELECT 1 through the pool, plus the pool's numbers."""
    return await session.ping(request.app.state.db)


@router.get("/api/system/pipeline")
def pipeline(request: Request, settings: SettingsDep) -> dict:
    """Voice pipeline truth: where checkpoints live, worker health, model order."""
    worker = getattr(request.app.state, "worker", None)
    return {
        "checkpoints": getattr(request.app.state, "checkpoints", None),
        "worker": worker.status() if worker else None,
        "asr_order": settings.asr_order,
        "llm_order": settings.llm_order,
        "asr_model": settings.gemini_asr_model
        if settings.asr_order[0] == "gemini"
        else settings.whisper_model,
        "llm_model": settings.gemini_model
        if settings.llm_order[0] == "gemini"
        else settings.ollama_model,
    }
