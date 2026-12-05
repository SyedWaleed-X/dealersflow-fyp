// Backend base URL, injected by the launcher (NEXT_PUBLIC_API_URL). Empty = frontend-only mode.
export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "").replace(/\/$/, "");

export type ModelMode = "auto" | "local" | "cloud";

export type Health = { status: string; version: string; model_mode: ModelMode };

export type SystemConfig = {
  model_mode: ModelMode;
  llm: { provider: string; model: string };
  asr: { provider: string; model: string; device: string | null };
  gemini_key_set: boolean;
  auto_reason: string; // why auto mode picked what it picked (empty if mode was set by hand)
};

export type GpuReport = {
  torch_version: string | null;
  cuda_available: boolean;
  device_name: string | null;
  vram_gb: number | null;
  fp16_tflops: number | null;
  ready_for_training: boolean;
  note: string;
};

// /api/system/database (week 2): PostgreSQL + pgvector + schema, checked live
export type DbStatus =
  | {
      reachable: true;
      server_version: string;
      pgvector: string | null;
      schema_version: number | null;
      schema_current: boolean;
      rows: Record<string, number>;
      pool?: DbPool; // the API's async pool (week 3)
    }
  | { reachable: false; error: string };

export type DbPool =
  | { ok: true; ping_ms: number; size: number; checked_out: number; overflow: number; max: number }
  | { ok: false; error: string; size: number; checked_out: number; overflow: number; max: number };

export async function getJson<T>(path: string, timeoutMs = 4000): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, { signal: AbortSignal.timeout(timeoutMs) });
  if (!res.ok) throw new Error(`${path} -> HTTP ${res.status}`);
  return (await res.json()) as T;
}
