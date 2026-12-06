"""Dealer workflow over HTTP (Rehan's service.py behind FastAPI). Week 1 integration glue.

POST /api/workflow/runs                   start a run (usually returns paused)
GET  /api/workflow/runs/{thread_id}       current status + what it is waiting for
POST /api/workflow/runs/{thread_id}/resume  answer the pause (fields or approval)
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from langgraph.graph.state import CompiledStateGraph

from backend.workflow import service
from backend.workflow.graph import Deps
from backend.workflow.state import Resume, RunStatus, StartRun

router = APIRouter(prefix="/api/workflow", tags=["workflow"])


def get_graph(request: Request) -> CompiledStateGraph:
    """The compiled workflow graph (dependency)."""
    return request.app.state.workflow


GraphDep = Annotated[CompiledStateGraph, Depends(get_graph)]


def get_deps(request: Request) -> Deps:
    """The run context with models and storage (dependency)."""
    # week 4: the real models + storage (backend/pipeline.py); plain Deps() runs text-only
    return getattr(request.app.state, "deps", None) or Deps()


DepsDep = Annotated[Deps, Depends(get_deps)]
ERRORS = {service.RunNotFound: 404, service.RunConflict: 409, service.BadAnswer: 422}


def _call(fn, *args) -> RunStatus:
    try:
        return fn(*args)
    except service.WorkflowError as e:
        raise HTTPException(ERRORS[type(e)], str(e)) from e


# plain def: graph.invoke and SqliteSaver are sync, FastAPI runs these in its threadpool
@router.post("/runs", status_code=201)
def start(req: StartRun, graph: GraphDep, deps: DepsDep) -> RunStatus:
    return _call(service.start_run, graph, req, deps)


@router.get("/runs/{thread_id}")
def status(thread_id: str, graph: GraphDep) -> RunStatus:
    return _call(service.get_status, graph, thread_id)


@router.post("/runs/{thread_id}/resume")
def resume(thread_id: str, answer: Resume, graph: GraphDep, deps: DepsDep) -> RunStatus:
    # the dealer's answer continues the run: save (confirmed) -> draft -> approval pause
    return _call(service.resume_run, graph, thread_id, answer, deps)
