import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";
import { CURRENT_WEEK, findSection, SECTIONS, TOTAL_WEEKS } from "@/lib/sections";

export const dynamicParams = false; // unknown slugs are a real 404, not an empty page

export function generateStaticParams() {
  return SECTIONS.map((s) => ({ section: s.slug }));
}

export default async function SectionPage({ params }: { params: Promise<{ section: string }> }) {
  const section = findSection((await params).section);
  if (!section) notFound();
  const Icon = section.icon;
  const weeksAway = section.week - CURRENT_WEEK;

  return (
    <div className="mx-auto max-w-3xl">
      <Link href="/" className="inline-flex items-center gap-1.5 text-sm text-muted transition hover:text-text">
        <ArrowLeft className="size-4" /> Overview
      </Link>

      <section className="glass glow-edge animate-rise mt-6 overflow-hidden p-6 md:p-10">
        <span className="grid size-16 place-items-center rounded-2xl border border-mint/40 bg-mint/10 text-mint shadow-glow-lg">
          <Icon className="size-8" strokeWidth={1.6} />
        </span>
        <h1 className="mt-6 font-display text-4xl font-semibold tracking-tight md:text-5xl">
          {section.label}
        </h1>
        <p className="mt-3 max-w-xl text-lg leading-relaxed text-muted">{section.blurb}</p>

        <div className="mt-8">
          <div className="flex justify-between font-mono text-[11px] text-muted">
            <span>now · week {CURRENT_WEEK}</span>
            <span className="text-violet">
              lands week {section.week} · {weeksAway} weeks away
            </span>
          </div>
          <div className="relative mt-2 h-2 overflow-hidden rounded-full bg-white/[0.06]">
            <div
              className="absolute inset-y-0 left-0 rounded-full bg-gradient-to-r from-mint to-cyan"
              style={{ width: `${(CURRENT_WEEK / TOTAL_WEEKS) * 100}%` }}
            />
            <div
              className="absolute inset-y-0 w-1 rounded-full bg-violet shadow-glow-violet"
              style={{ left: `${(section.week / TOTAL_WEEKS) * 100}%` }}
            />
          </div>
        </div>
      </section>
    </div>
  );
}
