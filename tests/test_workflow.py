import json

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from backend.workflow.graph import MAX_REDRAFTS, build_graph
from backend.workflow.service import (
    BadAnswer,
    RunConflict,
    RunNotFound,
    get_status,
    open_sqlite_checkpointer,
    resume_run,
    start_run,
)
from backend.workflow.state import REQUIRED_FIELDS, LeadRecord, Resume, Stage, StartRun

FULL = {
    "intent": "sell",
    "property_type": "house",
    "city": "Lahore",
    "society": "Bahria Town",
    "price_pkr": 31_000_000,
    "area_marla": 10,
    "phone": "03214567890",
}


def confident_lead() -> LeadRecord:
    return LeadRecord(**FULL, confidence={f: 0.99 for f in REQUIRED_FIELDS})


@pytest.fixture
def graph():
    return build_graph(InMemorySaver())


def test_confident_lead_skips_review_and_waits_for_approval(graph):
    s = start_run(graph, StartRun(thread_id="t1", lead=confident_lead()))
    assert s.stage is Stage.AWAITING_APPROVAL
    assert s.pending.kind == "approve_draft"
    assert "Bahria Town" in s.draft and "31,000,000" in s.draft
    assert s.history == ["extract", "validate", "save", "draft"]


def test_approval_releases_and_finishes(graph):
    start_run(graph, StartRun(thread_id="t2", lead=confident_lead()))
    s = resume_run(graph, "t2", Resume(approved=True))
    assert s.stage is Stage.APPROVED and s.pending is None
    assert s.history[-2:] == ["approval:yes", "release"]


def test_empty_lead_goes_to_dealer_review_with_every_field_weak(graph):
    s = start_run(graph, StartRun(thread_id="t3", raw_text="kuch samajh nahi aaya"))
    assert s.stage is Stage.NEEDS_REVIEW
    assert s.pending.payload["weak_fields"] == list(REQUIRED_FIELDS)


def test_review_answer_marks_fields_confirmed_and_moves_to_approval(graph):
    start_run(graph, StartRun(thread_id="t4"))
    s = resume_run(graph, "t4", Resume(lead=LeadRecord(**FULL)))
    assert s.stage is Stage.AWAITING_APPROVAL
    assert all(s.lead.confidence[f] == 1.0 for f in REQUIRED_FIELDS)


def test_rejecting_past_the_retry_limit_ends_without_release(graph):
    start_run(graph, StartRun(thread_id="t5", lead=confident_lead()))
    for attempt in range(1, MAX_REDRAFTS + 1):
        s = resume_run(graph, "t5", Resume(approved=False))
        assert s.stage is Stage.AWAITING_APPROVAL
        assert f"revision {attempt}" in s.draft
    s = resume_run(graph, "t5", Resume(approved=False))
    assert s.stage is Stage.REJECTED and s.pending is None
    assert "release" not in s.history


def test_release_only_ever_follows_an_explicit_yes(graph):
    start_run(graph, StartRun(thread_id="t6", lead=confident_lead()))
    resume_run(graph, "t6", Resume(approved=False))
    s = resume_run(graph, "t6", Resume(approved=True))
    i = s.history.index("release")
    assert s.history[i - 1] == "approval:yes"


def test_wrong_kind_of_answer_is_refused(graph):
    start_run(graph, StartRun(thread_id="t7", lead=confident_lead()))
    with pytest.raises(BadAnswer):
        resume_run(graph, "t7", Resume(lead=LeadRecord()))


def test_answering_a_finished_run_is_a_conflict(graph):
    start_run(graph, StartRun(thread_id="t8", lead=confident_lead()))
    resume_run(graph, "t8", Resume(approved=True))
    with pytest.raises(RunConflict):
        resume_run(graph, "t8", Resume(approved=True))


def test_duplicate_and_unknown_threads(graph):
    start_run(graph, StartRun(thread_id="t9", lead=confident_lead()))
    with pytest.raises(RunConflict):
        start_run(graph, StartRun(thread_id="t9"))
    with pytest.raises(RunNotFound):
        get_status(graph, "nope")


def test_state_is_json_native(graph):
    start_run(graph, StartRun(thread_id="t10", lead=confident_lead()))
    values = graph.get_state({"configurable": {"thread_id": "t10"}}).values
    json.dumps(values)  # raises if a Pydantic model or enum object slipped into state


def test_paused_run_survives_a_restart(tmp_path):
    db = tmp_path / "wf.sqlite"
    saver = open_sqlite_checkpointer(db)
    start_run(build_graph(saver), StartRun(thread_id="long-pause", lead=confident_lead()))
    saver.conn.close()  # "server restart": connection and graph object are gone

    fresh = build_graph(open_sqlite_checkpointer(db))
    assert get_status(fresh, "long-pause").stage is Stage.AWAITING_APPROVAL
    assert resume_run(fresh, "long-pause", Resume(approved=True)).stage is Stage.APPROVED


def test_thread_id_is_validated():
    with pytest.raises(ValueError):
        StartRun(thread_id="../../etc/passwd")
