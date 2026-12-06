"use client";

// Recent voice notes straight from PostgreSQL (GET /api/notes), refreshed every few seconds.
// Picking one shows its live run. Empty and offline states say what to do next.
import { Inbox } from "lucide-react";
import { useEffect, useState } from "react";
import { STATUS_TONE } from "@/components/LivePipeline";
import { Badge } from "@/components/ui/Badge";
import { EmptyState, Loading } from "@/components/ui/States";
import { API_URL, getJson, type NoteSummary } from "@/lib/api";
import { ago } from "@/lib/format";

type Props = { selected: string | null; onSelect: (id: string) => void; refresh: number };

export function NotesFeed({ selected, onSelect, refresh }: Props) {
  const [notes, setNotes] = useState<NoteSummary[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!API_URL) return;
    let alive = true;
    const load = () =>
      getJson<NoteSummary[]>("/api/notes?limit=30")
        .then((n) => alive && (setNotes(n), setError("")))
        .catch((e) => alive && setError(e instanceof Error ? e.message : "offline"));
    load();
    const t = setInterval(load, 3000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, [refresh]);

  if (!API_URL) {
    return <EmptyState icon={Inbox} title="No API">Start the app with RUN_ME to see stored notes.</EmptyState>;
  }
  if (error && !notes) {
    return (
      <EmptyState icon={Inbox} title="Can't reach the notes" tone="error">
        {error}
      </EmptyState>
    );
  }
  if (!notes) return <Loading label="Loading recent notes" />;
  if (!notes.length) {
    return (
      <EmptyState icon={Inbox} title="No voice notes yet">
        Record one above or drop a WhatsApp voice note. It is stored, transcribed and read into a lead.
      </EmptyState>
    );
  }
  return (
    <ul className="divide-y divide-line" data-testid="notes-feed">
      {notes.map((n) => (
        <li key={n.id}>
          <button
            type="button"
            onClick={() => onSelect(n.id)}
            aria-current={selected === n.id}
            className={`flex min-h-12 w-full items-center gap-3 px-2 py-3 text-left transition hover:bg-white/[0.03] ${
              selected === n.id ? "bg-white/[0.05]" : ""
            }`}
          >
            <Badge tone={STATUS_TONE[n.status]} pulse={["queued", "transcribing", "extracting"].includes(n.status)}>
              {n.status.replace("_", " ")}
            </Badge>
            <span className="min-w-0 flex-1">
              <span className="block truncate text-sm">{n.summary ?? n.filename ?? n.id}</span>
              <span className="font-mono text-[11px] text-muted">
                {n.source} · {n.duration_s.toFixed(1)} s · {ago(n.received_at)}
              </span>
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}
