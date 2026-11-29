"""Route payloads <-> workflow state, plus the per-step state tables.

Three functions are the only place where API models and graph state meet:

    start_to_state(StartRun)            -> dict for graph.invoke (the first state)
    resume_value(Pending, Resume)       -> value for Command(resume=...)
    state_to_status(thread, values, interrupts) -> RunStatus

ROUTES and STEPS describe the same mapping as data. tests/test_state_mapping.py runs the real
graph with every node wrapped in a key-tracking dict and fails if a node reads or writes a key
the table does not list (or the table lists one no node touches), so the tables can't go stale.
`render_markdown()` prints them for the docs: `uv run python -m backend.workflow.mapping`.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from backend.workflow.state import (
    LeadRecord,
    Pending,
    Resume,
    RunStatus,
    Stage,
    StartRun,
    TranscriptRecord,
)


def start_to_state(req: StartRun) -> dict:
    """First graph input. thread_id is not state, it goes in the run config."""
    raw_text = req.raw_text
    if not raw_text and req.transcript:
        raw_text = req.transcript.text  # a decoded voice note reads like a typed message
    return {
        "source": req.source,
        "raw_text": raw_text,
        "audio_path": req.audio_path,
        "transcript": req.transcript.model_dump(mode="json") if req.transcript else None,
        "lead": req.lead.model_dump(mode="json") if req.lead else None,
    }


def resume_value(pending: Pending, answer: Resume) -> dict:
    """What the paused node's interrupt() returns. ValueError if the answer is for another pause."""
    if pending.kind == "review_fields":
        if answer.lead is None:
            raise ValueError("run is waiting for corrected fields: send `lead`")
        return answer.lead.model_dump(mode="json")
    if answer.approved is None:
        raise ValueError("run is waiting for draft approval: send `approved`")
    return {"approved": answer.approved}


def state_to_status(thread_id: str, values: dict, interrupts: Sequence) -> RunStatus:
    """Checkpoint values + pending interrupts -> what GET /runs/{id} returns."""
    pending = None
    stage = Stage(values.get("stage", Stage.STARTED))
    if interrupts:
        payload = dict(interrupts[0].value)
        pending = Pending(kind=payload.pop("kind"), payload=payload)
        stage = Stage.NEEDS_REVIEW if pending.kind == "review_fields" else Stage.AWAITING_APPROVAL
    transcript = values.get("transcript")
    return RunStatus(
        thread_id=thread_id,
        stage=stage,
        pending=pending,
        lead=LeadRecord.model_validate(values["lead"]) if values.get("lead") else None,
        draft=values.get("draft"),
        transcript=TranscriptRecord.model_validate(transcript) if transcript else None,
        redrafts=values.get("redrafts", 0),
        history=values.get("history", []),
        errors=values.get("errors", []),
    )


@dataclass(frozen=True)
class Route:
    method: str
    path: str
    payload: str
    state: str  # how the payload lands in state, or how state becomes the response


ROUTES = (
    Route(
        "POST",
        "/api/workflow/runs",
        "StartRun",
        "source, raw_text (or transcript.text when empty), audio_path, transcript, lead -> "
        "first state; thread_id -> run config, not state",
    ),
    Route(
        "POST",
        "/api/workflow/runs/{id}/resume",
        "Resume",
        "review_fields pause: lead -> interrupt value; approve_draft pause: "
        "{approved} -> interrupt value; wrong half -> 422",
    ),
    Route(
        "GET",
        "/api/workflow/runs/{id}",
        "-",
        "stage (or the pause kind), lead, draft, transcript, redrafts, history, errors "
        "-> RunStatus",
    ),
)


@dataclass(frozen=True)
class Step:
    node: str
    reads: frozenset[str]
    writes: frozenset[str]
    pauses: str | None  # interrupt kind, if the step waits for the dealer
    next: str  # where the graph goes after this step
    stage: str  # the stage a client sees during / after this step


def _keys(*names: str) -> frozenset[str]:
    return frozenset(names)


STEPS = (
    Step(
        "extract",
        reads=_keys("lead"),
        writes=_keys("lead", "stage", "redrafts", "history"),
        pauses=None,
        next="review if any field is weak, else draft",
        stage="started",
    ),
    Step(
        "review",
        reads=_keys("lead"),
        writes=_keys("lead", "history"),
        pauses="review_fields",
        next="draft",
        stage="needs_review while paused",
    ),
    Step(
        "draft",
        reads=_keys("lead", "redrafts"),
        writes=_keys("draft", "history"),
        pauses=None,
        next="approval",
        stage="unchanged",
    ),
    Step(
        "approval",
        reads=_keys("draft", "redrafts"),
        writes=_keys("stage", "redrafts", "history"),
        pauses="approve_draft",
        next="release if yes; draft if no and redrafts <= 2; END if no and out of retries",
        stage="awaiting_approval while paused, then approved / started / rejected",
    ),
    Step(
        "release",
        reads=_keys(),
        writes=_keys("history"),
        pauses=None,
        next="END (the dealer presses send in WhatsApp, we never do)",
        stage="approved",
    ),
)

# keys set once from the start payload and not read by any node yet (real nodes: week 8-13)
CARRIED_ONLY = {
    "source": "kept for the audit trail and the extract prompt (week 10)",
    "raw_text": "read by the real extract node (week 13)",
    "audio_path": "read by the transcribe node (week 8)",
    "transcript": "read by the real extract node (week 13)",
    "errors": "appended by real nodes when a step fails (week 4 error contract)",
}


def render_markdown() -> str:
    def cell(keys: frozenset[str]) -> str:
        return ", ".join(sorted(keys)) or "-"

    out = [
        "# Workflow state tables",
        "",
        "Generated by `uv run python -m backend.workflow.mapping` (backend/workflow/mapping.py).",
        "tests/test_state_mapping.py checks these against the real graph, so they are current.",
        "",
        "## Route payload -> state",
        "",
        "| method | path | payload | mapping |",
        "|---|---|---|---|",
        *(f"| {r.method} | `{r.path}` | {r.payload} | {r.state} |" for r in ROUTES),
        "",
        "## Per-step state",
        "",
        "| step | reads | writes | pauses for | stage | next |",
        "|---|---|---|---|---|---|",
        *(
            f"| {s.node} | {cell(s.reads)} | {cell(s.writes)} | {s.pauses or '-'} | "
            f"{s.stage} | {s.next} |"
            for s in STEPS
        ),
        "",
        "## Keys carried but not read by any step yet",
        "",
        "| key | used from |",
        "|---|---|",
        *(f"| {k} | {why} |" for k, why in CARRIED_ONLY.items()),
        "",
    ]
    return "\n".join(out)


def main() -> None:
    """`uv run python -m backend.workflow.mapping`: print the tables and save state_tables.md."""
    from pathlib import Path

    doc = Path(__file__).with_name("state_tables.md")
    text = render_markdown()
    doc.write_bytes(text.encode())  # LF on Windows too, the test compares exact text
    print(text)
    print(f"saved {doc}")


if __name__ == "__main__":
    main()
