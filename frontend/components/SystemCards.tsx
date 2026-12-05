"use client";

import { Activity, AudioLines, Bot, CircleCheck, CircleDashed, Cpu, Database, Flag } from "lucide-react";
import { type ApiStatus, useSystem } from "@/components/SystemProvider";
import { Badge, type Tone } from "@/components/ui/Badge";
import { Card } from "@/components/ui/Card";
import { Metric } from "@/components/ui/Metric";
import { Loading, Skeleton } from "@/components/ui/States";
import { API_URL } from "@/lib/api";
import { CURRENT_WEEK, MILESTONES, TOTAL_WEEKS } from "@/lib/sections";

// data-api-status on the backend card is a test contract: the smoke check waits for "online".
export default function SystemCards() {
  const { status, health, config, gpu, latencyMs, db } = useSystem();
  const online = status === "online" && health && config;

  return (
    <section id="system" aria-label="System status" className="grid gap-4 lg:grid-cols-3">
      <Card
        className="lg:col-span-2"
        icon={Activity}
        title="Backend"
        data-api-status={status}
        right={<StatusBadge status={status} />}
      >
        {status === "unset" && (
          <p className="text-sm text-muted">
            Frontend-only mode. Run the <span className="font-mono text-text">integrated</span>{" "}
            folder to connect the API.
          </p>
        )}
        {status === "offline" && (
          <p className="text-sm text-rose">Can&apos;t reach {API_URL}. Is the backend running?</p>
        )}
        {status === "checking" && <Skeleton className="h-16 w-full" />}
        {online && (
          <>
            <div className="grid grid-cols-3 gap-3">
              <Metric label="latency" value={latencyMs ?? "—"} unit="ms" />
              <Metric label="api" value={`v${health.version}`} />
              <Metric label="mode" value={config.model_mode} upper />
            </div>
            {config.auto_reason && (
              <p className="mt-4 rounded-xl border border-mint/15 bg-mint/[0.06] px-3 py-2 text-[13px] text-text/85">
                <span className="font-mono text-[10.5px] tracking-wider text-mint uppercase">
                  auto ·{" "}
                </span>
                {config.auto_reason}
              </p>
            )}
          </>
        )}
      </Card>

      <Card icon={Cpu} title="GPU">
        {!online ? (
          <p className="text-sm text-muted">Shows up once the API is connected.</p>
        ) : gpu === null ? (
          <Loading label="running a real training step…" />
        ) : gpu.cuda_available ? (
          <>
            <p className="font-mono text-4xl font-semibold tracking-tight text-mint drop-shadow-glow">
              {gpu.fp16_tflops}
              <span className="ml-1 text-sm font-normal text-muted">TFLOPS fp16</span>
            </p>
            <p className="mt-2 truncate text-sm" title={gpu.device_name ?? ""}>
              {gpu.device_name} · {gpu.vram_gb} GB
            </p>
            <Ready ok={gpu.ready_for_training} />
          </>
        ) : (
          <>
            <p className="font-display text-2xl font-semibold">CPU only</p>
            <p className="mt-2 text-sm text-muted">{gpu.note}</p>
          </>
        )}
      </Card>

      <Card icon={Bot} title="Models">
        {online ? (
          <ul className="space-y-3">
            <ModelRow icon={Bot} label="Extraction" value={config.llm.model} sub={config.llm.provider} />
            <ModelRow
              icon={AudioLines}
              label="Speech"
              value={config.asr.model}
              sub={[config.asr.provider, config.asr.device].filter(Boolean).join(" · ")}
            />
          </ul>
        ) : (
          <p className="text-sm text-muted">Picked by auto mode once the API is up.</p>
        )}
      </Card>

      <Card className="lg:col-span-2" icon={Database} title="Database" right={db && <Badge tone={db.reachable ? "mint" : "rose"}>{db.reachable ? "connected" : "offline"}</Badge>}>
        {!online ? (
          <p className="text-sm text-muted">Shows up once the API is connected.</p>
        ) : db === null ? (
          <Loading label="checking PostgreSQL…" lines={1} />
        ) : db.reachable ? (
          <>
            <p className="font-display text-2xl font-semibold">PostgreSQL {db.server_version}</p>
            <p className="mt-2 text-sm text-muted">
              pgvector {db.pgvector ?? "missing"} · schema v{db.schema_version ?? "none"}
              {db.schema_current ? "" : " (apply it: python -m backend.db.schema)"}
            </p>
            <p className="mt-3 font-mono text-[11px] text-muted">
              {Object.entries(db.rows)
                .map(([t, n]) => `${t} ${n}`)
                .join(" · ")}
            </p>
            {db.pool && (
              <p className="mt-1 font-mono text-[11px] text-muted">
                {db.pool.ok
                  ? `app pool ${db.pool.checked_out}/${db.pool.max} in use · ping ${db.pool.ping_ms} ms`
                  : `app pool: ${db.pool.error}`}
              </p>
            )}
          </>
        ) : (
          <p className="text-sm text-rose">{db.error}</p>
        )}
      </Card>

      <Card className="lg:col-span-3" icon={Flag} title="Build progress">
        <div className="flex flex-col gap-6 sm:flex-row sm:items-center">
          <Ring value={CURRENT_WEEK / TOTAL_WEEKS} label={`${CURRENT_WEEK}/${TOTAL_WEEKS}`} />
          <ol className="grid flex-1 grid-cols-2 gap-2">
            {MILESTONES.map((m) => (
              <li key={m.week} className="rounded-tile border border-line bg-white/[0.03] px-3 py-2">
                <span className="font-mono text-[10.5px] text-mint">
                  WK {String(m.week).padStart(2, "0")} · {m.week - CURRENT_WEEK} wks to go
                </span>
                <p className="mt-0.5 text-[13px]">{m.label}</p>
              </li>
            ))}
          </ol>
        </div>
      </Card>
    </section>
  );
}

const STATUS: Record<ApiStatus, { tone: Tone; text: string }> = {
  unset: { tone: "neutral", text: "no API" },
  checking: { tone: "amber", text: "connecting" },
  online: { tone: "mint", text: "API online" },
  offline: { tone: "rose", text: "API offline" },
};

function StatusBadge({ status }: { status: ApiStatus }) {
  return (
    <Badge tone={STATUS[status].tone} pulse={status === "online"}>
      {STATUS[status].text}
    </Badge>
  );
}

function ModelRow({ icon: Icon, label, value, sub }: { icon: React.ComponentType<{ className?: string }>; label: string; value: string; sub: string }) {
  return (
    <li className="flex items-center gap-3">
      <span className="grid size-9 shrink-0 place-items-center rounded-lg border border-line bg-white/[0.04]">
        <Icon className="size-4 text-cyan" />
      </span>
      <div className="min-w-0">
        <p className="micro-label">{label}</p>
        <p className="truncate text-sm font-medium" title={value}>
          {value} <span className="text-muted">· {sub}</span>
        </p>
      </div>
    </li>
  );
}

function Ready({ ok }: { ok: boolean }) {
  const Icon = ok ? CircleCheck : CircleDashed;
  return (
    <p className={`mt-3 flex items-center gap-2 text-sm ${ok ? "text-mint" : "text-amber"}`}>
      <Icon className="size-4" /> {ok ? "Ready for training" : "Not ready for training"}
    </p>
  );
}

function Ring({ value, label }: { value: number; label: string }) {
  const r = 42;
  const c = 2 * Math.PI * r;
  return (
    <div className="relative grid size-28 shrink-0 place-items-center" role="img" aria-label={`Week ${label}`}>
      <svg viewBox="0 0 100 100" className="absolute inset-0 -rotate-90">
        <defs>
          <linearGradient id="ring" x1="0" x2="1">
            <stop offset="0%" style={{ stopColor: "var(--color-mint)" }} />
            <stop offset="100%" style={{ stopColor: "var(--color-violet)" }} />
          </linearGradient>
        </defs>
        <circle cx="50" cy="50" r={r} fill="none" className="stroke-white/[0.07]" strokeWidth="7" />
        <circle
          cx="50"
          cy="50"
          r={r}
          fill="none"
          stroke="url(#ring)"
          strokeWidth="7"
          strokeLinecap="round"
          strokeDasharray={c}
          strokeDashoffset={c * (1 - Math.max(value, 0.03))}
        />
      </svg>
      <span className="text-center">
        <span className="block font-mono text-xl font-semibold">{label}</span>
        <span className="micro-label">weeks</span>
      </span>
    </div>
  );
}
