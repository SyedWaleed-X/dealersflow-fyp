"""The only functions the API layer should call. They speak Pydantic (state.py), not LangGraph.

graph = build_graph(open_sqlite_checkpointer(path))
start_run(graph, StartRun(...))  -> RunStatus   (usually paused, waiting on the dealer)
get_status(graph, thread_id)     -> RunStatus
resume_run(graph, thread_id, Resume(...)) -> RunStatus
"""

import sqlite3
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command

from backend.workflow.mapping import resume_value, start_to_state, state_to_status
from backend.workflow.state import Resume, RunStatus, StartRun


class WorkflowError(Exception):
    """Base class; the API maps subclasses to HTTP codes."""


class RunNotFound(WorkflowError):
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


def _config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}}


def start_run(graph: CompiledStateGraph, req: StartRun) -> RunStatus:
    if graph.get_state(_config(req.thread_id)).values:
        raise RunConflict(f"thread '{req.thread_id}' already exists")
    graph.invoke(start_to_state(req), _config(req.thread_id))
    return get_status(graph, req.thread_id)


def get_status(graph: CompiledStateGraph, thread_id: str) -> RunStatus:
    snap = graph.get_state(_config(thread_id))
    if not snap.values:
        raise RunNotFound(f"no run with thread id '{thread_id}'")
    return state_to_status(thread_id, snap.values, snap.interrupts)


def resume_run(graph: CompiledStateGraph, thread_id: str, answer: Resume) -> RunStatus:
    status = get_status(graph, thread_id)
    if status.pending is None:
        raise RunConflict(f"run '{thread_id}' is not waiting for anything (stage {status.stage})")
    try:
        value = resume_value(status.pending, answer)
    except ValueError as e:
        raise BadAnswer(str(e)) from e
    graph.invoke(Command(resume=value), _config(thread_id))
    return get_status(graph, thread_id)
