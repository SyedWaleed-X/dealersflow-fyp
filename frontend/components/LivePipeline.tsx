"use client";

// One voice note going through the LangGraph workflow, live: the graph's nodes light up as the
// worker reaches them (from the run_event rows), then the transcript, the extracted lead with
// a confidence per field, and the dealer's next step (fix fields, approve the draft).
// Polls GET /api/notes/{id} fast while the note is moving, slowly once it waits on a person.
import { AlertTriangle, AudioLines, Check, Database, Loader2, PauseCircle, ScanText, ShieldCheck, Timer } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { DraftBox } from "@/components/DraftBox";
import { LeadPanel } from "@/components/LeadPanel";
import { ReviewForm } from "@/components/ReviewForm";
import { Badge, type Tone } from "@/components/ui/Badge";
import { Loading } from "@/components/ui/States";
import { getJson, type NoteDetail, type NoteStatus, type RunEvent, type RunStatus } from "@/lib/api";
import { seconds } from "@/lib/format";

const NODES = [
  { id: "transcribe", label: "Transcribe", icon: AudioLines, live: "transcribing" },
  { id: "extract", label: "Extract", icon: ScanText, live: "extracting" },
  { id: "validate", label: "Validate", icon: ShieldCheck, live: "" },
  { id: "save", label: "Save", icon: Database, live: "" },
] as const;

const MOVING: NoteStatus[] = ["queued", "transcribing", "extracting"];

export const STATUS_TONE: Record<NoteStatus, Tone> = {
  queued: "cyan",
  transcribing: "cyan",
  extracting: "cyan",
  needs_review: "amber",
  saved: "mint",
  failed: "rose",
};

const EVENT_TONE: Record<RunEvent["status"], Tone> = {
  ok: "mint",
  fallback: "amber",
  retry: "amber",
  paused: "amber",
  error: "rose",
  skipped: "neutral",
};

type NodeState = "waiting" | "running" | RunEvent["status"];

function nodeState(id: string, live: string, note: NoteDetail): { state: NodeState; last?: RunEvent } {
  const mine = note.events.filter((e) => e.node === id);
  const last = mine.at(-1);
  if (last && !(note.status === live && last.status === "retry")) return { state: last.status, last };
  if (live && note.status === live) return { state: "running", last };
  return { state: "waiting", last };
}

const RING: Record<NodeState, string> = {
  waiting: "border-line text-muted",
  running: "border-cyan/60 text-cyan shadow-[0_0_24px_-6px_var(--color-cyan)]",
  ok: "border-mint/60 bg-mint/10 text-mint shadow-glow",
  fallback: "border-amber/60 bg-amber/10 text-amber",
  retry: "border-amber/60 text-amber",
  paused: "border-amber/60 bg-amber/10 text-amber",
  error: "border-rose/60 bg-rose/10 text-rose",
  skipped: "border-line text-muted",
};

function detailLine(e: RunEvent): string {
  const d = e.detail as Record<string, unknown>;
  if (typeof d.error === "string") return d.error;
  const parts = [d.provider && `${d.provider}`, d.model && `${d.model}`, d.extractor && `${d.extractor}`];
  if (Array.isArray(d.issues) && d.issues.length) parts.push(`${d.issues.length} issue(s)`);
  if (Array.isArray(d.weak) && d.weak.length) parts.push(`to check: ${(d.weak as string[]).join(", ")}`);
  if (typeof d.lead_status === "string") parts.push(`lead ${d.lead_status.replace("_", " ")}`);
  if (typeof d.retry_in_s === "number") parts.push(`next try in ${d.retry_in_s} s`);
  return parts.filter(Boolean).join(" · ");
}

export function LivePipeline({ noteId }: { noteId: string }) {
  const [note, setNote] = useState<NoteDetail | null>(null);
  const [run, setRun] = useState<RunStatus | null>(null);
  const [error, setError] = useState("");
  const [tick, setTick] = useState(0); // bumped after the dealer answers, to poll again at once

  const load = useCallback(async () => {
    try {
      const n = await getJson<NoteDetail>(`/api/notes/${noteId}`);
      setNote(n);
      setError("");
      if (!MOVING.includes(n.status)) {
        setRun(await getJson<RunStatus>(`/api/workflow/runs/${n.thread_id}`).catch(() => null));
      }
      return n;
    } catch (err) {
      setError(err instanceof Error ? err.message : "could not load the note");
      return null;
    }
  }, [noteId]);

  useEffect(() => {
    let alive = true;
    let timer: ReturnType<typeof setTimeout>;
    const loop = async () => {
      const n = await load();
      if (!alive) return;
      const fast = !n || MOVING.includes(n.status);
      timer = setTimeout(loop, fast ? 700 : 5000);
    };
    loop();
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [load, tick]);

  if (!note) {
    return error ? (
      <p role="alert" className="text-sm text-rose">{error}</p>
    ) : (
      <Loading label="Loading the note" lines={3} />
    );
  }

  const moving = MOVING.includes(note.status);
  const started = note.events[0] ? new Date(note.events[0].at).getTime() - (note.events[0].ms ?? 0) : null;
  const total = note.events.reduce((sum, e) => sum + (e.ms ?? 0), 0);
  const pending = run?.pending ?? null;

  return (
    <section className="@container space-y-5" data-testid="live-pipeline" data-status={note.status} aria-live="polite">
      <div className="glass glow-edge p-5 md:p-6">
        <header className="flex flex-wrap items-center justify-between gap-3">
          <div className="min-w-0">
            <p className="micro-label">LangGraph run · {note.thread_id}</p>
            <h2 className="mt-1 truncate font-display text-xl font-semibold">
              {note.filename ?? note.id} <span className="font-mono text-sm text-muted">{note.duration_s.toFixed(1)} s</span>
            </h2>
          </div>
          <Badge tone={STATUS_TONE[note.status]} pulse={moving}>
            {note.status.replace("_", " ")}
          </Badge>
        </header>

        <ol className="mt-6 grid grid-cols-4" aria-label="Workflow steps">
          {NODES.map((n, i) => {
            const { state, last } = nodeState(n.id, n.live, note);
            const Icon = n.icon;
            const next = NODES[i + 1] ? nodeState(NODES[i + 1].id, NODES[i + 1].live, note).state : "waiting";
            return (
              <li key={n.id} className="relative flex flex-col items-center text-center" data-node={n.id} data-state={state}>
                {i < NODES.length - 1 && (
                  <span
                    aria-hidden
                    className={`absolute top-6 left-[calc(50%+1.75rem)] h-px w-[calc(100%-3.5rem)] ${
                      next === "waiting" ? "bg-line-strong" : "bg-gradient-to-r from-mint/70 to-cyan/70"
                    } ${next === "running" ? "animate-pulse motion-reduce:animate-none" : ""}`}
                  />
                )}
                <span
                  className={`grid size-12 place-items-center rounded-full border bg-ink transition-all duration-500 ease-out-expo ${RING[state]}`}
                >
                  {state === "running" ? (
                    <Loader2 className="size-5 animate-spin motion-reduce:animate-none" />
                  ) : state === "error" ? (
                    <AlertTriangle className="size-5" />
                  ) : state === "paused" ? (
                    <PauseCircle className="size-5" />
                  ) : state === "ok" || state === "fallback" ? (
                    <Check className="size-5" />
                  ) : (
                    <Icon className="size-5" />
                  )}
                </span>
                <span className="mt-2 text-sm font-medium">{n.label}</span>
                <span className="font-mono text-[11px] text-muted">
                  {last?.ms != null ? seconds(last.ms) : state === "running" ? "working" : " "}
                </span>
                {state === "fallback" && <span className="font-mono text-[10px] text-amber">fallback</span>}
              </li>
            );
          })}
        </ol>

        <details className="mt-4 rounded-tile border border-line bg-white/[0.02] px-4 py-3" open={note.status === "failed"}>
          <summary className="flex cursor-pointer items-center gap-2 font-mono text-[11px] uppercase tracking-[0.18em] text-muted">
            <Timer className="size-3.5" /> Timeline · {note.events.length} steps · {seconds(total)} in models and checks
          </summary>
          <ul className="mt-3 space-y-2 text-sm" data-testid="timeline">
            {note.events.map((e, i) => (
              <li key={i} className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                <span className="w-14 shrink-0 font-mono text-[11px] text-muted">
                  {started ? `+${((new Date(e.at).getTime() - started) / 1000).toFixed(1)}s` : ""}
                </span>
                <span className="w-20 font-medium">{e.node}</span>
                <Badge tone={EVENT_TONE[e.status]} dot={false}>
                  {e.status}
                </Badge>
                <span className="font-mono text-[11px] text-muted">{seconds(e.ms)}</span>
                <span className="min-w-0 flex-1 break-words text-xs text-muted">{detailLine(e)}</span>
              </li>
            ))}
            {note.events.length === 0 && <li className="text-xs text-muted">Waiting for the worker to pick it up.</li>}
          </ul>
        </details>
        {note.error && (
          <p role="alert" className="mt-3 break-words text-sm text-rose">
            {note.error}
          </p>
        )}
      </div>

      {note.transcript || note.lead ? <LeadPanel note={note} /> : moving ? <Loading label="Listening to the note" lines={2} /> : null}

      {pending?.kind === "review_fields" && note.lead && (
        <ReviewForm
          threadId={note.thread_id}
          lead={note.lead}
          weak={(pending.payload.weak_fields as string[]) ?? []}
          onDone={() => setTick((t) => t + 1)}
        />
      )}
      {pending?.kind === "approve_draft" && run?.draft && (
        <DraftBox threadId={note.thread_id} draft={run.draft} onDone={() => setTick((t) => t + 1)} />
      )}
      {run?.stage === "approved" && run.draft && <DraftBox threadId={note.thread_id} draft={run.draft} approved />}
    </section>
  );
}
