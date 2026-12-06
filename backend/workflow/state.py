"""Shared contract between the FastAPI backend and the LangGraph workflow (v1, week 2).

Rules that keep checkpoints loadable months later:
  * graph state holds JSON-native values only (str/int/float/bool/None/list/dict).
    Pydantic models live at the edges (API in, API out) and are dumped before entering state.
  * state keys are only ever added, never renamed. A rename breaks every saved thread.
  * list fields that several nodes append to use an add-reducer, so nodes return only new items.

Record fields agreed with Umer in week 2:
  * LeadRecord: intent, property_type, city, society, phase, price_pkr, area_marla, phone
    (+ per-field confidence). phase is optional: many societies have none.
  * TranscriptRecord: what Faster-Whisper hands the workflow (text, language, segments with
    timings and log-probs, which model/device/compute type made it, how long decoding took).
How each route payload lands in state, and what every step reads and writes: mapping.py.
"""

import operator
from enum import StrEnum
from typing import Annotated, Literal, TypedDict

from pydantic import BaseModel, Field, model_validator


class Intent(StrEnum):
    """Buyer, seller, tenant or landlord."""

    BUY = "buy"
    SELL = "sell"
    RENT = "rent"  # week 4: wants to take a place on rent
    RENT_OUT = "rent_out"  # week 4: has a place to give on rent


class PropertyType(StrEnum):
    """House, plot, flat or commercial."""

    HOUSE = "house"
    PLOT = "plot"
    FLAT = "flat"
    COMMERCIAL = "commercial"


class Stage(StrEnum):
    """Where a run is, as the dashboard shows it."""

    STARTED = "started"
    NEEDS_REVIEW = "needs_review"  # paused: dealer must fix low-confidence fields
    AWAITING_APPROVAL = "awaiting_approval"  # paused: dealer must approve the draft
    APPROVED = "approved"  # draft handed to the dealer, who sends it by hand
    REJECTED = "rejected"  # rejected too many times, workflow ended
    FAILED = "failed"
    FILED = "filed"  # week 4: saved, but not a lead (price query, visit, haggling): no draft


REQUIRED_FIELDS = ("intent", "property_type", "city", "society", "price_pkr", "area_marla", "phone")

Source = Literal["voice", "text", "chat", "form"]


class LeadRecord(BaseModel):
    """One property lead. Every field is optional because extraction can miss any of them."""

    intent: Intent | None = None
    property_type: PropertyType | None = None
    city: str | None = None
    society: str | None = None
    phase: str | None = None  # "Phase 6", "Block C"; not required, not every society has one
    price_pkr: int | None = Field(default=None, ge=0)
    area_marla: float | None = Field(default=None, gt=0)
    phone: str | None = None
    # per-field confidence 0..1 from the extractor; dealer-confirmed fields get 1.0
    confidence: dict[str, float] = Field(default_factory=dict)

    def weak_fields(self, threshold: float) -> list[str]:
        return [
            f
            for f in REQUIRED_FIELDS
            if getattr(self, f) is None or self.confidence.get(f, 0.0) < threshold
        ]


class TranscriptSegment(BaseModel):
    """One timed piece of a transcript."""

    start_s: float = Field(ge=0)
    end_s: float = Field(ge=0)
    text: str
    avg_logprob: float | None = None  # Whisper's own confidence; low = check this part
    no_speech_prob: float | None = Field(default=None, ge=0, le=1)


class TranscriptRecord(BaseModel):
    """One decoded voice note. Umer's transcribe() returns it, the workflow stores its dump."""

    text: str
    language: str | None = None  # detected or forced code: "ur", "hi", "en"
    language_prob: float | None = Field(default=None, ge=0, le=1)
    duration_s: float = Field(ge=0)
    segments: list[TranscriptSegment] = Field(default_factory=list)
    model: str  # e.g. "large-v3-turbo"
    device: Literal["cuda", "cpu", "cloud"]  # "cloud" added week 4 (Gemini ASR)
    compute_type: str  # "float16" on the GPU, "int8" on CPU, "api" in the cloud
    decode_s: float = Field(ge=0)  # wall-clock decoding time, model load excluded
    provider: Literal["whisper", "gemini"] = "whisper"  # added week 4


class WorkflowState(TypedDict, total=False):
    """The graph's state: JSON-native values, keys only ever added."""

    source: Source
    raw_text: str | None
    audio_path: str | None
    lead: dict | None  # LeadRecord.model_dump(mode="json")
    draft: str | None
    redrafts: int
    transcript: dict | None  # TranscriptRecord.model_dump(mode="json"), added week 2
    stage: str  # a Stage value
    history: Annotated[list[str], operator.add]  # node visits, the audit trail
    errors: Annotated[list[str], operator.add]
    # week 4: the voice pipeline (added, never renamed)
    note_id: str | None  # voice_note row this run processes; None for text/form runs
    audio: dict | None  # {"src", "wav", "duration_s"}: where the note's files are
    extraction: dict | None  # full ExtractedPropertyLead dump + confidence + checks + extractor
    attempts: Annotated[list[str], operator.add]  # provider tries: "gemini: HTTP 503", ...
    reviewed: bool  # the dealer has seen and fixed the fields: never ask twice


# ---- API edge models -------------------------------------------------------


class StartRun(BaseModel):
    """Request to start a run."""

    thread_id: str = Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_.-]+$")
    source: Source = "text"
    raw_text: str | None = None
    audio_path: str | None = None
    lead: LeadRecord | None = None  # quick-form path: the dealer already typed the fields
    transcript: TranscriptRecord | None = None  # voice path, when the note is already decoded
    note_id: str | None = None  # week 4: voice path, the stored note the worker processes
    audio: dict | None = None  # week 4: {"src", "wav", "duration_s"} of that note

    @model_validator(mode="after")
    def _source_has_its_input(self) -> "StartRun":
        # an empty text run is allowed (it goes straight to review), a mislabelled one is not
        if self.source == "form" and self.lead is None:
            raise ValueError("source 'form' needs `lead`")
        if self.source == "voice" and not (self.audio_path or self.transcript or self.audio):
            raise ValueError("source 'voice' needs `audio`, `audio_path` or `transcript`")
        return self


class Resume(BaseModel):
    """Answer to whatever the run is paused on. Fill the part that matches `pending.kind`."""

    approved: bool | None = None  # kind == "approve_draft"
    lead: LeadRecord | None = None  # kind == "review_fields"


class Pending(BaseModel):
    """What a paused run is waiting for."""

    kind: Literal["review_fields", "approve_draft"]
    payload: dict


class RunStatus(BaseModel):
    """A run as the API returns it."""

    thread_id: str
    stage: Stage
    pending: Pending | None = None
    lead: LeadRecord | None = None
    draft: str | None = None
    transcript: TranscriptRecord | None = None
    redrafts: int = 0
    history: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    note_id: str | None = None  # week 4
    extraction: dict | None = None  # week 4: confidence + checks per field, who extracted it
    attempts: list[str] = Field(default_factory=list)  # week 4
