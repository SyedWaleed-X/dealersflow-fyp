"""Integration glue (week 4): the real models and PostgreSQL plugged into the workflow graph.

    deps = make_deps(settings, pool)            # graph.Deps for the worker and the resume route
    graph.invoke(..., context=deps)

Rehan's graph only knows `Deps` (callables); Umer's speech and extraction code only knows
settings and files; Waleed's notes.py only knows SQL. This file is the one place that wires
them together, and translates their errors: a ModelError becomes the graph's StepFailed with
the same `retryable`, so LangGraph's RetryPolicy and the task queue know what to do with it.
"""

from pathlib import Path

from psycopg_pool import ConnectionPool

from backend.ai.gemini import ModelError
from backend.audio.asr import transcribe_note
from backend.core.config import Settings
from backend.db import notes
from backend.extract.lead import describe, extract
from backend.workflow.graph import Deps, StepFailed

LEAD_KEYS = (
    "intent",
    "property_type",
    "city",
    "society",
    "phase",
    "price_pkr",
    "area_marla",
    "phone",
)


def make_deps(settings: Settings, pool: ConnectionPool) -> Deps:
    """Real Deps: Gemini first (local fallback), results and timeline rows in PostgreSQL."""

    def do_transcribe(audio: dict) -> tuple[dict, list[str]]:
        try:
            rec, attempts = transcribe_note(
                settings,
                src=Path(audio["src"]),
                wav=Path(audio["wav"]),
                duration_s=audio["duration_s"],
            )
        except ModelError as e:
            raise StepFailed(str(e), e.retryable) from e
        return rec.model_dump(mode="json"), attempts

    def do_extract(text: str) -> dict:
        try:
            ex = extract(settings, text)
        except ModelError as e:
            raise StepFailed(str(e), e.retryable) from e
        return {
            "lead": ex.lead.model_dump(mode="json"),
            "confidence": ex.confidence,
            "checks": ex.checks,
            "extractor": f"{ex.meta.provider}/{ex.meta.model}",
            "attempts": ex.attempts,
            "ms": ex.meta.ms,
        }

    def save_transcript(note_id, rec, roman_text):
        if note_id:
            with pool.connection() as c:
                notes.save_transcript(c, note_id, rec, roman_text)

    def save_lead(note_id, extraction, lead_state, status):
        if not note_id:
            return
        found = extraction["lead"]
        # the workflow's lead wins for the shared fields: it holds the dealer's corrections
        fields = found | {k: lead_state.get(k) for k in LEAD_KEYS}
        if fields.get("message_type") == "lead":
            fields["summary"] = describe(fields)  # matches the fields, also after review
        with pool.connection() as c, c.transaction():
            notes.save_lead(
                c,
                note_id,
                fields,
                confidence=lead_state.get("confidence", {}),
                checks=extraction.get("checks", {}),
                evidence=found.get("evidence", []),
                extractor=extraction["extractor"],
                status=status,
            )
            if found.get("roman_text"):
                notes.set_roman_text(c, note_id, found["roman_text"])

    def set_status(note_id, status, error):
        if note_id:
            with pool.connection() as c:
                notes.set_status(c, note_id, status, error)

    def event(note_id, node, status, ms, detail):
        if note_id:
            with pool.connection() as c:
                notes.add_event(c, note_id, node, status, ms=ms, detail=detail)

    def load_note(note_id: str) -> dict:
        with pool.connection() as c:
            row = notes.note_paths(c, note_id)
        if row is None:
            raise StepFailed(f"voice note {note_id} is not in the database", retryable=False)
        return {"src": row["audio_path"], "wav": row["wav_path"], "duration_s": row["duration_s"]}

    return Deps(
        transcribe=do_transcribe,
        extract=do_extract,
        save_transcript=save_transcript,
        save_lead=save_lead,
        set_status=set_status,
        event=event,
        extra={"load_note": load_note},
    )
