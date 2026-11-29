// Names and jobs of the colour tokens, for the /design page. The values live only in
// app/globals.css (@theme); swatches read them through var(--color-<name>).
export const COLOR_TOKENS: { name: string; role: string }[] = [
  { name: "ink", role: "page background" },
  { name: "panel", role: "glass card fill" },
  { name: "text", role: "body text" },
  { name: "muted", role: "secondary text, labels" },
  { name: "mint", role: "primary action, success, live" },
  { name: "cyan", role: "secondary accent, info" },
  { name: "violet", role: "secondary accent, coming later" },
  { name: "amber", role: "waiting, needs a look" },
  { name: "rose", role: "error, offline" },
  { name: "line", role: "hairline borders" },
];

export const TYPE_SCALE = [
  { cls: "font-display text-display", sample: "Every voice note", note: "display · Space Grotesk 72" },
  { cls: "font-display text-title", sample: "Lead Intake", note: "title · Space Grotesk 36" },
  { cls: "font-display text-2xl font-semibold", sample: "The pipeline", note: "section · 24" },
  { cls: "text-base text-muted", sample: "Quiet body text that explains.", note: "body · Inter 16" },
  { cls: "font-mono text-xl font-semibold", sample: "PKR 55,000,000", note: "numbers · JetBrains Mono" },
  { cls: "micro-label", sample: "latency · wk 08", note: "micro-label · mono 10.5 caps" },
];

export const MOTION = [
  { name: "rise", value: "800 ms ease-out-expo", use: "cards entering, staggered 90 ms" },
  { name: "glow-edge", value: "400 ms", use: "card hover: border + lift 2 px" },
  { name: "button", value: "300 ms ease-out-expo", use: "glow grows on hover" },
  { name: "field", value: "150 ms", use: "input hover background" },
  { name: "reduced motion", value: "off", use: "prefers-reduced-motion stops every animation" },
];
