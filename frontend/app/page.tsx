import { ArrowRight, Cpu, ShieldCheck, Sparkles } from "lucide-react";
import { GlField } from "@/components/GlField";
import HeroDemo from "@/components/HeroDemo";
import PipelineFlow from "@/components/PipelineFlow";
import SystemCards from "@/components/SystemCards";
import { ButtonLink } from "@/components/ui/Button";
import { CURRENT_WEEK, TOTAL_WEEKS } from "@/lib/sections";

const POINTS = [
  { icon: Sparkles, text: "Roman-Urdu voice notes, chats and forms" },
  { icon: ShieldCheck, text: "Dealer approves every message" },
  { icon: Cpu, text: "Runs on your GPU or in the cloud" },
];

export default function Overview() {
  return (
    <div className="space-y-10 md:space-y-14">
      <section className="grid items-center gap-8 lg:grid-cols-[1.15fr_1fr] lg:gap-12">
        <div className="animate-rise">
          <p className="inline-flex items-center gap-2 rounded-full border border-mint/25 bg-mint/[0.07] px-3 py-1.5 font-mono text-[10.5px] tracking-[0.2em] text-mint uppercase">
            <span className="size-1.5 animate-pulse rounded-full bg-mint" />
            Lahore · build {String(CURRENT_WEEK).padStart(2, "0")} of {TOTAL_WEEKS}
          </p>
          <h1 className="mt-5 font-display text-[2.6rem] leading-[1.02] font-semibold tracking-[-0.03em] sm:text-6xl lg:text-display">
            Every voice note,
            <br />
            <span className="text-aurora">a closed deal.</span>
          </h1>
          <p className="mt-5 max-w-xl text-base leading-relaxed text-muted md:text-lg">
            Dealers run on WhatsApp voice notes and group chats. DealersFlow turns them into clean
            leads, prices them against the Lahore market, finds the match and drafts the reply.
          </p>
          <ul className="mt-6 flex flex-col gap-2.5 sm:flex-row sm:flex-wrap sm:gap-x-5">
            {POINTS.map(({ icon: Icon, text }) => (
              <li key={text} className="flex items-center gap-2 text-sm text-text/85">
                <Icon className="size-4 text-mint" /> {text}
              </li>
            ))}
          </ul>
          <div className="mt-8 flex flex-wrap gap-3">
            <ButtonLink href="/intake" size="lg">
              Open Lead Intake
              <ArrowRight className="size-4 transition group-hover:translate-x-0.5" />
            </ButtonLink>
            <ButtonLink href="#system" variant="ghost" size="lg">
              System status
            </ButtonLink>
          </div>
        </div>
        <div className="relative isolate">
          <GlField className="absolute inset-0 -z-10 size-full" />
          <HeroDemo />
        </div>
      </section>

      <SystemCards />
      <PipelineFlow />
    </div>
  );
}
