"use client";

// Every lead in PostgreSQL (GET /api/leads), filterable by status. A row opens its voice note.
// Counts in the tabs come from GET /api/notes/stats, so they are the database's numbers.
import { Database } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Badge, type Tone } from "@/components/ui/Badge";
import { EmptyState, Loading } from "@/components/ui/States";
import { API_URL, getJson, type Lead, type LeadStatus } from "@/lib/api";
import { ago, marla, pkr } from "@/lib/format";

const TABS: { id: LeadStatus | "all"; label: string }[] = [
  { id: "all", label: "All" },
  { id: "needs_review", label: "To check" },
  { id: "confirmed", label: "Confirmed" },
  { id: "filed", label: "Other messages" },
];

const TONE: Record<LeadStatus, Tone> = { needs_review: "amber", confirmed: "mint", filed: "neutral" };

function minConfidence(l: Lead): number | null {
  const v = Object.values(l.confidence);
  return v.length ? Math.min(...v) : null;
}

export function LeadsTable() {
  const [tab, setTab] = useState<LeadStatus | "all">("all");
  const [leads, setLeads] = useState<Lead[] | null>(null);
  const [stats, setStats] = useState<Record<string, number>>({});
  const [error, setError] = useState("");

  useEffect(() => {
    if (!API_URL) return;
    let alive = true;
    const q = tab === "all" ? "" : `?status=${tab}`;
    const load = () =>
      Promise.all([getJson<Lead[]>(`/api/leads${q}`), getJson<Record<string, number>>("/api/notes/stats")])
        .then(([l, s]) => alive && (setLeads(l), setStats(s), setError("")))
        .catch((e) => alive && setError(e instanceof Error ? e.message : "offline"));
    load();
    const t = setInterval(load, 5000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, [tab]);

  const count = (id: string) =>
    id === "all"
      ? Object.entries(stats).filter(([k]) => k.startsWith("leads_")).reduce((s, [, n]) => s + n, 0)
      : (stats[`leads_${id}`] ?? 0);

  return (
    <div className="glass glow-edge p-4 md:p-6" data-testid="leads-table">
      <div className="overflow-x-auto">
        <div className="flex w-max gap-2" role="tablist" aria-label="Lead status">
          {TABS.map((t) => (
            <button
              key={t.id}
              role="tab"
              type="button"
              aria-selected={tab === t.id}
              onClick={() => setTab(t.id)}
              className={`min-h-10 rounded-full px-4 text-sm transition ${
                tab === t.id ? "bg-white/[0.1] text-text" : "text-muted hover:text-text"
              }`}
            >
              {t.label} <span className="font-mono text-[11px] text-muted">{count(t.id)}</span>
            </button>
          ))}
        </div>
      </div>

      <div className="mt-4">
        {!API_URL ? (
          <EmptyState icon={Database} title="No API">Start the app with RUN_ME to see the database.</EmptyState>
        ) : error && !leads ? (
          <EmptyState icon={Database} title="Can't reach the database" tone="error">
            {error}
          </EmptyState>
        ) : !leads ? (
          <Loading label="Reading leads from PostgreSQL" lines={4} />
        ) : !leads.length ? (
          <EmptyState icon={Database} title="Nothing here yet">
            Send a voice note from <Link href="/intake" className="underline">Lead Intake</Link>: it lands here once read.
          </EmptyState>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-left text-sm">
              <thead className="font-mono text-[10px] uppercase tracking-[0.16em] text-muted">
                <tr className="border-b border-line">
                  <th className="py-2 pr-3 font-normal">Lead</th>
                  <th className="py-2 pr-3 font-normal">Where</th>
                  <th className="py-2 pr-3 font-normal">Size</th>
                  <th className="py-2 pr-3 font-normal">Price</th>
                  <th className="py-2 pr-3 font-normal">Lowest conf.</th>
                  <th className="py-2 pr-3 font-normal">Status</th>
                  <th className="py-2 font-normal">When</th>
                </tr>
              </thead>
              <tbody>
                {leads.map((l) => {
                  const low = minConfidence(l);
                  return (
                    <tr key={l.id} className="border-b border-line/60 transition hover:bg-white/[0.03]">
                      <td className="max-w-[18rem] py-3 pr-3">
                        <Link href={`/notes/${l.note_id}`} className="block truncate font-medium hover:text-mint">
                          {l.summary ?? `${l.intent ?? ""} ${l.property_type ?? l.message_type}`}
                        </Link>
                        <span className="font-mono text-[11px] text-muted">
                          #{l.id} · {l.intent?.replace("_", " ") ?? l.message_type.replace("_", " ")}
                        </span>
                      </td>
                      <td className="py-3 pr-3">
                        {[l.society, l.phase].filter(Boolean).join(" ") || "-"}
                      </td>
                      <td className="py-3 pr-3 font-mono">{marla(l.area_marla)}</td>
                      <td className="py-3 pr-3 font-mono" title={l.price_pkr?.toLocaleString("en-PK")}>
                        {pkr(l.price_pkr)}
                      </td>
                      <td className={`py-3 pr-3 font-mono ${low != null && low < 0.75 ? "text-amber" : "text-muted"}`}>
                        {low == null ? "-" : `${Math.round(low * 100)}%`}
                      </td>
                      <td className="py-3 pr-3">
                        <Badge tone={TONE[l.status]}>{l.status.replace("_", " ")}</Badge>
                      </td>
                      <td className="py-3 font-mono text-[11px] text-muted">{ago(l.created_at)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
