"""Pause/resume across separate processes, the way a dealer would actually use it.

    uv run python -m demos.rehan                      full scripted run (each step is a NEW process)
    uv run python -m demos.rehan status <thread>      show one run
    uv run python -m demos.rehan answer <thread> '{"approved": true}'
    uv run python -m demos.rehan tables               print + save the route/step state tables

State lives in .data/workflow.sqlite inside this folder, so a run started today can be
approved tomorrow after a reboot.
"""

import json
import subprocess
import sys
import time
from pathlib import Path

from backend.workflow import mapping
from backend.workflow.graph import build_graph
from backend.workflow.service import get_status, open_sqlite_checkpointer, resume_run, start_run
from backend.workflow.state import LeadRecord, Resume, StartRun

DB = Path(__file__).resolve().parents[1] / ".data" / "workflow.sqlite"


def show(status) -> None:
    pending = f"waiting for: {status.pending.kind}" if status.pending else "not waiting"
    print(f"  stage={status.stage.value}  {pending}")
    if status.draft:
        print(f"  draft: {status.draft}")
    print(f"  history: {' -> '.join(status.history)}")


def step(argv: list[str]) -> None:
    graph = build_graph(open_sqlite_checkpointer(DB))
    cmd, thread = argv[0], argv[1]
    if cmd == "start":
        # a lead typed in a hurry: phone missing, so the dealer gets asked to fill it
        lead = LeadRecord(
            intent="sell",
            property_type="plot",
            city="Lahore",
            society="DHA Phase 6",
            price_pkr=52_500_000,
            area_marla=20,
            confidence={
                f: 0.95
                for f in ("intent", "property_type", "city", "society", "price_pkr", "area_marla")
            },
        )
        show(start_run(graph, StartRun(thread_id=thread, source="form", lead=lead)))
    elif cmd == "status":
        show(get_status(graph, thread))
    elif cmd == "answer":
        show(resume_run(graph, thread, Resume.model_validate(json.loads(argv[2]))))


def scripted() -> None:
    thread = f"demo-{int(time.time())}"
    fixed_lead = {
        "intent": "sell",
        "property_type": "plot",
        "city": "Lahore",
        "society": "DHA Phase 6",
        "price_pkr": 52_500_000,
        "area_marla": 20,
        "phone": "03001234567",
    }
    steps = [
        ("dealer submits a lead with no phone number", ["start", thread]),
        (
            "(new process) dealer fills in the phone",
            ["answer", thread, json.dumps({"lead": fixed_lead})],
        ),
        ("(new process) dealer rejects the first draft", ["answer", thread, '{"approved": false}']),
        ("(new process) dealer approves the redraft", ["answer", thread, '{"approved": true}']),
    ]
    print(f"thread {thread}, checkpoints in {DB}\n")
    for title, args in steps:
        print(f"> {title}", flush=True)
        subprocess.run([sys.executable, "-m", "demos.rehan", *args], check=True)
        print(flush=True)
    print("nothing was sent anywhere: the approved text is handed to the dealer to send by hand.")


def tables() -> None:
    doc = Path(mapping.__file__).with_name("state_tables.md")
    text = mapping.render_markdown()
    doc.write_bytes(text.encode())  # LF on Windows too, the test compares exact text
    print(text)
    print(f"saved {doc}")


if __name__ == "__main__":
    if sys.argv[1:] == ["tables"]:
        tables()
    elif len(sys.argv) > 1:
        step(sys.argv[1:])
    else:
        scripted()
