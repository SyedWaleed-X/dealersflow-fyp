"""Voice notes, transcripts, leads and the step timeline in PostgreSQL (schema v3, week 4).

Connections come from the dict_row psycopg pool (session.make_sync_pool), so rows are dicts.
Two sides, one table set:
  * writes (sync psycopg): the upload route and the workflow nodes, which run in worker threads
    next to LangGraph's PostgresSaver (also psycopg). `create_note` stores the note AND queues
    its job in one transaction, so a note can never exist without the job that processes it.
  * reads (async, the week-3 asyncpg pool): the dashboard's list and detail screens.

    with pool.connection() as conn:
        note_id, new = create_note(conn, NoteIn(...))     # new=False: same file sent twice
        add_event(conn, note_id, "transcribe", "ok", ms=812, detail={"provider": "gemini"})
    detail = await get_note(session, note_id)            # NoteDetail for GET /api/notes/{id}
"""

import secrets
from datetime import datetime
from typing import Literal

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.workflow.tasks import TaskKind, enqueue

NoteStatus = Literal["queued", "transcribing", "extracting", "needs_review", "saved", "failed"]
EventStatus = Literal["ok", "error", "retry", "fallback", "paused", "skipped"]
LeadStatus = Literal["needs_review", "confirmed", "filed"]


def new_note_id() -> str:
    """`note-` + 12 hex characters, the same shape the CHECK constraint accepts."""
    return f"note-{secrets.token_hex(6)}"


class NoteIn(BaseModel):
    """A stored voice note's facts, checked before the insert."""

    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source: Literal["mic", "upload", "whatsapp", "sample"] = "upload"
    filename: str | None = Field(None, max_length=255)
    codec: str | None = None
    bytes: int = Field(gt=0)
    duration_s: float = Field(ge=0)
    audio_path: str
    wav_path: str


class RunEvent(BaseModel):
    """One line of a note's workflow timeline."""

    node: str
    status: EventStatus
    ms: int | None = None
    detail: dict = Field(default_factory=dict)
    at: datetime


class TranscriptRow(BaseModel):
    """The transcript as stored, for the screens."""

    text: str
    roman_text: str | None = None
    language: str | None = None
    provider: str
    model: str
    device: str
    decode_ms: int


class LeadRow(BaseModel):
    """A lead as stored, with confidence, reasons and evidence."""

    id: int
    note_id: str
    message_type: str
    intent: str | None = None
    property_type: str | None = None
    city: str | None = None
    society: str | None = None
    phase: str | None = None
    area_marla: float | None = None
    price_pkr: int | None = None
    down_payment_pkr: int | None = None
    phone: str | None = None
    features: list[str] = Field(default_factory=list)
    summary: str | None = None
    confidence: dict[str, float] = Field(default_factory=dict)
    checks: dict[str, str] = Field(default_factory=dict)
    evidence: list[dict] = Field(default_factory=list)
    extractor: str
    status: LeadStatus
    created_at: datetime
    confirmed_at: datetime | None = None


class NoteSummary(BaseModel):
    """One row of the notes list."""

    id: str
    source: str
    filename: str | None
    duration_s: float
    status: NoteStatus
    error: str | None
    thread_id: str
    received_at: datetime
    updated_at: datetime
    summary: str | None = None  # the lead's one-liner, when there is one
    message_type: str | None = None


class NoteDetail(NoteSummary):
    """A note with its transcript, lead and full timeline."""

    bytes: int
    codec: str | None
    transcript: TranscriptRow | None = None
    lead: LeadRow | None = None
    events: list[RunEvent] = Field(default_factory=list)


# ---- writes (sync psycopg) ----------------------------------------------------------


def create_note(conn: psycopg.Connection, note: NoteIn) -> tuple[str, bool]:
    """Store a note and queue its transcribe job together. Same audio again -> (old id, False)."""
    note_id = new_note_id()
    thread_id = f"voice-{note_id.removeprefix('note-')}"
    with conn.transaction():
        row = conn.execute(
            "INSERT INTO voice_note (id, sha256, source, filename, codec, bytes, duration_s, "
            "audio_path, wav_path, thread_id) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (sha256) DO NOTHING RETURNING id",
            (
                note_id,
                note.sha256,
                note.source,
                note.filename,
                note.codec,
                note.bytes,
                note.duration_s,
                note.audio_path,
                note.wav_path,
                thread_id,
            ),
        ).fetchone()
        if row is None:  # the dealer forwarded the same note twice
            old = conn.execute(
                "SELECT id FROM voice_note WHERE sha256 = %s", (note.sha256,)
            ).fetchone()
            return old["id"], False
        enqueue(conn, TaskKind.TRANSCRIBE, {"note_id": note_id}, thread_id=thread_id)
    return note_id, True


def set_status(
    conn: psycopg.Connection, note_id: str, status: NoteStatus, error: str | None = None
) -> None:
    """Move the note's status (what the list screen shows)."""
    conn.execute(
        "UPDATE voice_note SET status = %s, error = %s WHERE id = %s",
        (status, error[:2000] if error else None, note_id),
    )


def add_event(
    conn: psycopg.Connection,
    note_id: str,
    node: str,
    status: EventStatus,
    *,
    ms: int | None = None,
    detail: dict | None = None,
) -> None:
    """One line on the note's timeline."""
    conn.execute(
        "INSERT INTO run_event (note_id, node, status, ms, detail) VALUES (%s, %s, %s, %s, %s)",
        (note_id, node, status, ms, Jsonb(detail or {})),
    )


def save_transcript(
    conn: psycopg.Connection, note_id: str, rec: dict, roman_text: str | None = None
) -> None:
    """Upsert the transcript (`rec` = TranscriptRecord dump). A re-run replaces it."""
    conn.execute(
        "INSERT INTO transcript (note_id, text, roman_text, language, provider, model, device, "
        "decode_ms, segments) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) "
        "ON CONFLICT (note_id) DO UPDATE SET text = EXCLUDED.text, "
        "roman_text = COALESCE(EXCLUDED.roman_text, transcript.roman_text), "
        "language = EXCLUDED.language, provider = EXCLUDED.provider, model = EXCLUDED.model, "
        "device = EXCLUDED.device, decode_ms = EXCLUDED.decode_ms, segments = EXCLUDED.segments",
        (
            note_id,
            rec["text"],
            roman_text,
            rec.get("language"),
            rec.get("provider", "whisper"),
            rec["model"],
            rec["device"],
            round(rec["decode_s"] * 1000),
            Jsonb(rec.get("segments", [])),
        ),
    )


LEAD_COLUMNS = (
    "message_type",
    "intent",
    "property_type",
    "city",
    "society",
    "phase",
    "area_marla",
    "price_pkr",
    "down_payment_pkr",
    "phone",
    "features",
    "summary",
)


def save_lead(
    conn: psycopg.Connection,
    note_id: str,
    fields: dict,
    *,
    confidence: dict,
    checks: dict,
    evidence: list,
    extractor: str,
    status: LeadStatus,
) -> int:
    """Upsert the note's lead. `fields` uses LEAD_COLUMNS names; missing ones become NULL."""
    values = [fields.get(c) for c in LEAD_COLUMNS]
    values[LEAD_COLUMNS.index("features")] = fields.get("features") or []
    confirmed = "now()" if status == "confirmed" else "NULL"
    cols = ", ".join(LEAD_COLUMNS)
    updates = ", ".join(f"{c} = EXCLUDED.{c}" for c in LEAD_COLUMNS)
    row = conn.execute(
        f"INSERT INTO lead (note_id, {cols}, confidence, checks, evidence, extractor, status, "
        f"confirmed_at) VALUES (%s, {', '.join(['%s'] * len(LEAD_COLUMNS))}, %s, %s, %s, %s, "
        f"%s, {confirmed}) ON CONFLICT (note_id) DO UPDATE SET {updates}, "
        "confidence = EXCLUDED.confidence, checks = EXCLUDED.checks, "
        "evidence = EXCLUDED.evidence, extractor = EXCLUDED.extractor, "
        "status = EXCLUDED.status, confirmed_at = EXCLUDED.confirmed_at RETURNING id",
        (note_id, *values, Jsonb(confidence), Jsonb(checks), Jsonb(evidence), extractor, status),
    ).fetchone()
    return row["id"]


# ---- reads (async, asyncpg pool) ------------------------------------------------------

SUMMARY_SQL = """
SELECT n.id, n.source, n.filename, n.duration_s, n.status, n.error, n.thread_id,
       n.received_at, n.updated_at, l.summary, l.message_type
FROM voice_note n LEFT JOIN lead l ON l.note_id = n.id
"""


async def list_notes(session: AsyncSession, limit: int = 50) -> list[NoteSummary]:
    """Newest first."""
    rows = await session.execute(
        text(SUMMARY_SQL + " ORDER BY n.received_at DESC, n.id LIMIT :limit"), {"limit": limit}
    )
    return [NoteSummary.model_validate(dict(r._mapping)) for r in rows]


async def get_note(session: AsyncSession, note_id: str) -> NoteDetail | None:
    """The note with its transcript, lead and full timeline, or None."""
    row = (
        await session.execute(
            text(
                "SELECT n.*, l.summary, l.message_type FROM voice_note n "
                "LEFT JOIN lead l ON l.note_id = n.id WHERE n.id = :id"
            ),
            {"id": note_id},
        )
    ).first()
    if row is None:
        return None
    detail = NoteDetail.model_validate(dict(row._mapping))
    t = (
        await session.execute(text("SELECT * FROM transcript WHERE note_id = :id"), {"id": note_id})
    ).first()
    detail.transcript = TranscriptRow.model_validate(dict(t._mapping)) if t else None
    lead = (
        await session.execute(text("SELECT * FROM lead WHERE note_id = :id"), {"id": note_id})
    ).first()
    detail.lead = LeadRow.model_validate(dict(lead._mapping)) if lead else None
    events = await session.execute(
        text("SELECT node, status, ms, detail, at FROM run_event WHERE note_id = :id ORDER BY id"),
        {"id": note_id},
    )
    detail.events = [RunEvent.model_validate(dict(e._mapping)) for e in events]
    return detail


async def list_leads(
    session: AsyncSession, status: LeadStatus | None = None, limit: int = 100
) -> list[LeadRow]:
    """Leads newest first, optionally only one status (the review queue = needs_review)."""
    sql = "SELECT * FROM lead"
    params: dict = {"limit": limit}
    if status:
        sql += " WHERE status = :status"
        params["status"] = status
    rows = await session.execute(
        text(sql + " ORDER BY created_at DESC, id DESC LIMIT :limit"), params
    )
    return [LeadRow.model_validate(dict(r._mapping)) for r in rows]


async def counts(session: AsyncSession) -> dict[str, int]:
    """Notes by status plus leads by status, for the dashboard header."""
    out: dict[str, int] = {}
    for table, prefix in (("voice_note", "notes"), ("lead", "leads")):
        rows = await session.execute(text(f"SELECT status, count(*) FROM {table} GROUP BY status"))
        for status, n in rows:
            out[f"{prefix}_{status}"] = n
    return out


# for tests and the graph: fetch the dict a node needs without the async side
def delete_note(conn: psycopg.Connection, note_id: str) -> dict | None:
    """Delete a note, its transcript, lead, timeline (cascade) and its queued job, in one
    transaction. Returns the files and thread to clean up, or None if there was no such note."""
    with conn.transaction(), conn.cursor(row_factory=dict_row) as cur:
        row = cur.execute(
            "DELETE FROM voice_note WHERE id = %s RETURNING audio_path, wav_path, thread_id",
            (note_id,),
        ).fetchone()
        if row:
            cur.execute("DELETE FROM task WHERE payload->>'note_id' = %s", (note_id,))
    return row


def set_roman_text(conn: psycopg.Connection, note_id: str, roman_text: str) -> None:
    """The extractor's Roman-Urdu version of the transcript (when the ASR wrote another script)."""
    conn.execute("UPDATE transcript SET roman_text = %s WHERE note_id = %s", (roman_text, note_id))


def note_paths(conn: psycopg.Connection, note_id: str) -> dict | None:
    """audio_path, wav_path, duration_s of a note (what the transcribe step reads)."""
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(
            "SELECT audio_path, wav_path, duration_s, thread_id FROM voice_note WHERE id = %s",
            (note_id,),
        ).fetchone()
