import { ArrowLeft, Inbox } from "lucide-react";
import Link from "next/link";
import { IntakeWorkbench } from "@/components/IntakeWorkbench";
import { findSection } from "@/lib/sections";

// Lead Intake: week 3 brought the mic recorder, week 4 the whole voice path (store -> LangGraph
// -> transcript -> lead -> review). Paste a chat and the quick form land in week 5 with the tabs.
export default function IntakePage() {
  const section = findSection("intake");
  return (
    <div className="mx-auto max-w-7xl">
      <Link href="/" className="inline-flex items-center gap-1.5 text-sm text-muted transition hover:text-text">
        <ArrowLeft className="size-4" /> Overview
      </Link>
      <header className="animate-rise mt-6 flex items-center gap-4">
        <span className="grid size-12 shrink-0 place-items-center rounded-2xl border border-mint/40 bg-mint/10 text-mint shadow-glow-lg">
          <Inbox className="size-6" strokeWidth={1.6} />
        </span>
        <div>
          <h1 className="font-display text-3xl font-semibold tracking-tight md:text-4xl">Lead Intake</h1>
          <p className="mt-1 text-muted">{section?.blurb}</p>
        </div>
      </header>
      <section className="animate-rise mt-8" style={{ animationDelay: "80ms" }}>
        <IntakeWorkbench />
        <p className="mt-6 font-mono text-[11px] uppercase tracking-[0.18em] text-muted">
          Paste a group chat, quick form: week 5
        </p>
      </section>
    </div>
  );
}
