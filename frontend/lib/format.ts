// How a Lahore dealer says numbers: 3 crore, 1.5 lakh, 75 hazar (not 30,000,000).
// Used on every price in the UI; the exact rupee value stays in a title tooltip.

const UNITS: [number, string][] = [
  [10_000_000, "crore"],
  [100_000, "lakh"],
  [1_000, "hazar"],
];

export function pkr(value: number | null | undefined): string {
  if (value == null) return "-";
  for (const [size, name] of UNITS) {
    if (value >= size) {
      const n = value / size;
      return `${Number.isInteger(n) ? n : Number(n.toFixed(2))} ${name}`;
    }
  }
  return `Rs ${value.toLocaleString("en-PK")}`;
}

export function marla(value: number | null | undefined): string {
  if (value == null) return "-";
  if (value >= 20 && value % 20 === 0) return `${value / 20} kanal`;
  return `${Number(value.toFixed(2))} marla`;
}

export function seconds(ms: number | null | undefined): string {
  if (ms == null) return "";
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;
}

export function ago(iso: string, now = Date.now()): string {
  const s = Math.max(0, Math.round((now - new Date(iso).getTime()) / 1000));
  if (s < 60) return `${s}s ago`;
  if (s < 3600) return `${Math.round(s / 60)}m ago`;
  if (s < 86400) return `${Math.round(s / 3600)}h ago`;
  return `${Math.round(s / 86400)}d ago`;
}
