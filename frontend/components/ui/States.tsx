// Honest states: a skeleton while loading, an empty/offline panel that says what to do next.
// Never fake numbers to look alive.
type IconType = React.ComponentType<{ className?: string }>;

export function Skeleton({ className = "" }: { className?: string }) {
  return <div className={`skeleton ${className}`} aria-hidden />;
}

/** Skeleton lines plus a screen-reader message, for a whole loading block. */
export function Loading({ label, lines = 2 }: { label: string; lines?: number }) {
  return (
    <div role="status" className="space-y-2">
      {Array.from({ length: lines }, (_, i) => (
        <Skeleton key={i} className={i === 0 ? "h-9 w-2/3" : "h-4 w-full"} />
      ))}
      <p className="font-mono text-[11px] text-muted">{label}</p>
    </div>
  );
}

type EmptyProps = {
  icon: IconType;
  title: string;
  children: React.ReactNode; // what the user should do next
  action?: React.ReactNode;
  tone?: "neutral" | "error";
};

export function EmptyState({ icon: Icon, title, children, action, tone = "neutral" }: EmptyProps) {
  const ring = tone === "error" ? "border-rose/30 bg-rose/10 text-rose" : "border-line bg-white/[0.04] text-muted";
  return (
    <div className="flex flex-col items-start gap-3 rounded-card border border-dashed border-line-strong p-5">
      <span className={`grid size-10 place-items-center rounded-tile border ${ring}`}>
        <Icon className="size-5" />
      </span>
      <div>
        <p className="font-display text-lg font-semibold">{title}</p>
        <p className="mt-1 text-sm text-muted">{children}</p>
      </div>
      {action}
    </div>
  );
}
