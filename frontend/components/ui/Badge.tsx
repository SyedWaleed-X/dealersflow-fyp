// Status pill. Tone carries meaning, so pick by state, not by taste:
// mint = ok / live, amber = waiting, rose = error, violet = later, cyan = info, neutral = none.
export type Tone = "mint" | "cyan" | "violet" | "amber" | "rose" | "neutral";

const TONES: Record<Tone, string> = {
  mint: "bg-mint/10 text-mint",
  cyan: "bg-cyan/10 text-cyan",
  violet: "bg-violet/10 text-violet",
  amber: "bg-amber/10 text-amber",
  rose: "bg-rose/10 text-rose",
  neutral: "bg-white/5 text-muted",
};

type BadgeProps = {
  tone?: Tone;
  dot?: boolean;
  pulse?: boolean; // only for something actually live right now
  className?: string;
  children: React.ReactNode;
};

export function Badge({ tone = "neutral", dot = true, pulse = false, className = "", children }: BadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-2 rounded-full px-3 py-1 font-mono text-[11px] ${TONES[tone]} ${className}`}
    >
      {dot && (
        <span className="relative flex size-1.5" aria-hidden>
          {pulse && (
            <span className="absolute inline-flex size-full animate-ping-slow rounded-full bg-current opacity-60" />
          )}
          <span className="relative inline-flex size-1.5 rounded-full bg-current" />
        </span>
      )}
      {children}
    </span>
  );
}
