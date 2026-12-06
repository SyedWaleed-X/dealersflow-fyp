"use client";

// The dealer's half of the `review` pause: the fields the workflow was unsure about come first
// and are marked; Save resumes the LangGraph run (POST /api/workflow/runs/{id}/resume), which
// stores the lead as confirmed and drafts the reply. Prices are typed the way dealers say them
// ("3 crore", "75 hazar") or as digits.
import { ShieldCheck } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { type Lead, send } from "@/lib/api";

const INTENTS = ["buy", "sell", "rent", "rent_out"];
const TYPES = ["house", "plot", "flat", "commercial"];
const WORDS: Record<string, number> = { crore: 1e7, cr: 1e7, lakh: 1e5, lac: 1e5, hazar: 1e3, k: 1e3 };

/** "3 crore" -> 30000000, "1.5 lakh" -> 150000, "75,000" -> 75000; null if it isn't a number. */
export function parsePrice(raw: string): number | null {
  const m = raw.trim().toLowerCase().replace(/,/g, "").match(/^(\d+(?:\.\d+)?)\s*([a-z]*)$/);
  if (!m) return null;
  const unit = m[2] ? WORDS[m[2]] : 1;
  return unit ? Math.round(Number(m[1]) * unit) : null;
}

type Props = { threadId: string; lead: Lead; weak: string[]; onDone: () => void };

export function ReviewForm({ threadId, lead, weak, onDone }: Props) {
  const [v, setV] = useState({
    intent: lead.intent ?? "",
    property_type: lead.property_type ?? "",
    society: lead.society ?? "",
    phase: lead.phase ?? "",
    city: lead.city ?? "Lahore",
    area_marla: lead.area_marla?.toString() ?? "",
    price: lead.price_pkr?.toString() ?? "",
    phone: lead.phone ?? "",
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const set = (k: keyof typeof v) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setV({ ...v, [k]: e.target.value });

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const price = v.price ? parsePrice(v.price) : null;
    if (v.price && price == null) return setError("Price: write it like 3 crore, 75 hazar or 150000");
    setBusy(true);
    setError("");
    try {
      await send(`/api/workflow/runs/${threadId}/resume`, {
        lead: {
          intent: v.intent || null,
          property_type: v.property_type || null,
          society: v.society || null,
          phase: v.phase || null,
          city: v.city || null,
          area_marla: v.area_marla ? Number(v.area_marla) : null,
          price_pkr: price,
          phone: v.phone || null,
        },
      });
      onDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : "could not save");
    } finally {
      setBusy(false);
    }
  };

  const field = (key: string, label: string, input: React.ReactNode) => (
    <label className="block">
      <span className={`font-mono text-[10px] uppercase tracking-[0.16em] ${weak.includes(key) ? "text-amber" : "text-muted"}`}>
        {label}
        {weak.includes(key) && " · check"}
      </span>
      {input}
    </label>
  );
  const box =
    "mt-1 min-h-10 w-full rounded-tile border border-line-strong bg-white/[0.04] px-3 text-sm text-text focus:border-mint/60";

  return (
    <Card icon={ShieldCheck} title="Your check" data-testid="review-form">
      <p className="mb-4 text-sm text-muted">
        The workflow paused here. Fix anything marked, add the client&apos;s number, then save: the lead is stored as
        confirmed and a reply is drafted. Nothing is sent.
      </p>
      <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {field(
          "intent",
          "Intent",
          <select className={box} value={v.intent} onChange={set("intent")}>
            <option value="">-</option>
            {INTENTS.map((i) => (
              <option key={i} value={i}>
                {i.replace("_", " ")}
              </option>
            ))}
          </select>,
        )}
        {field(
          "property_type",
          "Type",
          <select className={box} value={v.property_type} onChange={set("property_type")}>
            <option value="">-</option>
            {TYPES.map((t) => (
              <option key={t}>{t}</option>
            ))}
          </select>,
        )}
        {field("society", "Society", <input className={box} value={v.society} onChange={set("society")} />)}
        {field("phase", "Phase / block", <input className={box} value={v.phase} onChange={set("phase")} />)}
        {field(
          "area_marla",
          "Size (marla)",
          <input className={box} inputMode="decimal" value={v.area_marla} onChange={set("area_marla")} />,
        )}
        {field(
          "price_pkr",
          "Price / budget",
          <input className={box} placeholder="3 crore" value={v.price} onChange={set("price")} />,
        )}
        {field("city", "City", <input className={box} value={v.city} onChange={set("city")} />)}
        {field(
          "phone",
          "Client phone",
          <input className={box} inputMode="tel" placeholder="0300 1234567" value={v.phone} onChange={set("phone")} />,
        )}
        <div className="flex items-center gap-3 sm:col-span-2 lg:col-span-4">
          <Button type="submit" disabled={busy}>
            {busy ? "Saving…" : "Save and draft reply"}
          </Button>
          {error && (
            <p role="alert" className="text-sm text-rose">
              {error}
            </p>
          )}
        </div>
      </form>
    </Card>
  );
}
