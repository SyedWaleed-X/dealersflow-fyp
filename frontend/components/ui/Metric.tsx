import { Tile } from "@/components/ui/Card";

// A number with its label. Numbers, ids and prices are always JetBrains Mono.
type MetricProps = {
  label: string;
  value: string | number;
  unit?: string;
  upper?: boolean;
  big?: boolean; // the one headline number of a card
};

export function Metric({ label, value, unit, upper, big }: MetricProps) {
  return (
    <Tile>
      <p className="micro-label">{label}</p>
      <p
        className={`mt-1 font-mono font-semibold ${big ? "text-4xl tracking-tight text-mint drop-shadow-glow" : "text-xl"} ${upper ? "uppercase" : ""}`}
      >
        {value}
        {unit && <span className="ml-1 text-xs font-normal text-muted">{unit}</span>}
      </p>
    </Tile>
  );
}
