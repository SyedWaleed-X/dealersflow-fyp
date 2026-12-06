"""Background worker: takes `transcribe` jobs from the task table and runs each note's graph.

    worker = Worker(graph, pool, deps)     # deps: graph.Deps with load_note in `extra`
    worker.start()                         # a daemon thread, polls every 0.5 s
    worker.run_once()                      # one job, for tests; True if it did something
    worker.stop()

Two layers of retry, each for its own kind of failure:
  1. inside the graph, RetryPolicy retries a model step 3 times over ~3 s (a Gemini hiccup);
  2. if the step still fails, the task goes back to the queue with backoff (5 s, 10 s, ...,
     tasks.py) and the next try continues the SAME LangGraph thread from its last
     checkpoint: transcribing again is skipped if it had finished.
After max_attempts the note is marked failed with the reason, for a person to look at.
A run that pauses for the dealer (review) ends the job: the dealer's answer resumes it.
"""

import threading
import time

from langgraph.graph.state import CompiledStateGraph

from backend.workflow import service
from backend.workflow.graph import Deps, StepFailed
from backend.workflow.state import StartRun
from backend.workflow.tasks import TaskEvent, TaskKind, TaskStatus, claim, finish


class Worker:
    """One thread, one job at a time (the GPU or the API quota is the bottleneck, not us)."""

    def __init__(self, graph: CompiledStateGraph, pool, deps: Deps, *, poll_s: float = 0.5):
        self.graph, self.pool, self.deps, self.poll_s = graph, pool, deps, poll_s
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.processed = 0
        self.last_error: str | None = None

    def run_once(self) -> bool:
        """Claim one due job and process it. False when the queue is empty."""
        with self.pool.connection() as conn:
            task = claim(conn, [TaskKind.TRANSCRIBE])
        if task is None:
            return False
        note_id = task.payload["note_id"]
        thread_id = task.thread_id or f"voice-{note_id}"
        try:
            if self.graph.get_state({"configurable": {"thread_id": thread_id}}).values:
                service.continue_run(self.graph, thread_id, self.deps)  # a retry: resume
            else:
                audio = self.deps.extra["load_note"](note_id)
                req = StartRun(thread_id=thread_id, source="voice", note_id=note_id, audio=audio)
                service.start_run(self.graph, req, self.deps)
        # process boundary: whatever one note does, the worker must live on and say why
        except Exception as e:  # noqa: BLE001
            reason = f"{type(e).__name__}: {e}"[:1500]
            self.last_error = reason
            with self.pool.connection() as conn:
                # a failure a retry can't fix (no speech, bad key) fails now, not 3 times later
                permanent = isinstance(e, StepFailed) and not e.retryable
                after = finish(conn, task, TaskEvent.FAIL, error=reason, give_up=permanent)
            if after.status is TaskStatus.FAILED:
                self.deps.set_status(note_id, "failed", reason)
                self.deps.event(
                    note_id,
                    "worker",
                    "error",
                    None,
                    {"error": reason, "attempt": task.attempts, "final": True},
                )
            else:
                wait = max(0, round(after.run_after.timestamp() - time.time()))
                self.deps.set_status(note_id, "queued", f"retrying in {wait} s: {reason}")
                self.deps.event(
                    note_id,
                    "worker",
                    "retry",
                    None,
                    {"error": reason, "attempt": task.attempts, "retry_in_s": wait},
                )
            return True
        with self.pool.connection() as conn:
            finish(conn, task, TaskEvent.SUCCEED)
        self.processed += 1
        return True

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                busy = self.run_once()
            # the database can vanish under us (laptop sleep, PG restart): wait and try again
            except Exception as e:  # noqa: BLE001
                self.last_error = f"{type(e).__name__}: {e}"[:500]
                busy = False
            if not busy:
                self._stop.wait(self.poll_s)

    def start(self) -> None:
        """Start polling in a daemon thread (stops with the process or stop())."""
        self._thread = threading.Thread(target=self._loop, name="voice-worker", daemon=True)
        self._thread.start()

    def stop(self, timeout_s: float = 10.0) -> None:
        """Finish the current job, then stop."""
        self._stop.set()
        if self._thread:
            self._thread.join(timeout_s)

    def status(self) -> dict:
        """For /api/system: is it alive, how much it did, the last failure."""
        alive = bool(self._thread and self._thread.is_alive())
        return {"running": alive, "processed": self.processed, "last_error": self.last_error}
