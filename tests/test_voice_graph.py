"""The voice path through LangGraph with fake models: routing, retries, crash-resume, the worker.

Fakes stand in for Gemini/Whisper/PostgreSQL writes (graph.Deps), so every path is exact and
fast. The worker tests at the bottom use a real PostgreSQL (task table + LangGraph's own
PostgresSaver) and skip on a PC without one.
"""

import os

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from backend.workflow import graph as graph_module
from backend.workflow.graph import Deps, StepFailed, build_graph
from backend.workflow.service import continue_run, get_status, resume_run, start_run
from backend.workflow.state import LeadRecord, Resume, Stage, StartRun
from backend.workflow.validators import ScrapeProblem, check_lead, check_listing

AUDIO = {"src": "n.ogg", "wav": "n.16k.wav", "duration_s": 6.0}
TRANSCRIPT = {
    "text": "DHA phase 6 mein ek kanal plot chahiye budget teen crore",
    "model": "m",
    "device": "cloud",
    "compute_type": "api",
    "decode_s": 1.2,
    "duration_s": 6.0,
    "provider": "gemini",
    "segments": [],
}


def extraction(message_type="lead", **lead):
    fields = {
        "message_type": message_type,
        "intent": "buy",
        "property_type": "plot",
        "city": "Lahore",
        "society": "DHA",
        "phase": "Phase 6",
        "area_marla": 20,
        "price_pkr": 30_000_000,
        "down_payment_pkr": None,
    } | lead
    conf = {k: 0.95 for k, v in fields.items() if v is not None and k != "message_type"}
    return {
        "lead": fields,
        "confidence": conf,
        "checks": {},
        "extractor": "gemini/x",
        "attempts": ["gemini: ok in 900 ms"],
    }


class Recorder:
    """Fake Deps that remember every call."""

    def __init__(self, transcribe_fails=(), extraction_result=None, save_fails=0):
        self.calls: dict[str, int] = {"transcribe": 0, "extract": 0, "save_lead": 0}
        self.events: list[tuple[str, str]] = []
        self.statuses: list[str] = []
        self.leads: list[str] = []
        self.transcribe_fails = list(transcribe_fails)
        self.extraction_result = extraction_result or extraction()
        self.save_fails = save_fails

    def deps(self) -> Deps:
        def transcribe(audio):
            self.calls["transcribe"] += 1
            if self.transcribe_fails:
                raise self.transcribe_fails.pop(0)
            # regression: the speech-check line must not make a clean run look like a fallback
            return TRANSCRIPT, ["vad: 5.0 s of speech", "gemini: ok in 1200 ms"]

        def extract(text):
            self.calls["extract"] += 1
            return self.extraction_result

        def save_lead(note, ex, lead, status):
            self.calls["save_lead"] += 1
            if self.save_fails:
                self.save_fails -= 1
                raise ConnectionError("database went away")  # a crash mid-run
            self.leads.append(status)

        return Deps(
            transcribe=transcribe,
            extract=extract,
            save_lead=save_lead,
            set_status=lambda n, s, e: self.statuses.append(s),
            event=lambda n, node, st, ms, d: self.events.append((node, st)),
            extra={"load_note": lambda n: AUDIO},
        )


def voice(thread="v1") -> StartRun:
    return StartRun(thread_id=thread, source="voice", note_id="note-abcdefabcdef", audio=AUDIO)


@pytest.fixture
def g():
    return build_graph(InMemorySaver())


@pytest.fixture(autouse=True)
def fast_retries(monkeypatch):
    # same policy, no 1 s / 2 s sleeps in tests
    from langgraph.types import RetryPolicy

    fast = RetryPolicy(
        initial_interval=0.0, max_attempts=3, jitter=False, retry_on=graph_module.retry_on
    )
    monkeypatch.setattr(graph_module, "MODEL_RETRY", fast)


def test_voice_note_runs_every_step_and_pauses_for_the_missing_phone(g):
    rec = Recorder()
    s = start_run(g, voice(), rec.deps())
    assert s.history == ["transcribe", "extract", "validate", "save"]
    assert s.stage is Stage.NEEDS_REVIEW and s.pending.payload["weak_fields"] == ["phone"]
    assert s.transcript.provider == "gemini" and s.lead.price_pkr == 30_000_000
    assert rec.statuses == ["transcribing", "extracting", "needs_review"]
    assert rec.events == [
        ("transcribe", "ok"),
        ("extract", "ok"),
        ("validate", "ok"),
        ("save", "paused"),
    ]
    assert rec.leads == ["needs_review"]


def test_review_saves_the_confirmed_lead_then_drafts(g):
    rec = Recorder()
    start_run(g, voice(), rec.deps())
    fixed = LeadRecord(
        intent="buy",
        property_type="plot",
        city="Lahore",
        society="DHA",
        phase="Phase 6",
        price_pkr=30_000_000,
        area_marla=20,
        phone="03001234567",
    )
    s = resume_run(g, "v1", Resume(lead=fixed), rec.deps())
    assert s.history[-3:] == ["review", "save", "draft"]
    assert s.pending.kind == "approve_draft" and "DHA" in s.draft
    assert rec.leads == ["needs_review", "confirmed"]


def test_a_price_query_is_filed_without_a_draft(g):
    rec = Recorder(extraction_result=extraction("price_query", intent=None, price_pkr=None))
    s = start_run(g, voice(), rec.deps())
    assert s.stage is Stage.FILED and s.pending is None and s.draft is None
    assert rec.leads == ["filed"] and rec.statuses[-1] == "saved"


def test_a_short_outage_is_retried_inside_the_node(g):
    hiccup = StepFailed("gemini: HTTP 503", retryable=True)
    rec = Recorder(transcribe_fails=[hiccup, hiccup])
    s = start_run(g, voice(), rec.deps())
    assert rec.calls["transcribe"] == 3 and s.transcript is not None
    assert rec.events[:3] == [
        ("transcribe", "retry"),
        ("transcribe", "retry"),
        ("transcribe", "ok"),
    ]


def test_a_failure_a_retry_cannot_fix_stops_at_once(g):
    rec = Recorder(transcribe_fails=[StepFailed("gemini: bad key", retryable=False)])
    with pytest.raises(StepFailed, match="bad key"):
        start_run(g, voice(), rec.deps())
    assert rec.calls["transcribe"] == 1 and rec.events == [("transcribe", "error")]


def test_after_a_crash_the_run_resumes_without_repeating_model_calls(g):
    # the point of checkpointing every step: the paid Gemini calls are not made twice
    rec = Recorder(save_fails=1)
    with pytest.raises(ConnectionError):
        start_run(g, voice(), rec.deps())
    assert rec.calls == {"transcribe": 1, "extract": 1, "save_lead": 1}
    s = continue_run(g, "v1", rec.deps())
    assert rec.calls == {"transcribe": 1, "extract": 1, "save_lead": 2}
    assert s.stage is Stage.NEEDS_REVIEW and rec.leads == ["needs_review"]


def test_continue_leaves_a_paused_run_paused(g):
    rec = Recorder()
    start_run(g, voice(), rec.deps())
    s = continue_run(g, "v1", rec.deps())
    assert s.pending.kind == "review_fields" and rec.calls["extract"] == 1


def test_an_absurd_price_goes_to_review_with_the_reason(g):
    rec = Recorder(extraction_result=extraction(price_pkr=30))  # "teen crore" read as 30
    s = start_run(g, voice(), rec.deps())
    assert "price_pkr" in s.pending.payload["weak_fields"]
    assert s.errors and s.errors[0].startswith("price_pkr: 30 is outside a normal sale price")


def test_text_runs_still_work_without_any_deps(g):
    s = start_run(g, StartRun(thread_id="t1", raw_text="plot chahiye"))
    assert s.history == ["extract", "validate", "save"] and s.stage is Stage.NEEDS_REVIEW


@pytest.mark.parametrize(
    ("lead", "field"),
    [
        (LeadRecord(intent="rent", price_pkr=500_000_000), "price_pkr"),  # rent of 50 crore
        (LeadRecord(intent="buy", price_pkr=10_000), "price_pkr"),
        (LeadRecord(area_marla=5000), "area_marla"),
        (LeadRecord(intent="sell", price_pkr=1_000_000_000, area_marla=2), "price_pkr"),
    ],
)
def test_lead_validators_flag_nonsense(lead, field):
    assert [i.field for i in check_lead(lead)] == [field]


def test_lead_validators_accept_real_notes_and_empty_fields():
    assert check_lead(LeadRecord(intent="rent", price_pkr=75_000)) == []
    assert check_lead(LeadRecord(intent="sell", price_pkr=70_000_000, area_marla=40)) == []
    assert check_lead(LeadRecord()) == []


LISTING = {
    "source": "zameen",
    "source_id": "z1",
    "property_type": "house",
    "city": "Lahore",
    "society": "DHA",
    "area_marla": 10,
    "price_pkr": 45_000_000,
}


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        ({"price_pkr": None}, ScrapeProblem.MISSING_PRICE),
        ({"area_marla": 0}, ScrapeProblem.MISSING_AREA),
        ({"society": ""}, ScrapeProblem.MISSING_LOCATION),
        ({"city": "Karachi"}, ScrapeProblem.NOT_LAHORE),
        ({"property_type": "farmhouse"}, ScrapeProblem.UNKNOWN_TYPE),
        ({"price_pkr": "call"}, ScrapeProblem.BAD_NUMBER),
        ({"price_pkr": 100}, ScrapeProblem.BAD_NUMBER),
        ({"source_id": ""}, ScrapeProblem.INVALID),
    ],
)
def test_every_bad_scrape_gets_a_reason_code(change, problem):
    row, issue = check_listing(LISTING | change)
    assert row is None and issue.problem is problem and issue.raw["source"] == "zameen"


def test_a_clean_scrape_passes():
    row, issue = check_listing(LISTING)
    assert issue is None and row.price_pkr == 45_000_000


# ---- worker on a real PostgreSQL ---------------------------------------------------------


@pytest.fixture(scope="module")
def pool():
    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool

    from backend.core.config import Settings
    from backend.db import schema

    base = schema.sync_dsn(Settings().database_url)
    dsn = schema.with_database(base, f"dealersflow_test_{os.getpid()}_worker")
    try:
        schema.ensure_database(dsn)
        schema.apply(dsn)
    except schema.DatabaseError as e:
        pytest.skip(f"no usable PostgreSQL here: {e}")
    p = ConnectionPool(
        dsn,
        min_size=1,
        max_size=3,
        open=True,
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
    )
    yield p
    p.close()
    schema.drop_database(dsn)


@pytest.fixture
def pg_graph(pool):
    from backend.workflow.service import open_postgres_checkpointer

    with pool.connection() as c:
        c.execute("TRUNCATE task RESTART IDENTITY")
    return build_graph(open_postgres_checkpointer(pool))


def _enqueue(pool, note, max_attempts=3):
    from backend.workflow.tasks import TaskKind, enqueue

    with pool.connection() as c:
        return enqueue(
            c,
            TaskKind.TRANSCRIBE,
            {"note_id": note},
            thread_id=f"voice-{note}",
            max_attempts=max_attempts,
        )


def _task(pool):
    with pool.connection() as c:
        return c.execute("SELECT status, attempts, error FROM task").fetchone()


def test_worker_runs_a_queued_note_to_the_review_pause(pool, pg_graph):
    from backend.workflow.worker import Worker

    rec = Recorder()
    _enqueue(pool, "note-aaaaaaaaaaaa")
    w = Worker(pg_graph, pool, rec.deps())
    assert w.run_once() is True and w.run_once() is False  # one job, then an empty queue
    assert _task(pool)["status"] == "done" and w.processed == 1
    snap = get_status(pg_graph, "voice-note-aaaaaaaaaaaa")
    assert snap.stage is Stage.NEEDS_REVIEW  # the checkpoint is in PostgreSQL


def test_worker_requeues_with_backoff_then_resumes_from_the_checkpoint(pool, pg_graph):
    from backend.workflow.worker import Worker

    outage = StepFailed("gemini: HTTP 503", retryable=True)
    rec = Recorder(transcribe_fails=[outage] * 3)  # more than the node's own 3 tries
    _enqueue(pool, "note-bbbbbbbbbbbb")
    w = Worker(pg_graph, pool, rec.deps())
    w.run_once()
    t = _task(pool)
    assert t["status"] == "queued" and t["attempts"] == 1 and "HTTP 503" in t["error"]
    assert rec.statuses[-1] == "queued" and rec.events[-1] == ("worker", "retry")
    with pool.connection() as c:  # skip the backoff wait
        c.execute("UPDATE task SET run_after = now()")
    w.run_once()
    assert _task(pool)["status"] == "done" and rec.calls["transcribe"] == 4


def test_worker_marks_the_note_failed_when_out_of_attempts(pool, pg_graph):
    from backend.workflow.worker import Worker

    rec = Recorder(transcribe_fails=[StepFailed("bad key", retryable=False)])
    _enqueue(pool, "note-cccccccccccc", max_attempts=1)
    w = Worker(pg_graph, pool, rec.deps())
    w.run_once()
    assert _task(pool)["status"] == "failed"
    assert rec.statuses[-1] == "failed" and rec.events[-1] == ("worker", "error")
    assert w.status()["last_error"].startswith("StepFailed: bad key")


def test_a_failure_no_retry_can_fix_is_not_requeued(pool, pg_graph):
    # regression (6 Dec 2026): a note with no speech went back to the queue 3 times
    from backend.workflow.worker import Worker

    rec = Recorder(transcribe_fails=[StepFailed("no speech found in this note", retryable=False)])
    _enqueue(pool, "note-dddddddddddd")  # max_attempts 3
    w = Worker(pg_graph, pool, rec.deps())
    w.run_once()
    t = _task(pool)
    assert t["status"] == "failed" and t["attempts"] == 1 and "no speech" in t["error"]
    assert rec.statuses[-1] == "failed" and w.run_once() is False
