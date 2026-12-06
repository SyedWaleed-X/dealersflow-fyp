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

// ---- voice notes (week 4): backend/api/notes.py + backend/db/notes.py --------------------

export type NoteStatus = "queued" | "transcribing" | "extracting" | "needs_review" | "saved" | "failed";
export type EventStatus = "ok" | "error" | "retry" | "fallback" | "paused" | "skipped";
export type LeadStatus = "needs_review" | "confirmed" | "filed";

export type NoteSummary = {
  id: string;
  source: string;
  filename: string | null;
  duration_s: number;
  status: NoteStatus;
  error: string | null;
  thread_id: string;
  received_at: string;
  updated_at: string;
  summary: string | null;
  message_type: string | null;
};

export type RunEvent = {
  node: string;
  status: EventStatus;
  ms: number | null;
  detail: Record<string, unknown>;
  at: string;
};

export type TranscriptRow = {
  text: string;
  roman_text: string | null;
  language: string | null;
  provider: string;
  model: string;
  device: string;
  decode_ms: number;
};

export type Lead = {
  id: number;
  note_id: string;
  message_type: string;
  intent: string | null;
  property_type: string | null;
  city: string | null;
  society: string | null;
  phase: string | null;
  area_marla: number | null;
  price_pkr: number | null;
  down_payment_pkr: number | null;
  phone: string | null;
  features: string[];
  summary: string | null;
  confidence: Record<string, number>;
  checks: Record<string, string>;
  evidence: { field: string; quote: string }[];
  extractor: string;
  status: LeadStatus;
  created_at: string;
  confirmed_at: string | null;
};

export type NoteDetail = NoteSummary & {
  bytes: number;
  codec: string | null;
  transcript: TranscriptRow | null;
  lead: Lead | null;
  events: RunEvent[];
};

// the workflow run behind a note (backend/workflow/state.py RunStatus)
export type RunStatus = {
  thread_id: string;
  stage: string;
  pending: { kind: "review_fields" | "approve_draft"; payload: Record<string, unknown> } | null;
  draft: string | null;
  history: string[];
  errors: string[];
};

/** POST JSON or FormData; throws with the API's own `detail` message when it says no. */
export async function send<T>(path: string, body: FormData | object, timeoutMs = 30000): Promise<T> {
  const isForm = body instanceof FormData;
  const res = await fetch(`${API_URL}${path}`, {
    method: "POST",
    body: isForm ? body : JSON.stringify(body),
    headers: isForm ? undefined : { "Content-Type": "application/json" },
    signal: AbortSignal.timeout(timeoutMs),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(String((data as { detail?: unknown }).detail ?? `HTTP ${res.status}`));
  return data as T;
}
