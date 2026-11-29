import { ArrowDown, Mic, Play } from "lucide-react";

// An illustration of the pipeline, clearly labelled as an example. No real lead data here.
const BARS = [6, 10, 16, 22, 14, 26, 30, 18, 12, 24, 32, 20, 9, 15, 28, 22, 13, 8, 19, 25, 11, 6, 14, 21, 9, 5];

const FIELDS = [
  { k: "intent", v: "BUY" },
  { k: "type", v: "Plot" },
  { k: "city", v: "Lahore" },
  { k: "society", v: "DHA Phase 6" },
  { k: "area", v: "1 kanal → 20 marla" },
  { k: "budget", v: "5.5 crore → PKR 55,000,000" },
];

export default function HeroDemo() {
  return (
    <div className="glass glow-edge animate-rise p-5 md:p-6 [animation-delay:200ms]">
      <p className="font-mono text-[10.5px] tracking-[0.2em] text-muted uppercase">
        Example · voice note → lead
      </p>

      <div className="mt-4 flex items-center gap-3 rounded-2xl border border-line bg-white/[0.035] p-3">
        <span className="grid size-10 shrink-0 place-items-center rounded-full bg-mint text-ink">
          <Play className="size-4 translate-x-px fill-current" />
        </span>
        <div className="flex h-9 flex-1 items-center gap-[3px] overflow-hidden" aria-hidden>
          {BARS.map((h, i) => (
            <span
              key={i}
              className="wave-bar w-[3px] shrink-0 rounded-full bg-mint/80"
              style={{ height: `${h}px`, animationDelay: `${(i % 7) * 0.11}s` }}
            />
          ))}
        </div>
        <span className="flex items-center gap-1 font-mono text-[11px] text-muted">
          <Mic className="size-3" /> 0:07
        </span>
      </div>

      <p className="mt-4 rounded-xl border border-line bg-ink/40 px-4 py-3 font-mono text-[13px] leading-relaxed text-text/90">
        “DHA phase 6 mein ek kanal plot chahiye, budget saadhe paanch crore.”
      </p>

      <div className="my-3 flex items-center gap-2 font-mono text-[10.5px] tracking-[0.18em] text-mint uppercase">
        <ArrowDown className="size-3.5" /> extracted + converted
      </div>

      <dl className="grid grid-cols-2 gap-2">
        {FIELDS.map((f, i) => (
          <div
            key={f.k}
            className={`animate-rise rounded-xl border border-line bg-white/[0.03] px-3 py-2 ${
              f.k === "budget" || f.k === "area" ? "col-span-2 sm:col-span-1" : ""
            }`}
            style={{ animationDelay: `${450 + i * 90}ms` }}
          >
            <dt className="font-mono text-[10px] tracking-wider text-muted uppercase">{f.k}</dt>
            <dd className="mt-0.5 truncate text-[13.5px] font-medium" title={f.v}>
              {f.v}
            </dd>
          </div>
        ))}
      </dl>
    </div>
  );
}
