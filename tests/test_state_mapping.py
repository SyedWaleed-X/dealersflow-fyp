"""Route payload <-> state mapping, and the per-step tables checked against the real graph."""

import inspect
from pathlib import Path

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import ValidationError

from backend.workflow import graph as graph_module
from backend.workflow import mapping
from backend.workflow.graph import build_graph
from backend.workflow.service import BadAnswer, get_status, resume_run, start_run
from backend.workflow.state import (
    REQUIRED_FIELDS,
    LeadRecord,
    Pending,
    Resume,
    Stage,
    StartRun,
    TranscriptRecord,
)

FULL = {
    "intent": "buy",
    "property_type": "house",
    "city": "Lahore",
    "society": "DHA",
    "phase": "Phase 6",
    "price_pkr": 60_000_000,
    "area_marla": 20,
    "phone": "03214567890",
}
TRANSCRIPT = TranscriptRecord(
    text="DHA phase six mein ek kanal ghar chahiye, budget chhe crore",
    language="ur",
    language_prob=0.81,
    duration_s=4.2,
    segments=[{"start_s": 0.0, "end_s": 4.2, "text": "DHA phase six...", "avg_logprob": -0.4}],
    model="large-v3-turbo",
    device="cuda",
    compute_type="float16",
    decode_s=0.31,
)


def confident() -> LeadRecord:
    return LeadRecord(**FULL, confidence={f: 0.99 for f in REQUIRED_FIELDS})


# ---- payload -> state ---------------------------------------------------------------


def test_start_payload_becomes_json_native_state():
    state = mapping.start_to_state(StartRun(thread_id="a", source="form", lead=confident()))
    assert state["lead"]["intent"] == "buy"  # enum dumped to its value, not Intent.BUY
    assert state["lead"]["phase"] == "Phase 6"
    assert set(state) == {
        "source",
        "raw_text",
        "audio_path",
        "transcript",
        "lead",
        "note_id",
        "audio",
    }
    assert "thread_id" not in state  # config, not state


def test_transcript_fills_raw_text_only_when_text_is_empty():
    voice = mapping.start_to_state(StartRun(thread_id="a", source="voice", transcript=TRANSCRIPT))
    assert voice["raw_text"] == TRANSCRIPT.text
    assert voice["transcript"]["device"] == "cuda"
    typed = mapping.start_to_state(
        StartRun(thread_id="b", source="voice", raw_text="typed by dealer", transcript=TRANSCRIPT)
    )
    assert typed["raw_text"] == "typed by dealer"


@pytest.mark.parametrize(
    ("payload", "error"),
    [
        ({"source": "form"}, "needs `lead`"),
        ({"source": "voice"}, "needs `audio`, `audio_path` or `transcript`"),
    ],
)
def test_mislabelled_source_is_refused(payload, error):
    with pytest.raises(ValidationError, match=error):
        StartRun(thread_id="x", **payload)


def test_empty_text_run_is_still_allowed():
    # the dealer opens a blank run and fills everything at the review step
    assert mapping.start_to_state(StartRun(thread_id="x"))["lead"] is None


@pytest.mark.parametrize(
    ("kind", "answer", "expected"),
    [
        ("approve_draft", Resume(approved=False), {"approved": False}),
        ("review_fields", Resume(lead=LeadRecord(city="Lahore")), {"city": "Lahore"}),
    ],
)
def test_resume_value_matches_the_pause(kind, answer, expected):
    value = mapping.resume_value(Pending(kind=kind, payload={}), answer)
    assert expected.items() <= value.items()


def test_resume_value_refuses_the_other_half():
    with pytest.raises(ValueError, match="send `approved`"):
        mapping.resume_value(Pending(kind="approve_draft", payload={}), Resume(lead=LeadRecord()))


def test_transcript_survives_the_round_trip_to_status():
    g = build_graph(InMemorySaver())
    start_run(g, StartRun(thread_id="v1", source="voice", transcript=TRANSCRIPT))
    s = get_status(g, "v1")
    assert s.transcript == TRANSCRIPT
    assert s.stage is Stage.NEEDS_REVIEW  # nothing extracted yet, so the dealer reviews


def test_wrong_answer_is_a_bad_answer_not_a_crash():
    g = build_graph(InMemorySaver())
    start_run(g, StartRun(thread_id="w1", source="form", lead=confident()))
    with pytest.raises(BadAnswer):
        resume_run(g, "w1", Resume(lead=confident()))


# ---- per-step tables vs the real graph ---------------------------------------------


class TrackedState(dict):
    """A state dict that remembers which keys a node looked at."""

    def __init__(self, data: dict, seen: set[str]):
        super().__init__(data)
        self.seen = seen

    def __getitem__(self, key):
        self.seen.add(key)
        return super().__getitem__(key)

    def get(self, key, default=None):
        self.seen.add(key)
        return super().get(key, default)


@pytest.fixture
def tracked(monkeypatch):
    """Build the graph with every node wrapped; returns (graph, reads, writes) per node."""
    reads: dict[str, set[str]] = {s.node: set() for s in mapping.STEPS}
    writes: dict[str, set[str]] = {s.node: set() for s in mapping.STEPS}

    def wrap(name, fn):
        takes_runtime = "runtime" in inspect.signature(fn).parameters

        def node(state, runtime):
            tracked_state = TrackedState(state, reads[name])
            out = fn(tracked_state, runtime) if takes_runtime else fn(tracked_state)
            writes[name].update(out)
            return out

        return node

    for name in reads:
        monkeypatch.setattr(graph_module, name, wrap(name, getattr(graph_module, name)))
    return build_graph(InMemorySaver()), reads, writes


def drive_every_path(g) -> None:
    # 1. confident lead, approved first time
    start_run(g, StartRun(thread_id="p1", source="form", lead=confident()))
    resume_run(g, "p1", Resume(approved=True))
    # 2. weak lead -> review -> rejected until out of retries
    start_run(g, StartRun(thread_id="p2", raw_text="plot chahiye"))
    resume_run(g, "p2", Resume(lead=LeadRecord(**FULL)))
    for _ in range(graph_module.MAX_REDRAFTS + 1):
        resume_run(g, "p2", Resume(approved=False))
    assert get_status(g, "p2").stage is Stage.REJECTED
    # 3. one rejection, then approved
    start_run(g, StartRun(thread_id="p3", source="form", lead=confident()))
    resume_run(g, "p3", Resume(approved=False))
    resume_run(g, "p3", Resume(approved=True))
    # 4. voice note (fake models): transcribe -> extract -> validate -> save -> review -> save
    from tests.test_voice_graph import AUDIO, Recorder, extraction

    rec = Recorder()
    voice = StartRun(thread_id="p4", source="voice", note_id="note-abcdefabcdef", audio=AUDIO)
    start_run(g, voice, rec.deps())
    resume_run(g, "p4", Resume(lead=LeadRecord(**FULL)), rec.deps())
    # 5. voice note that is not a lead: filed after save
    rec = Recorder(extraction_result=extraction("visit", intent=None))
    start_run(g, voice.model_copy(update={"thread_id": "p5"}), rec.deps())


def test_step_table_lists_exactly_what_each_node_reads_and_writes(tracked):
    g, reads, writes = tracked
    drive_every_path(g)
    for step in mapping.STEPS:
        assert reads[step.node] == step.reads, f"{step.node} reads"
        assert writes[step.node] == step.writes, f"{step.node} writes"


def test_step_table_covers_every_graph_node():
    nodes = set(build_graph(InMemorySaver()).get_graph().nodes) - {"__start__", "__end__"}
    assert nodes == {s.node for s in mapping.STEPS}


def test_pause_kinds_in_table_match_the_graph():
    g = build_graph(InMemorySaver())
    s = start_run(g, StartRun(thread_id="k1", raw_text="?"))
    assert s.pending.kind == next(x.pauses for x in mapping.STEPS if x.node == "review")
    s = resume_run(g, "k1", Resume(lead=LeadRecord(**FULL)))
    assert s.pending.kind == next(x.pauses for x in mapping.STEPS if x.node == "approval")


def test_every_state_key_is_documented():
    from backend.workflow.state import WorkflowState

    used = set().union(*(s.reads | s.writes for s in mapping.STEPS)) | set(mapping.CARRIED_ONLY)
    assert used == set(WorkflowState.__annotations__)


def test_committed_tables_doc_is_current():
    doc = Path(mapping.__file__).with_name("state_tables.md")
    assert doc.read_text(encoding="utf-8") == mapping.render_markdown(), (
        "run `uv run python -m backend.workflow.mapping` to regenerate state_tables.md"
    )
