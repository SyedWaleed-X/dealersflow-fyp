"use client";

// Row counts of the listing tables, from the live database check (/api/system/database).
import { Badge } from "@/components/ui/Badge";
import { useSystem } from "@/components/SystemProvider";

export function InventoryCounts() {
  const { db } = useSystem();
  if (!db) return <Badge tone="neutral">checking database</Badge>;
  if (!db.reachable) return <Badge tone="rose">database offline</Badge>;
  return (
    <div className="flex flex-wrap gap-2" data-testid="inventory-counts">
      <Badge tone="cyan">{db.rows.inventory ?? 0} dealer listings</Badge>
      <Badge tone="violet">{db.rows.market_listings ?? 0} market listings</Badge>
    </div>
  );
}
