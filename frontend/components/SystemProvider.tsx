"use client";

import { createContext, useContext, useEffect, useState } from "react";
import { API_URL, getJson, type DbStatus, type GpuReport, type Health, type SystemConfig } from "@/lib/api";

export type ApiStatus = "unset" | "checking" | "online" | "offline";

export type SystemState = {
  status: ApiStatus;
  health: Health | null;
  config: SystemConfig | null;
  gpu: GpuReport | null; // null while the first probe runs (~8 s: torch import + training steps)
  latencyMs: number | null;
  db: DbStatus | null; // null until the first answer
};

const SystemContext = createContext<SystemState>({
  status: "unset",
  health: null,
  config: null,
  gpu: null,
  latencyMs: null,
  db: null,
});

// One poller for the whole app: the top bar and the dashboard cards read the same state.
export function SystemProvider({ children }: { children: React.ReactNode }) {
  const [state, setState] = useState<SystemState>({
    status: API_URL ? "checking" : "unset",
    health: null,
    config: null,
    gpu: null,
    latencyMs: null,
    db: null,
  });

  useEffect(() => {
    if (!API_URL) return;
    let alive = true;

    async function poll() {
      const started = performance.now();
      try {
        const [health, config] = await Promise.all([
          getJson<Health>("/health"),
          getJson<SystemConfig>("/api/system/config"),
        ]);
        const latencyMs = Math.round(performance.now() - started);
        if (alive) setState((s) => ({ ...s, status: "online", health, config, latencyMs }));
      } catch {
        if (alive) setState((s) => ({ ...s, status: "offline", latencyMs: null }));
      }
    }

    poll();
    getJson<GpuReport>("/api/system/gpu", 60_000)
      .then((gpu) => alive && setState((s) => ({ ...s, gpu })))
      .catch(() => undefined); // GPU card keeps its "checking" state; API status covers outages
    getJson<DbStatus>("/api/system/database", 10_000)
      .then((db) => alive && setState((s) => ({ ...s, db })))
      .catch(() => undefined);
    const timer = setInterval(poll, 10_000);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, []);

  return <SystemContext value={state}>{children}</SystemContext>;
}

export function useSystem(): SystemState {
  return useContext(SystemContext);
}
