import { ArrowLeft, Database } from "lucide-react";
import Link from "next/link";
import { LeadsTable } from "@/components/LeadsTable";
import { findSection } from "@/lib/sections";

// The database view (week 4): every lead the voice pipeline stored, with its status.
export default function LeadsPage() {
  const section = findSection("leads");
  return (
    <div className="mx-auto max-w-7xl">
      <Link href="/" className="inline-flex items-center gap-1.5 text-sm text-muted transition hover:text-text">
        <ArrowLeft className="size-4" /> Overview
      </Link>
      <header className="animate-rise mt-6 flex items-center gap-4">
        <span className="grid size-12 shrink-0 place-items-center rounded-2xl border border-cyan/40 bg-cyan/10 text-cyan">
          <Database className="size-6" strokeWidth={1.6} />
        </span>
        <div>
          <h1 className="font-display text-3xl font-semibold tracking-tight md:text-4xl">Leads</h1>
          <p className="mt-1 text-muted">{section?.blurb}</p>
        </div>
      </header>
      <section className="animate-rise mt-8" style={{ animationDelay: "80ms" }}>
        <LeadsTable />
      </section>
    </div>
  );
}
