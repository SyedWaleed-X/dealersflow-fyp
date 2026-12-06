// What the pipeline read from one note: the Roman-Urdu transcript with the exact words each
// field came from highlighted, and the fields with their confidence and the reason for it.
// Confidence is ours (backend/extract/lead.py checks), never the model's own guess.
import { AudioLines, ScanText } from "lucide-react";
import { Badge, type Tone } from "@/components/ui/Badge";
import { Card } from "@/components/ui/Card";
import type { Lead, NoteDetail } from "@/lib/api";
import { marla, pkr, seconds } from "@/lib/format";

const FIELDS: { key: keyof Lead; label: string; show: (l: Lead) => string }[] = [
  { key: "intent", label: "Intent", show: (l) => l.intent?.replace("_", " ") ?? "-" },
  { key: "property_type", label: "Type", show: (l) => l.property_type ?? "-" },
  { key: "society", label: "Society", show: (l) => l.society ?? "-" },
  { key: "phase", label: "Phase / block", show: (l) => l.phase ?? "-" },
  { key: "area_marla", label: "Size", show: (l) => marla(l.area_marla) },
  { key: "price_pkr", label: "Price / budget", show: (l) => pkr(l.price_pkr) },
  { key: "city", label: "City", show: (l) => l.city ?? "-" },
  { key: "phone", label: "Client phone", show: (l) => l.phone ?? "-" },
];

const MESSAGE: Record<string, { label: string; tone: Tone }> = {
  lead: { label: "Lead", tone: "mint" },
  price_query: { label: "Price question", tone: "cyan" },
  negotiation: { label: "Negotiation", tone: "violet" },
  visit: { label: "Site visit", tone: "cyan" },
  other: { label: "Other", tone: "neutral" },
};

function barTone(c: number | undefined): string {
  if (c == null) return "bg-white/10";
  return c >= 0.75 ? "bg-mint" : c >= 0.5 ? "bg-amber" : "bg-rose";
}

/** Split `text` into plain and highlighted pieces for each evidence quote (case-insensitive). */
export function highlight(text: string, quotes: { field: string; quote: string }[]) {
  const marks: { start: number; end: number; field: string }[] = [];
  const lower = text.toLowerCase();
  for (const q of quotes) {
    const needle = q.quote.trim().toLowerCase();
    if (needle.length < 2) continue;
    const at = lower.indexOf(needle);
    if (at >= 0 && !marks.some((m) => at < m.end && at + needle.length > m.start)) {
      marks.push({ start: at, end: at + needle.length, field: q.field });
    }
  }
  marks.sort((a, b) => a.start - b.start);
  const out: { text: string; field?: string }[] = [];
  let pos = 0;
  for (const m of marks) {
    if (m.start > pos) out.push({ text: text.slice(pos, m.start) });
    out.push({ text: text.slice(m.start, m.end), field: m.field });
    pos = m.end;
  }
  if (pos < text.length) out.push({ text: text.slice(pos) });
  return out;
}

export function LeadPanel({ note }: { note: NoteDetail }) {
  const { transcript: t, lead } = note;
  const roman = t?.roman_text || t?.text || "";
  const pieces = highlight(roman, lead?.evidence ?? []);
  const kind = MESSAGE[lead?.message_type ?? ""] ?? null;

  return (
    <div className="grid gap-5 @3xl:grid-cols-5">
      <Card
        icon={AudioLines}
        title="Transcript"
        className="@3xl:col-span-2"
        right={t ? <Badge tone={t.provider === "gemini" ? "violet" : "cyan"} dot={false}>{t.provider}</Badge> : null}
      >
        {t ? (
          <>
            <p className="text-lg leading-relaxed" data-testid="transcript">
              {pieces.map((p, i) =>
                p.field ? (
                  <mark
                    key={i}
                    title={p.field.replace("_", " ")}
                    className="rounded bg-mint/15 px-0.5 text-text underline decoration-mint/60 underline-offset-4"
                  >
                    {p.text}
                  </mark>
                ) : (
                  <span key={i}>{p.text}</span>
                ),
              )}
            </p>
            {t.roman_text && t.roman_text !== t.text && (
              <p className="mt-3 text-sm text-muted" lang="ur">
                Heard as: {t.text}
              </p>
            )}
            <p className="mt-4 font-mono text-[11px] text-muted">
              {t.model} · {t.device} · {seconds(t.decode_ms)}
            </p>
          </>
        ) : (
          <p className="text-sm text-muted">Not transcribed yet.</p>
        )}
      </Card>

      <Card
        icon={ScanText}
        title="Extracted lead"
        className="@3xl:col-span-3"
        right={kind ? <Badge tone={kind.tone}>{kind.label}</Badge> : null}
      >
        {lead ? (
          <>
            {lead.summary && <p className="font-display text-lg font-semibold" data-testid="lead-summary">{lead.summary}</p>}
            <dl className="mt-4 grid grid-cols-2 gap-3 @xl:grid-cols-4">
              {FIELDS.map((f) => {
                const c = lead.confidence[f.key as string];
                const why = lead.checks[f.key as string];
                return (
                  <div key={f.key} className="rounded-tile border border-line bg-white/[0.03] px-3 py-2" title={why}>
                    <dt className="font-mono text-[10px] uppercase tracking-[0.16em] text-muted">{f.label}</dt>
                    <dd className="mt-1 truncate font-medium">{f.show(lead)}</dd>
                    <div className="mt-2 h-1 rounded-full bg-white/5" aria-hidden>
                      <div className={`h-1 rounded-full ${barTone(c)}`} style={{ width: `${Math.round((c ?? 0) * 100)}%` }} />
                    </div>
                    <span className="sr-only">confidence {c == null ? "none" : `${Math.round(c * 100)}%`}</span>
                  </div>
                );
              })}
            </dl>
            {lead.features.length > 0 && (
              <div className="mt-4 flex flex-wrap gap-2">
                {lead.features.map((f) => (
                  <Badge key={f} tone="neutral" dot={false}>
                    {f}
                  </Badge>
                ))}
              </div>
            )}
            {Object.values(lead.checks).some((w) => w.startsWith("corrected")) && (
              <p className="mt-3 text-xs text-amber">
                {Object.values(lead.checks).filter((w) => w.startsWith("corrected")).join(" · ")}
              </p>
            )}
            <p className="mt-4 font-mono text-[11px] text-muted">
              read by {lead.extractor} · lead #{lead.id} · {lead.status.replace("_", " ")}
            </p>
          </>
        ) : (
          <p className="text-sm text-muted">Reading the fields…</p>
        )}
      </Card>
    </div>
  );
}
