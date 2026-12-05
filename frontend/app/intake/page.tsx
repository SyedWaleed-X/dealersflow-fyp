import { ArrowLeft, Inbox } from "lucide-react";
import Link from "next/link";
import { VoiceRecorder } from "@/components/VoiceRecorder";
import { findSection } from "@/lib/sections";

// First working piece of Lead Intake (week 3): the mic recorder. The other intake ways
// (drop a WhatsApp file, paste a chat, quick form) land in week 5 with the tabs.
export default function IntakePage() {
  const section = findSection("intake");
  return (
    <div className="mx-auto max-w-3xl">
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
        <VoiceRecorder />
        <p className="mt-4 font-mono text-[11px] uppercase tracking-[0.18em] text-muted">
          Drop a WhatsApp file, paste a chat, quick form: week 5
        </p>
      </section>
    </div>
  );
}
