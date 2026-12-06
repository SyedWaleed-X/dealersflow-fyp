"""Background task lifecycle (week 3): what a queued job is, how it moves, and how a worker
takes one without another worker taking the same one.

    t = enqueue(conn, TaskKind.TRANSCRIBE, {"audio_id": "upload-..."})
    job = claim(conn)                                   # queued -> running, or None
    finish(conn, job, TaskEvent.SUCCEED)                # running -> done
    finish(conn, job, TaskEvent.FAIL, error="...")      # running -> queued (backoff) or failed

The rules live in one pure function, `transition()`, so they are tested without a database.
The table is `task` in schema.sql; `claim()` uses FOR UPDATE SKIP LOCKED, so two workers never
get the same row and never wait on each other. The worker itself arrives in week 8. Why a
PostgreSQL table and not Celery + Redis: RATIONALE G5 (no extra server, our volume is tiny).

Run `python -m backend.workflow.tasks` to rewrite task_lifecycle.md from TRANSITIONS.
"""

import random
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field, model_validator


class TaskStatus(StrEnum):
    """A job's state in the queue."""

    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"  # out of attempts; a person has to look
    CANCELLED = "cancelled"


class TaskEvent(StrEnum):
    """What can happen to a job."""

    CLAIM = "claim"  # a worker takes it
    SUCCEED = "succeed"
    FAIL = "fail"  # retried with backoff until max_attempts, then failed
    CANCEL = "cancel"  # the dealer deleted the note, or an admin stopped it


class TaskKind(StrEnum):
    """Which kind of work a job is."""

    TRANSCRIBE = "transcribe"
    EXTRACT = "extract"
    EMBED = "embed"


TERMINAL = frozenset({TaskStatus.DONE, TaskStatus.FAILED, TaskStatus.CANCELLED})

# (from, event) -> to. FAIL from running goes to queued or failed depending on attempts left.
TRANSITIONS: dict[tuple[TaskStatus, TaskEvent], tuple[TaskStatus, ...]] = {
    (TaskStatus.QUEUED, TaskEvent.CLAIM): (TaskStatus.RUNNING,),
    (TaskStatus.QUEUED, TaskEvent.CANCEL): (TaskStatus.CANCELLED,),
    (TaskStatus.RUNNING, TaskEvent.SUCCEED): (TaskStatus.DONE,),
    (TaskStatus.RUNNING, TaskEvent.FAIL): (TaskStatus.QUEUED, TaskStatus.FAILED),
    (TaskStatus.RUNNING, TaskEvent.CANCEL): (TaskStatus.CANCELLED,),
}

BACKOFF_BASE_S = 5
BACKOFF_CAP_S = 300
MAX_ERROR_CHARS = 2000


class IllegalTransition(ValueError):
    """The event is not allowed from the task's current status."""


class TaskRecord(BaseModel):
    """One row of the task table, with its invariants checked."""

    id: int | None = None  # set by the database
    kind: TaskKind
    payload: dict = Field(default_factory=dict)  # JSON only: ids and settings, never audio bytes
    status: TaskStatus = TaskStatus.QUEUED
    attempts: int = Field(default=0, ge=0)
    max_attempts: int = Field(default=3, ge=1, le=10)
    run_after: datetime
    thread_id: str | None = None  # the LangGraph thread this job belongs to
    error: str | None = Field(default=None, max_length=MAX_ERROR_CHARS)
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None

    @model_validator(mode="after")
    def consistent(self) -> "TaskRecord":
        if self.attempts > self.max_attempts:
            raise ValueError("attempts can't exceed max_attempts")
        if self.status is TaskStatus.RUNNING and self.started_at is None:
            raise ValueError("a running task needs started_at")
        if (self.status in TERMINAL) != (self.finished_at is not None):
            raise ValueError("finished_at is set exactly when the task is done/failed/cancelled")
        return self


def backoff_s(attempt: int, rand: Callable[[], float] = random.random) -> float:
    """Exponential backoff with "equal jitter": half fixed, half random, so many failing jobs
    don't all retry at the same second. attempt 1 -> 2.5-5 s, 2 -> 5-10 s ... capped at 300 s."""
    ceiling = min(BACKOFF_CAP_S, BACKOFF_BASE_S * 2 ** (attempt - 1))
    return ceiling / 2 + rand() * ceiling / 2


def transition(
    task: TaskRecord,
    event: TaskEvent,
    now: datetime,
    *,
    error: str | None = None,
    rand: Callable[[], float] = random.random,
    give_up: bool = False,
) -> TaskRecord:
    """The new task after `event`. Pure: no database, no clock, so every rule is testable."""
    if (task.status, event) not in TRANSITIONS:
        raise IllegalTransition(f"can't {event.value} a {task.status.value} task")
    changes: dict = {}
    if event is TaskEvent.CLAIM:
        changes = {"status": TaskStatus.RUNNING, "attempts": task.attempts + 1, "started_at": now}
    elif event is TaskEvent.SUCCEED:
        changes = {"status": TaskStatus.DONE, "finished_at": now, "error": None}
    elif event is TaskEvent.CANCEL:
        changes = {"status": TaskStatus.CANCELLED, "finished_at": now}
    # FAIL with attempts left: back in the queue, unless a retry can't help (give_up: no speech
    # in the note, a bad key), which goes straight to failed with the reason
    elif task.attempts < task.max_attempts and not give_up:
        changes = {
            "status": TaskStatus.QUEUED,
            "run_after": now + timedelta(seconds=backoff_s(task.attempts, rand)),
            "started_at": None,
            "error": (error or "failed")[:MAX_ERROR_CHARS],
        }
    else:
        changes = {
            "status": TaskStatus.FAILED,
            "finished_at": now,
            "error": (error or "failed")[:MAX_ERROR_CHARS],
        }
    return task.model_copy(update=changes)


# ---- PostgreSQL --------------------------------------------------------------------------

CLAIM_SQL = """
UPDATE task SET status = 'running', attempts = attempts + 1, started_at = now()
WHERE id = (
    SELECT id FROM task
    WHERE status = 'queued' AND run_after <= now() AND kind = ANY(%(kinds)s)
    ORDER BY run_after, id
    FOR UPDATE SKIP LOCKED
    LIMIT 1
)
RETURNING *
"""


def enqueue(
    conn: psycopg.Connection,
    kind: TaskKind,
    payload: dict,
    *,
    thread_id: str | None = None,
    max_attempts: int = 3,
) -> TaskRecord:
    """Queue a new job and return it."""
    with conn.cursor(row_factory=dict_row) as cur:
        row = cur.execute(
            "INSERT INTO task (kind, payload, thread_id, max_attempts) VALUES (%s, %s, %s, %s) "
            "RETURNING *",
            (kind.value, Jsonb(payload), thread_id, max_attempts),
        ).fetchone()
    return TaskRecord.model_validate(row)


def claim(conn: psycopg.Connection, kinds: list[TaskKind] | None = None) -> TaskRecord | None:
    """Take the oldest due task (of these kinds), or None. Commit to release the row lock."""
    wanted = [k.value for k in (kinds or list(TaskKind))]
    with conn.cursor(row_factory=dict_row) as cur:
        row = cur.execute(CLAIM_SQL, {"kinds": wanted}).fetchone()
    return TaskRecord.model_validate(row) if row else None


def finish(
    conn: psycopg.Connection,
    task: TaskRecord,
    event: TaskEvent,
    *,
    error: str | None = None,
    now: datetime | None = None,
    give_up: bool = False,
) -> TaskRecord:
    """Apply `event` and save it, only if nobody changed the task since we read it."""
    new = transition(task, event, now or datetime.now(UTC), error=error, give_up=give_up)
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE task SET status = %s, run_after = %s, started_at = %s, finished_at = %s, "
            "error = %s WHERE id = %s AND status = %s AND attempts = %s",
            (
                new.status.value,
                new.run_after,
                new.started_at,
                new.finished_at,
                new.error,
                task.id,
                task.status.value,
                task.attempts,
            ),
        )
        if cur.rowcount != 1:
            raise IllegalTransition(f"task {task.id} changed underneath us; re-read it")
    return new


def lifecycle_table() -> str:
    """The transition table as markdown (task_lifecycle.md)."""
    lines = [
        "# Task lifecycle (generated by `python -m backend.workflow.tasks`, do not edit)",
        "",
        "| from | event | to | what changes |",
        "|---|---|---|---|",
    ]
    notes = {
        TaskEvent.CLAIM: "attempts + 1, started_at = now",
        TaskEvent.SUCCEED: "finished_at = now, error cleared",
        TaskEvent.FAIL: "attempts left: run_after = now + backoff, error kept; none left: failed",
        TaskEvent.CANCEL: "finished_at = now",
    }
    for (src, event), targets in TRANSITIONS.items():
        to = " or ".join(t.value for t in targets)
        lines.append(f"| {src.value} | {event.value} | {to} | {notes[event]} |")
    lines += [
        "",
        f"Terminal: {', '.join(sorted(s.value for s in TERMINAL))}. Every other "
        "(status, event) pair raises IllegalTransition.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    """Print and save task_lifecycle.md."""
    out = Path(__file__).with_name("task_lifecycle.md")
    out.write_bytes(lifecycle_table().encode("utf-8"))
    print(f"wrote {out.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
