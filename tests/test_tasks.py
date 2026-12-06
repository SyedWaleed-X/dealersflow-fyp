"""Task lifecycle: every (status, event) pair, retries and backoff without a database; then the
`task` table and SKIP LOCKED claiming on real PostgreSQL with two workers at once."""

import os
import threading
import time
from datetime import UTC, datetime, timedelta

import psycopg
import pytest

from backend.core.config import Settings
from backend.db import schema
from backend.workflow import tasks
from backend.workflow.tasks import (
    IllegalTransition,
    TaskEvent,
    TaskKind,
    TaskRecord,
    TaskStatus,
    transition,
)

NOW = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)


def make(status=TaskStatus.QUEUED, attempts=0, max_attempts=3) -> TaskRecord:
    started = NOW if status is not TaskStatus.QUEUED else None
    finished = NOW if status in tasks.TERMINAL else None
    return TaskRecord(
        kind=TaskKind.TRANSCRIBE,
        status=status,
        attempts=attempts,
        max_attempts=max_attempts,
        run_after=NOW,
        created_at=NOW,
        started_at=started,
        finished_at=finished,
    )


# ---- pure rules ----------------------------------------------------------------------------


@pytest.mark.parametrize("status", list(TaskStatus))
@pytest.mark.parametrize("event", list(TaskEvent))
def test_every_status_event_pair_is_either_allowed_or_refused(status, event):
    task = make(status, attempts=1 if status is not TaskStatus.QUEUED else 0)
    if (status, event) in tasks.TRANSITIONS:
        new = transition(task, event, NOW, rand=lambda: 0.5)
        assert new.status in tasks.TRANSITIONS[(status, event)]
        TaskRecord.model_validate(new.model_dump())  # the result is itself a valid record
    else:
        with pytest.raises(IllegalTransition):
            transition(task, event, NOW)


def test_terminal_states_accept_nothing():
    for status in tasks.TERMINAL:
        assert not [k for k in tasks.TRANSITIONS if k[0] is status]


def test_claim_counts_the_attempt():
    new = transition(make(), TaskEvent.CLAIM, NOW)
    assert (new.status, new.attempts, new.started_at) == (TaskStatus.RUNNING, 1, NOW)


def test_failure_with_attempts_left_goes_back_to_the_queue_later():
    running = make(TaskStatus.RUNNING, attempts=1)
    new = transition(running, TaskEvent.FAIL, NOW, error="cuda oom", rand=lambda: 0.0)
    assert new.status is TaskStatus.QUEUED and new.started_at is None
    assert new.run_after == NOW + timedelta(seconds=2.5)  # attempt 1: 2.5-5 s
    assert new.error == "cuda oom"


def test_last_failure_is_final():
    new = transition(make(TaskStatus.RUNNING, attempts=3), TaskEvent.FAIL, NOW, error="bad file")
    assert new.status is TaskStatus.FAILED and new.finished_at == NOW


def test_three_failures_walk_the_whole_retry_path():
    t = make()
    for _ in range(3):
        t = transition(t, TaskEvent.CLAIM, NOW)
        t = transition(t, TaskEvent.FAIL, NOW, rand=lambda: 1.0)
    assert (t.status, t.attempts) == (TaskStatus.FAILED, 3)


@pytest.mark.parametrize(
    ("attempt", "low", "high"),
    [(1, 2.5, 5), (2, 5, 10), (3, 10, 20), (9, 150, 300), (30, 150, 300)],
)
def test_backoff_doubles_and_is_capped(attempt, low, high):
    assert tasks.backoff_s(attempt, lambda: 0.0) == low
    assert tasks.backoff_s(attempt, lambda: 1.0) == high


def test_long_errors_are_cut_to_fit_the_column():
    new = transition(make(TaskStatus.RUNNING, attempts=3), TaskEvent.FAIL, NOW, error="x" * 5000)
    assert len(new.error) == tasks.MAX_ERROR_CHARS


@pytest.mark.parametrize(
    "bad",
    [
        {"status": TaskStatus.RUNNING, "started_at": None},
        {"status": TaskStatus.DONE, "finished_at": None},
        {"status": TaskStatus.QUEUED, "finished_at": NOW},
        {"attempts": 4, "max_attempts": 3},
    ],
)
def test_inconsistent_records_are_refused(bad):
    data = make().model_dump() | {"started_at": NOW} | bad
    with pytest.raises(ValueError):
        TaskRecord.model_validate(data)


def test_lifecycle_doc_is_current():
    doc = (tasks.Path(tasks.__file__).with_name("task_lifecycle.md")).read_text(encoding="utf-8")
    assert doc == tasks.lifecycle_table()


# ---- real PostgreSQL ---------------------------------------------------------------------


@pytest.fixture(scope="module")
def dsn():
    base = schema.sync_dsn(Settings().database_url)
    test_dsn = schema.with_database(base, f"dealersflow_test_{os.getpid()}_tasks")
    try:
        schema.ensure_database(test_dsn)
        schema.apply(test_dsn)
    except schema.DatabaseError as e:
        pytest.skip(f"no usable PostgreSQL here: {e}")
    yield test_dsn
    schema.drop_database(test_dsn)


@pytest.fixture
def conn(dsn):
    with psycopg.connect(dsn, autocommit=True) as c:
        c.execute("TRUNCATE task RESTART IDENTITY")
        yield c


def test_enqueue_claim_finish_round_trip(conn):
    t = tasks.enqueue(conn, TaskKind.TRANSCRIBE, {"audio_id": "upload-abc"}, thread_id="lead-1")
    assert t.status is TaskStatus.QUEUED and t.payload == {"audio_id": "upload-abc"}
    job = tasks.claim(conn)
    assert job.id == t.id and job.status is TaskStatus.RUNNING and job.attempts == 1
    done = tasks.finish(conn, job, TaskEvent.SUCCEED)
    assert done.status is TaskStatus.DONE
    assert tasks.claim(conn) is None


def test_failed_job_is_not_claimable_until_its_backoff_ends(conn):
    tasks.enqueue(conn, TaskKind.EXTRACT, {})
    job = tasks.claim(conn)
    tasks.finish(conn, job, TaskEvent.FAIL, error="ollama down")
    assert tasks.claim(conn) is None  # run_after is in the future
    conn.execute("UPDATE task SET run_after = now() - interval '1 s'")
    again = tasks.claim(conn)
    assert again.attempts == 2 and again.error == "ollama down"


def test_claim_only_takes_the_kinds_asked_for(conn):
    tasks.enqueue(conn, TaskKind.EMBED, {})
    assert tasks.claim(conn, [TaskKind.TRANSCRIBE]) is None
    assert tasks.claim(conn, [TaskKind.EMBED]).kind is TaskKind.EMBED


def test_stale_finish_is_refused(conn):
    tasks.enqueue(conn, TaskKind.TRANSCRIBE, {})
    job = tasks.claim(conn)
    tasks.finish(conn, job, TaskEvent.CANCEL)
    with pytest.raises(IllegalTransition, match="changed underneath"):
        tasks.finish(conn, job, TaskEvent.SUCCEED)  # still holds the old 'running' copy


def test_database_refuses_impossible_rows(conn):
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute(
            "INSERT INTO task (kind, status) VALUES ('transcribe', 'running')"
        )  # no started_at
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute("INSERT INTO task (kind, status) VALUES ('transcribe', 'sleeping')")


def test_a_locked_row_is_skipped_not_waited_for(dsn, conn):
    for _ in range(2):
        tasks.enqueue(conn, TaskKind.TRANSCRIBE, {})
    with psycopg.connect(dsn) as a, psycopg.connect(dsn) as b:  # not autocommit: locks are held
        b.execute("SET lock_timeout = '1s'")  # if it waited instead of skipping, this fails
        first = tasks.claim(a)
        second = tasks.claim(b)
        assert first.id != second.id
        a.commit()
        b.commit()


def test_two_workers_never_take_the_same_task(dsn, conn):
    for i in range(40):
        tasks.enqueue(conn, TaskKind.TRANSCRIBE, {"n": i})
    taken: dict[str, list[int]] = {"a": [], "b": []}
    # Both connect first, then start together; each job holds its row lock for 5 ms (like real
    # work), so the other worker really meets locked rows and must skip them. Without this, one
    # worker could drain all 40 jobs before the other had connected (a flaky test, found 6 Dec).
    start = threading.Barrier(2)

    def worker(name: str) -> None:
        with psycopg.connect(dsn) as c:
            start.wait(timeout=10)
            while job := tasks.claim(c):
                taken[name].append(job.id)
                time.sleep(0.005)
                tasks.finish(c, job, TaskEvent.SUCCEED)
                c.commit()

    threads = [threading.Thread(target=worker, args=(n,)) for n in taken]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    ids = taken["a"] + taken["b"]
    assert sorted(ids) == list(range(1, 41))  # every task exactly once
    assert taken["a"] and taken["b"]  # both really worked
    left = conn.execute("SELECT count(*) FROM task WHERE status <> 'done'").fetchone()[0]
    assert left == 0


def test_give_up_fails_at_once_even_with_attempts_left():
    task = TaskRecord.model_validate(
        {
            "id": 1,
            "kind": "transcribe",
            "payload": {},
            "status": "running",
            "attempts": 1,
            "max_attempts": 3,
            "run_after": NOW,
            "started_at": NOW,
            "created_at": NOW,
        }
    )
    new = transition(task, TaskEvent.FAIL, NOW, error="no speech", give_up=True)
    assert new.status is TaskStatus.FAILED and new.finished_at == NOW and new.error == "no speech"
