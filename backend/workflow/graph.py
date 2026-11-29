"""The dealer workflow graph, week-1 prototype.

    START -> extract --all fields confident--> draft -> approval --yes--> release -> END
                 \\--weak fields--> review ----/          |--no, retries left--> draft
                                                         \\--no, out of retries--> END

`review` and `approval` call interrupt(): the run stops, the checkpointer saves it, and
it continues from that node whenever the dealer answers - seconds or days later, in the
same process or a new one. A resumed node re-runs from its first line, so everything
before interrupt() must be free of side effects.

Real transcribe / extract / price / match nodes plug in from week 13. For now extract
only passes through a dealer-typed lead, or produces an empty one that goes to review.
"""

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import interrupt

from backend.workflow.state import REQUIRED_FIELDS, LeadRecord, Stage, WorkflowState

CONFIDENCE_THRESHOLD = 0.75
MAX_REDRAFTS = 2


def extract(state: WorkflowState) -> dict:
    lead = LeadRecord.model_validate(state.get("lead") or {})
    return {
        "lead": lead.model_dump(mode="json"),
        "stage": Stage.STARTED.value,
        "redrafts": 0,
        "history": ["extract"],
    }


def route_after_extract(state: WorkflowState) -> str:
    lead = LeadRecord.model_validate(state["lead"])
    return "review" if lead.weak_fields(CONFIDENCE_THRESHOLD) else "draft"


def review(state: WorkflowState) -> dict:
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
    return {"lead": fixed.model_dump(mode="json"), "history": ["review"]}


def draft(state: WorkflowState) -> dict:
    lead = LeadRecord.model_validate(state["lead"])
    price = f"PKR {lead.price_pkr:,}" if lead.price_pkr else "price on call"
    area = f"{lead.area_marla:g} marla" if lead.area_marla else ""
    want = "chahiye" if lead.intent == "buy" else "available hai"
    text = (
        f"AoA! {lead.society or ''} {lead.phase or ''} {lead.city or ''} mein {area} "
        f"{lead.property_type or 'property'} {want}. Demand: {price}."
    )
    if state.get("redrafts"):
        text += f" (revision {state['redrafts']})"
    return {"draft": " ".join(text.split()), "history": ["draft"]}


def approval(state: WorkflowState) -> dict:
    answer = interrupt({"kind": "approve_draft", "draft": state["draft"]})
    if answer.get("approved"):
        return {"stage": Stage.APPROVED.value, "history": ["approval:yes"]}
    redrafts = state.get("redrafts", 0) + 1
    stage = Stage.REJECTED if redrafts > MAX_REDRAFTS else Stage.STARTED
    return {"redrafts": redrafts, "stage": stage.value, "history": ["approval:no"]}


def route_after_approval(state: WorkflowState) -> str:
    if state["stage"] == Stage.APPROVED.value:
        return "release"
    return END if state["stage"] == Stage.REJECTED.value else "draft"


def release(state: WorkflowState) -> dict:
    # Nothing is sent from here. The dealer gets the text and presses send in WhatsApp.
    return {"history": ["release"]}


def build_graph(checkpointer: BaseCheckpointSaver) -> CompiledStateGraph:
    g = StateGraph(WorkflowState)
    g.add_node("extract", extract)
    g.add_node("review", review)
    g.add_node("draft", draft)
    g.add_node("approval", approval)
    g.add_node("release", release)
    g.add_edge(START, "extract")
    g.add_conditional_edges("extract", route_after_extract, ["review", "draft"])
    g.add_edge("review", "draft")
    g.add_edge("draft", "approval")
    g.add_conditional_edges("approval", route_after_approval, ["release", "draft", END])
    g.add_edge("release", END)
    return g.compile(checkpointer=checkpointer)
