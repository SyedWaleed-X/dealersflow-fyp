"""The dealer workflow graph (week 4: the voice path is real).

    START -> transcribe -> extract -> validate -> save --not a lead--> END (stage "filed")
       |  (text / form runs                           \\--weak fields, not reviewed--> review
       |   skip transcribe)                            \\--all good--> draft
       \\-> extract                     review -> save (again, fields now confirmed) -> draft
    draft -> approval --yes--> release -> END
                      |--no, retries left--> draft
                      \\--no, out of retries--> END

Why LangGraph and not a plain function chain (RATIONALE D1):
  * every step's result is checkpointed (durability="sync"): if the PC dies after `extract`,
    the run resumes at `validate` and Gemini is not paid twice (tests/test_voice_graph.py);
  * `review` and `approval` call interrupt(): the run waits for the dealer, seconds or days,
    across restarts, then continues from that node;
  * transient model failures (HTTP 429/5xx, timeouts) are retried per node with backoff by
    RetryPolicy; failures that a retry can't fix (bad key) stop at once;
  * the route after each step is data (conditional edges), drawn on the dashboard.

Model and database work is injected through the run context (`Deps`), so the graph has no
import of Gemini, Whisper or PostgreSQL and the tests run it with fakes. A resumed node
re-runs from its first line, so everything before interrupt() must be free of side effects.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass, field

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime
from langgraph.types import RetryPolicy, interrupt

from backend.workflow.state import REQUIRED_FIELDS, LeadRecord, Stage, WorkflowState
from backend.workflow.validators import check_lead

CONFIDENCE_THRESHOLD = 0.75
MAX_REDRAFTS = 2


class StepFailed(Exception):
    """A model step failed. `retryable` decides whether RetryPolicy tries the node again."""

    def __init__(self, message: str, retryable: bool):
        super().__init__(message)
        self.retryable = retryable


def retry_on(exc: Exception) -> bool:
    """RetryPolicy filter: only failures marked retryable."""
    # LangGraph's default retries 5xx only; a rate limit (429) is worth waiting for too, and
    # the provider chain already classified every failure for us
    return isinstance(exc, StepFailed) and exc.retryable


# one note takes ~2 s; three tries 1 s, 2 s apart ride out a short Gemini hiccup. Longer
# outages go back to the task queue, which retries after 5 s, 10 s, ... (tasks.py backoff).
MODEL_RETRY = RetryPolicy(
    initial_interval=1.0, backoff_factor=2.0, max_attempts=3, retry_on=retry_on
)


def _nothing(*args, **kwargs) -> None:
    return None


@dataclass
class Deps:
    """What the nodes need from outside. Defaults do nothing, so text runs need no setup.

    transcribe(audio: dict) -> (TranscriptRecord dump, attempts)   raises StepFailed
    extract(text: str)      -> {"lead": {...}, "confidence", "checks", "extractor", "attempts"}
    save_transcript(note_id, transcript: dict, roman_text: str | None)
    save_lead(note_id, extraction: dict, lead: dict, status: str)
    set_status(note_id, status: str, error: str | None)
    event(note_id, node: str, status: str, ms: int | None, detail: dict)
    """

    transcribe: Callable | None = None
    extract: Callable | None = None
    save_transcript: Callable = _nothing
    save_lead: Callable = _nothing
    set_status: Callable = _nothing
    event: Callable = _nothing
    extra: dict = field(default_factory=dict)


def _deps(runtime: Runtime | None) -> Deps:
    return runtime.context if runtime is not None and runtime.context is not None else Deps()


def _ms(t0: float) -> int:
    return round((time.perf_counter() - t0) * 1000)


def route_start(state: WorkflowState) -> str:
    """Voice with audio goes to transcribe; everything else to extract."""
    needs_audio = state.get("source") == "voice" and not state.get("transcript")
    return "transcribe" if needs_audio and state.get("audio") else "extract"


def transcribe(state: WorkflowState, runtime: Runtime[Deps]) -> dict:
    """Speech to text through the configured providers; saves the transcript."""
    deps, note = _deps(runtime), state.get("note_id")
    if deps.transcribe is None:
        raise StepFailed("no speech provider configured", retryable=False)
    deps.set_status(note, "transcribing", None)
    t0 = time.perf_counter()
    try:
        rec, attempts = deps.transcribe(state["audio"])
    except StepFailed as e:
        deps.event(
            note, "transcribe", "retry" if e.retryable else "error", _ms(t0), {"error": str(e)}
        )
        raise
    deps.save_transcript(note, rec, None)
    # the "vad: ..." line is the speech check, not a provider; fallback = a second provider ran
    tries = [a for a in attempts if not a.startswith("vad:")]
    status = "fallback" if len(tries) > 1 else "ok"
    deps.event(
        note,
        "transcribe",
        status,
        _ms(t0),
        {
            "provider": rec.get("provider"),
            "model": rec.get("model"),
            "attempts": attempts,
            "chars": len(rec["text"]),
        },
    )
    return {
        "transcript": rec,
        "raw_text": rec["text"],
        "attempts": attempts,
        "history": ["transcribe"],
    }


def extract(state: WorkflowState, runtime: Runtime[Deps]) -> dict:
    """Transcript to lead through the providers, or pass a typed lead through."""
    deps, note = _deps(runtime), state.get("note_id")
    text = state.get("raw_text")
    if state.get("lead") or not text or deps.extract is None:
        # quick-form lead (typed by the dealer) or nothing to read: pass it through
        lead = LeadRecord.model_validate(state.get("lead") or {})
        return {
            "lead": lead.model_dump(mode="json"),
            "stage": Stage.STARTED.value,
            "redrafts": 0,
            "history": ["extract"],
        }
    deps.set_status(note, "extracting", None)
    t0 = time.perf_counter()
    try:
        ex = deps.extract(text)
    except StepFailed as e:
        deps.event(note, "extract", "retry" if e.retryable else "error", _ms(t0), {"error": str(e)})
        raise
    fields = ex["lead"]
    lead = LeadRecord.model_validate(
        {
            k: fields.get(k)
            for k in (
                "intent",
                "property_type",
                "city",
                "society",
                "phase",
                "price_pkr",
                "area_marla",
            )
        }
        | {"confidence": ex["confidence"]}
    )
    deps.event(
        note,
        "extract",
        "fallback" if len(ex["attempts"]) > 1 else "ok",
        _ms(t0),
        {
            "extractor": ex["extractor"],
            "attempts": ex["attempts"],
            "message_type": fields.get("message_type"),
        },
    )
    return {
        "lead": lead.model_dump(mode="json"),
        "extraction": ex,
        "stage": Stage.STARTED.value,
        "redrafts": 0,
        "attempts": ex["attempts"],
        "history": ["extract"],
    }


def validate(state: WorkflowState, runtime: Runtime[Deps]) -> dict:
    """Business rules a schema can't hold (validators.py); a failed rule weakens its field."""
    deps, t0 = _deps(runtime), time.perf_counter()
    lead = LeadRecord.model_validate(state["lead"])
    issues = check_lead(lead, (state.get("extraction") or {}).get("lead", {}))
    for issue in issues:
        lead.confidence[issue.field] = min(lead.confidence.get(issue.field, 0.0), 0.2)
    deps.event(
        state.get("note_id"),
        "validate",
        "ok",
        _ms(t0),
        {
            "issues": [i.model_dump() for i in issues],
            "weak": lead.weak_fields(CONFIDENCE_THRESHOLD),
        },
    )
    return {
        "lead": lead.model_dump(mode="json"),
        "errors": [f"{i.field}: {i.message}" for i in issues],
        "history": ["validate"],
    }


def _message_type(state: WorkflowState) -> str:
    return ((state.get("extraction") or {}).get("lead") or {}).get("message_type") or "lead"


def save(state: WorkflowState, runtime: Runtime[Deps]) -> dict:
    """Write the lead (upsert, so running it again after review just updates it)."""
    deps, note, t0 = _deps(runtime), state.get("note_id"), time.perf_counter()
    lead = LeadRecord.model_validate(state["lead"])
    if _message_type(state) != "lead":
        status, note_status = "filed", "saved"
    elif lead.weak_fields(CONFIDENCE_THRESHOLD) and not state.get("reviewed"):
        status, note_status = "needs_review", "needs_review"
    else:
        status, note_status = "confirmed", "saved"
    if state.get("extraction"):
        deps.save_lead(note, state["extraction"], state["lead"], status)
    deps.set_status(note, note_status, None)
    deps.event(
        note,
        "save",
        "paused" if status == "needs_review" else "ok",
        _ms(t0),
        {"lead_status": status},
    )
    out: dict = {"history": ["save"]}
    if status == "filed":
        out["stage"] = Stage.FILED.value
    return out


def route_after_save(state: WorkflowState) -> str:
    """END for non-leads, review for weak unreviewed leads, else draft."""
    if state.get("stage") == Stage.FILED.value:
        return END
    lead = LeadRecord.model_validate(state["lead"])
    if lead.weak_fields(CONFIDENCE_THRESHOLD) and not state.get("reviewed"):
        return "review"
    return "draft"


def review(state: WorkflowState) -> dict:
    """Pause for the dealer to fix the weak fields."""
    lead = LeadRecord.model_validate(state["lead"])
    corrected = interrupt(
        {
            "kind": "review_fields",
            "lead": state["lead"],
            "weak_fields": lead.weak_fields(CONFIDENCE_THRESHOLD),
        }
    )
    fixed = LeadRecord.model_validate(corrected)
    # whatever the dealer filled in is now confirmed
    fixed.confidence = {f: 1.0 for f in REQUIRED_FIELDS if getattr(fixed, f) is not None}
    return {"lead": fixed.model_dump(mode="json"), "reviewed": True, "history": ["review"]}


def draft(state: WorkflowState) -> dict:
    """Write the reply text from the lead."""
    lead = LeadRecord.model_validate(state["lead"])
    price = f"PKR {lead.price_pkr:,}" if lead.price_pkr else "price on call"
    area = f"{lead.area_marla:g} marla" if lead.area_marla else ""
    want = "chahiye" if lead.intent in ("buy", "rent") else "available hai"
    text = (
        f"AoA! {lead.society or ''} {lead.phase or ''} {lead.city or ''} mein {area} "
        f"{lead.property_type or 'property'} {want}. Demand: {price}."
    )
    if state.get("redrafts"):
        text += f" (revision {state['redrafts']})"
    return {"draft": " ".join(text.split()), "history": ["draft"]}


def approval(state: WorkflowState) -> dict:
    """Pause for the dealer to approve or reject the draft."""
    answer = interrupt({"kind": "approve_draft", "draft": state["draft"]})
    if answer.get("approved"):
        return {"stage": Stage.APPROVED.value, "history": ["approval:yes"]}
    redrafts = state.get("redrafts", 0) + 1
    stage = Stage.REJECTED if redrafts > MAX_REDRAFTS else Stage.STARTED
    return {"redrafts": redrafts, "stage": stage.value, "history": ["approval:no"]}


def route_after_approval(state: WorkflowState) -> str:
    """release, another draft, or END when out of retries."""
    if state["stage"] == Stage.APPROVED.value:
        return "release"
    return END if state["stage"] == Stage.REJECTED.value else "draft"


def release(state: WorkflowState) -> dict:
    """Mark the draft approved; the dealer sends it, never us."""
    # Nothing is sent from here. The dealer gets the text and presses send in WhatsApp.
    return {"history": ["release"]}


def build_graph(checkpointer: BaseCheckpointSaver) -> CompiledStateGraph:
    """Compile the graph. Run it with `context=Deps(...)` to plug in models and storage."""
    g = StateGraph(WorkflowState, context_schema=Deps)
    g.add_node("transcribe", transcribe, retry_policy=MODEL_RETRY)
    g.add_node("extract", extract, retry_policy=MODEL_RETRY)
    g.add_node("validate", validate)
    g.add_node("save", save)
    g.add_node("review", review)
    g.add_node("draft", draft)
    g.add_node("approval", approval)
    g.add_node("release", release)
    g.add_conditional_edges(START, route_start, ["transcribe", "extract"])
    g.add_edge("transcribe", "extract")
    g.add_edge("extract", "validate")
    g.add_edge("validate", "save")
    g.add_conditional_edges("save", route_after_save, ["review", "draft", END])
    g.add_edge("review", "save")
    g.add_edge("draft", "approval")
    g.add_conditional_edges("approval", route_after_approval, ["release", "draft", END])
    g.add_edge("release", END)
    return g.compile(checkpointer=checkpointer)
