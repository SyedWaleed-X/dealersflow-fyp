"""The only functions the API layer should call. They speak Pydantic (state.py), not LangGraph.

graph = build_graph(open_postgres_checkpointer(pool))     # or open_sqlite_checkpointer(path)
start_run(graph, StartRun(...), deps)   -> RunStatus   (usually paused, waiting on the dealer)
get_status(graph, thread_id)            -> RunStatus
resume_run(graph, thread_id, Resume(...), deps) -> RunStatus
continue_run(graph, thread_id, deps)    -> RunStatus   (after a crash: from the last checkpoint)

Every run uses durability="sync": a step's checkpoint is on disk before the next step starts,
so a crash never loses a finished model call.
"""

import sqlite3
from pathlib import Path

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command

from backend.workflow.graph import Deps
from backend.workflow.mapping import resume_value, start_to_state, state_to_status
from backend.workflow.state import Resume, RunStatus, StartRun


class WorkflowError(Exception):
    """Base class; the API maps subclasses to HTTP codes."""


class RunNotFound(WorkflowError):
    """No run with this thread id (HTTP 404)."""

    pass


class RunConflict(WorkflowError):
    """Thread id already used, or the run is not paused when an answer arrives."""


class BadAnswer(WorkflowError):
    """The answer doesn't match what the run is waiting for."""


def open_sqlite_checkpointer(path: Path) -> SqliteSaver:
    """File-backed checkpointer: paused runs survive restarts. Postgres replaces it in week 13."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # FastAPI runs sync endpoints in a threadpool; SqliteSaver serialises access with its own lock
    return SqliteSaver(sqlite3.connect(path, check_same_thread=False))


def open_postgres_checkpointer(pool) -> PostgresSaver:
    """Checkpoints in PostgreSQL next to the data (week 4, PLAN W13 pulled forward).

    `pool` is a psycopg ConnectionPool opened with autocommit, prepare_threshold=0 and dict
    rows (backend/db/session.make_sync_pool). setup() creates LangGraph's tables once.
    """
    saver = PostgresSaver(pool)
    saver.setup()
    return saver


def _config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}}


def start_run(graph: CompiledStateGraph, req: StartRun, deps: Deps | None = None) -> RunStatus:
    """Start a run and return its status (usually paused)."""
    if graph.get_state(_config(req.thread_id)).values:
        raise RunConflict(f"thread '{req.thread_id}' already exists")
    graph.invoke(
        start_to_state(req), _config(req.thread_id), context=deps or Deps(), durability="sync"
    )
    return get_status(graph, req.thread_id)


def continue_run(graph: CompiledStateGraph, thread_id: str, deps: Deps | None = None) -> RunStatus:
    """Re-run from the last saved checkpoint (a step failed or the process died mid-run).
    Finished steps are not repeated. A run paused for the dealer stays paused."""
    snap = graph.get_state(_config(thread_id))
    if not snap.values:
        raise RunNotFound(f"no run with thread id '{thread_id}'")
    if snap.next and not snap.interrupts:
        graph.invoke(None, _config(thread_id), context=deps or Deps(), durability="sync")
    return get_status(graph, thread_id)


def get_status(graph: CompiledStateGraph, thread_id: str) -> RunStatus:
    """The run's stage, pause and data."""
    snap = graph.get_state(_config(thread_id))
    if not snap.values:
        raise RunNotFound(f"no run with thread id '{thread_id}'")
    return state_to_status(thread_id, snap.values, snap.interrupts)


def resume_run(
    graph: CompiledStateGraph, thread_id: str, answer: Resume, deps: Deps | None = None
) -> RunStatus:
    """Answer the run's pause and continue it."""
    status = get_status(graph, thread_id)
    if status.pending is None:
        raise RunConflict(f"run '{thread_id}' is not waiting for anything (stage {status.stage})")
    try:
        value = resume_value(status.pending, answer)
    except ValueError as e:
        raise BadAnswer(str(e)) from e
    graph.invoke(
        Command(resume=value), _config(thread_id), context=deps or Deps(), durability="sync"
    )
    return get_status(graph, thread_id)
