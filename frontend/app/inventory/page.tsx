import { ArrowLeft, Building2 } from "lucide-react";
import Link from "next/link";
import { InventoryCounts } from "@/components/InventoryCounts";
import { Skeleton } from "@/components/ui/States";
import { findSection } from "@/lib/sections";

// Inventory skeleton (PLAN W4): the layout the listing cards will fill. The cards are
// skeletons on purpose, labelled as such; the only numbers shown are the database's own row
// counts. Real cards (price, 80% range, deal flag) land in week 6 (card) and week 12 (price).
export default function InventoryPage() {
  const section = findSection("inventory");
  return (
    <div className="mx-auto max-w-7xl">
      <Link href="/" className="inline-flex items-center gap-1.5 text-sm text-muted transition hover:text-text">
        <ArrowLeft className="size-4" /> Overview
      </Link>
      <header className="animate-rise mt-6 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <span className="grid size-12 shrink-0 place-items-center rounded-2xl border border-mint/40 bg-mint/10 text-mint">
            <Building2 className="size-6" strokeWidth={1.6} />
          </span>
          <div>
            <h1 className="font-display text-3xl font-semibold tracking-tight md:text-4xl">Inventory</h1>
            <p className="mt-1 text-muted">{section?.blurb}</p>
          </div>
        </div>
        <InventoryCounts />
      </header>
      <section className="mt-8" aria-label="Listing cards (layout preview)">
        <p className="micro-label mb-3">Layout preview · cards fill in week 6</p>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3" data-testid="inventory-skeleton">
          {Array.from({ length: 6 }, (_, i) => (
            <article
              key={i}
              className="glass animate-rise space-y-3 p-5"
              style={{ animationDelay: `${i * 60}ms` }}
              aria-hidden
            >
              <Skeleton className="h-32 w-full" />
              <Skeleton className="h-5 w-2/3" />
              <div className="flex gap-2">
                <Skeleton className="h-4 w-16" />
                <Skeleton className="h-4 w-20" />
              </div>
              <Skeleton className="h-8 w-1/2" />
            </article>
          ))}
        </div>
      </section>
    </div>
  );
}
