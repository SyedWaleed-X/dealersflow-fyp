"""Voice notes over HTTP: upload one, list them, read one with its transcript, lead and timeline.

POST /api/notes                 multipart `file` (+ optional `source`): store, queue, 202
GET  /api/notes                 newest first
GET  /api/notes/{note_id}       transcript + lead + every workflow step with its timing
GET  /api/notes/{note_id}/audio the original recording (for the play button)
GET  /api/leads?status=...      leads newest first; status=needs_review is the review queue
GET  /api/notes/stats           counts by status for the dashboard header
DELETE /api/notes/{note_id}     the note, its transcript, lead, timeline, job, files and run

The upload only stores the note and queues its job (one transaction, backend/db/notes.py);
the worker picks it up within a second and the screen follows it by polling the detail route.
The same file uploaded twice returns the first note (sha256), so nothing is processed twice.
"""

import hashlib
from pathlib import Path
from typing import Annotated, Literal

import psycopg
from fastapi import APIRouter, Depends, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from psycopg_pool import ConnectionPool, PoolTimeout
from sqlalchemy import text

from backend.audio.normalize import SUPPORTED, AudioError, UnsupportedFormat, normalize
from backend.core.config import Settings, get_settings
from backend.db import notes
from backend.db.session import SessionDep

router = APIRouter(prefix="/api", tags=["notes"])
SettingsDep = Annotated[Settings, Depends(get_settings)]
DB_DOWN = (
    "database is not reachable: start PostgreSQL or run RUN_ME again (it starts the built-in one)"
)


def get_pool(request: Request) -> ConnectionPool:
    """The app's sync psycopg pool (dependency)."""
    return request.app.state.pg


PoolDep = Annotated[ConnectionPool, Depends(get_pool)]


def store_note(
    pool: ConnectionPool, data: bytes, filename: str, source: str, folder: Path
) -> tuple[str, bool, float]:
    """Blocking part of the upload: write the file, FFmpeg it, insert + queue. Threadpool only."""
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED:
        raise UnsupportedFormat(f"'{suffix or filename}' is not a supported voice note format")
    sha = hashlib.sha256(data).hexdigest()
    folder.mkdir(parents=True, exist_ok=True)
    src = folder / f"{sha[:16]}{suffix}"  # content-named: a re-upload overwrites itself
    src.write_bytes(data)
    wav = normalize(src, folder)
    note = notes.NoteIn(
        sha256=sha,
        source=source,
        filename=filename[:255],
        codec=wav.source.codec,
        bytes=len(data),
        duration_s=round(wav.duration_s, 3),
        audio_path=str(src),
        wav_path=str(wav.path),
    )
    with pool.connection() as conn:
        note_id, new = notes.create_note(conn, note)
    return note_id, new, note.duration_s


@router.post("/notes", status_code=202)
async def upload(
    file: UploadFile,
    pool: PoolDep,
    settings: SettingsDep,
    source: Annotated[Literal["mic", "upload", "whatsapp", "sample"], Form()] = "upload",
) -> dict:
    limit = settings.max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"voice note is bigger than {settings.max_upload_mb} MB")
    if not data:
        raise HTTPException(422, "the file is empty")
    try:
        note_id, new, seconds = await run_in_threadpool(
            store_note,
            pool,
            data,
            file.filename or "note.ogg",
            source,
            settings.data_dir / "notes",
        )
    except UnsupportedFormat as e:
        raise HTTPException(415, str(e)) from e
    except AudioError as e:
        raise HTTPException(422, str(e)) from e
    except (psycopg.OperationalError, PoolTimeout) as e:
        raise HTTPException(503, DB_DOWN) from e
    return {"id": note_id, "new": new, "duration_s": seconds, "url": f"/api/notes/{note_id}"}


@router.get("/notes")
async def list_all(session: SessionDep, limit: int = 50) -> list[notes.NoteSummary]:
    return await notes.list_notes(session, min(max(limit, 1), 200))


@router.get("/notes/stats")
async def stats(session: SessionDep) -> dict[str, int]:
    return await notes.counts(session)


@router.get("/notes/{note_id}")
async def detail(note_id: str, session: SessionDep) -> notes.NoteDetail:
    found = await notes.get_note(session, note_id)
    if found is None:
        raise HTTPException(404, f"no voice note '{note_id}'")
    return found


@router.get("/notes/{note_id}/audio")
async def audio(note_id: str, session: SessionDep, settings: SettingsDep) -> FileResponse:
    stored = (
        await session.execute(
            text("SELECT audio_path FROM voice_note WHERE id = :id"), {"id": note_id}
        )
    ).scalar_one_or_none()
    if stored is None:
        raise HTTPException(404, f"no voice note '{note_id}'")
    path = Path(stored)
    # only files the app itself wrote are served
    if not path.is_file() or (settings.data_dir / "notes").resolve() not in path.resolve().parents:
        raise HTTPException(404, "the recording is no longer on this PC")
    return FileResponse(path)


@router.delete("/notes/{note_id}", status_code=204)
def delete(note_id: str, request: Request, pool: PoolDep, settings: SettingsDep) -> None:
    # plain def: psycopg and the checkpointer are sync, FastAPI runs this in its threadpool
    try:
        with pool.connection() as conn:
            gone = notes.delete_note(conn, note_id)
    except (psycopg.OperationalError, PoolTimeout) as e:
        raise HTTPException(503, DB_DOWN) from e
    if gone is None:
        raise HTTPException(404, f"no voice note '{note_id}'")
    folder = (settings.data_dir / "notes").resolve()
    for key in ("audio_path", "wav_path"):
        path = Path(gone[key]).resolve()
        if folder in path.parents:  # only files the app itself wrote
            path.unlink(missing_ok=True)
    graph = getattr(request.app.state, "workflow", None)
    if graph is not None and graph.checkpointer is not None:
        graph.checkpointer.delete_thread(gone["thread_id"])  # the paused run goes too


@router.get("/leads")
async def leads(
    session: SessionDep, status: notes.LeadStatus | None = None, limit: int = 100
) -> list[notes.LeadRow]:
    return await notes.list_leads(session, status, min(max(limit, 1), 500))
