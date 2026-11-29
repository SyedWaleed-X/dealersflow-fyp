import { PIPELINE } from "@/lib/sections";

export default function PipelineFlow() {
  return (
    <section aria-labelledby="pipeline" className="glass animate-rise p-5 md:p-8 [animation-delay:300ms]">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 id="pipeline" className="font-display text-2xl font-semibold tracking-tight">
            The pipeline
          </h2>
          <p className="mt-1 text-sm text-muted">
            Seven stages from a voice note to a draft the dealer sends by hand.
          </p>
        </div>
        <span className="flex items-center gap-2 font-mono text-[11px] text-muted">
          <span className="size-2 rounded-full bg-mint shadow-glow-sm" />
          groundwork running since week 1
        </span>
      </div>

      <ol className="relative mt-8 grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-7 lg:gap-2">
        {/* the moving light that runs along the stages on wide screens */}
        <span
          aria-hidden
          className="flow-line absolute top-7 right-[7%] left-[7%] hidden h-px bg-white/10 lg:block"
        />
        {PIPELINE.map(({ step, week, icon: Icon, groundwork }, i) => (
          <li key={step} className="relative flex flex-col items-center text-center">
            <span
              className={`relative z-10 grid size-14 place-items-center rounded-2xl border backdrop-blur ${
                groundwork
                  ? "border-mint/50 bg-mint/15 text-mint shadow-glow-lg"
                  : "border-line bg-ink/70 text-text/80"
              }`}
            >
              <Icon className="size-6" strokeWidth={1.7} />
            </span>
            <span className="mt-3 font-mono text-[10px] text-muted">
              {String(i + 1).padStart(2, "0")} · wk {week}
            </span>
            <span className="mt-0.5 font-medium">{step}</span>
            {groundwork && (
              <span className="mt-1 rounded-full bg-mint/10 px-2 py-0.5 font-mono text-[10px] text-mint">
                {groundwork}
              </span>
            )}
          </li>
        ))}
      </ol>
    </section>
  );
}
