import { Activity, ArrowRight, CloudOff, Inbox, Palette, Type, Zap } from "lucide-react";
import type { Metadata } from "next";
import { Badge, type Tone } from "@/components/ui/Badge";
import { Button, ButtonLink } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Field } from "@/components/ui/Field";
import { Metric } from "@/components/ui/Metric";
import { EmptyState, Loading } from "@/components/ui/States";
import { COLOR_TOKENS, MOTION, TYPE_SCALE } from "@/lib/tokens";

export const metadata: Metadata = { title: "Design system · DealersFlow.AI" };

const TONES: { tone: Tone; label: string }[] = [
  { tone: "mint", label: "API online" },
  { tone: "amber", label: "waiting" },
  { tone: "rose", label: "offline" },
  { tone: "violet", label: "week 13" },
  { tone: "cyan", label: "cloud" },
  { tone: "neutral", label: "no API" },
];

// Every component of components/ui on one page, so the four of us build screens from the same
// parts. Everything shown here is an example, never live data.
export default function DesignPage() {
  return (
    <div className="space-y-10">
      <header className="animate-rise">
        <p className="micro-label text-mint">Cyber-Glass · v2</p>
        <h1 className="mt-3 font-display text-title font-semibold sm:text-display">Design system</h1>
        <p className="mt-4 max-w-2xl text-muted">
          Tokens live in <code className="font-mono text-text">app/globals.css</code>, parts live
          in <code className="font-mono text-text">components/ui</code>. Build screens from these;
          a new colour or size goes in the tokens first.
        </p>
      </header>

      <Section icon={Palette} title="Colour tokens">
        <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
          {COLOR_TOKENS.map((t) => (
            <li key={t.name} className="rounded-tile border border-line bg-white/[0.03] p-3">
              <span
                className="block h-12 rounded-lg border border-line"
                style={{ background: `var(--color-${t.name})` }}
              />
              <p className="mt-2 font-mono text-sm">{t.name}</p>
              <p className="text-xs text-muted">{t.role}</p>
            </li>
          ))}
        </ul>
      </Section>

      <Section icon={Type} title="Type scale">
        <ul className="divide-y divide-line">
          {TYPE_SCALE.map((t) => (
            <li key={t.note} className="flex flex-col gap-1 py-3 sm:flex-row sm:items-baseline sm:justify-between">
              <span className={`min-w-0 break-words ${t.cls}`}>{t.sample}</span>
              <span className="shrink-0 font-mono text-[11px] text-muted">{t.note}</span>
            </li>
          ))}
        </ul>
      </Section>

      <Section icon={Zap} title="Actions and status">
        <div className="flex flex-wrap items-center gap-3">
          <ButtonLink href="/design" size="lg">
            Primary · one per screen <ArrowRight className="size-4" />
          </ButtonLink>
          <Button variant="ghost">Ghost</Button>
          <Button variant="ghost" disabled>
            Disabled
          </Button>
        </div>
        <div className="mt-5 flex flex-wrap gap-2">
          {TONES.map((t) => (
            <Badge key={t.tone} tone={t.tone} pulse={t.tone === "mint"}>
              {t.label}
            </Badge>
          ))}
        </div>
      </Section>

      <section aria-label="Cards and metrics" className="grid gap-4 lg:grid-cols-3">
        <Card
          className="lg:col-span-2"
          icon={Activity}
          title="Bento card · example"
          right={<Badge tone="mint">API online</Badge>}
        >
          <div className="grid grid-cols-3 gap-3">
            <Metric label="latency" value={12} unit="ms" />
            <Metric label="api" value="v0.2.0" />
            <Metric label="mode" value="local" upper />
          </div>
        </Card>
        <Card icon={Zap} title="Headline number · example">
          <Metric label="fp16" value={12.7} unit="TFLOPS" big />
        </Card>
      </section>

      <section aria-label="Loading, empty and error states" className="grid gap-4 md:grid-cols-3">
        <Card title="Loading · example">
          <Loading label="running a real training step…" />
        </Card>
        <Card title="Empty · example">
          <EmptyState icon={Inbox} title="No leads yet">
            Drop a voice note on Lead Intake to start.
          </EmptyState>
        </Card>
        <Card title="Offline · example">
          <EmptyState icon={CloudOff} title="API offline" tone="error">
            Start the integrated folder with RUN_ME.bat, then refresh.
          </EmptyState>
        </Card>
      </section>

      <Section icon={Type} title="Form fields">
        <form className="grid gap-4 md:grid-cols-3" aria-label="Example form">
          <Field id="ex-society" label="Society" placeholder="DHA Phase 6" />
          <Field id="ex-price" label="Demand (PKR)" inputMode="numeric" hint="Digits only, e.g. 55000000" />
          <Field
            id="ex-phone"
            label="Phone"
            defaultValue="0300-12"
            error="Too short: a Pakistani mobile has 11 digits."
          />
        </form>
      </Section>

      <Section icon={Zap} title="Motion">
        <ul className="grid gap-2 sm:grid-cols-2">
          {MOTION.map((m) => (
            <li key={m.name} className="rounded-tile border border-line bg-white/[0.03] px-3 py-2">
              <p className="font-mono text-sm">
                {m.name} <span className="text-muted">· {m.value}</span>
              </p>
              <p className="text-xs text-muted">{m.use}</p>
            </li>
          ))}
        </ul>
      </Section>
    </div>
  );
}

function Section({
  icon: Icon,
  title,
  children,
}: {
  icon: React.ComponentType<{ className?: string }>;
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section aria-label={title} className="glass animate-rise p-5 md:p-6">
      <h2 className="micro-label mb-4 flex items-center gap-2">
        <Icon className="size-4 text-mint" />
        {title}
      </h2>
      {children}
    </section>
  );
}
