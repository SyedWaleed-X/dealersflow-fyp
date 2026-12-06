# ARCHITECTURE.md — DealersFlow.AI system map

What exists now is marked **[built wNN]**; the rest is the target from PLAN.md. Keep this under
~250 lines; it describes contracts, not code.

## 1. End-to-end flow
```
 WhatsApp Web (MV3 extension, read-only)  ─┐
 Dashboard: voice upload / live mic / paste / quick form ─┤
                                            ▼
 FastAPI backend (backend/main.py)  ──────────────────────────────────────────────┐
   /api/audio      FFmpeg -> 16 kHz mono WAV [built w01] -> Silero VAD (w4) -> Faster-Whisper (w3/w8)
                   -> Roman-Urdu normalizer (w11)                                   │
   /api/workflow   LangGraph dealer workflow [prototype w01, full w13-15]           │
                   extract -> review(interrupt) -> price -> match -> draft -> approval(interrupt) -> release
   /api/valuation  tree baselines + PyTorch price network, conformal 80% range, deal flag (w9-24)
   /api/match      SQL filter (city/type/budget/size) + pgvector HNSW ranking (w13-15)
   /api/system     health, config, GPU probe, dependency check [built w01]
   /api/eval       evaluation + model-health service (w26)
        │                         │                        │
  PostgreSQL 17 + pgvector   .models/ (Whisper, EmbeddingGemma,   Ollama (Qwen, local)
  (w2: schema.sql)           price nets, registry)               or Gemini (cloud)
        ▲
  Scrapers (Playwright, polite, robots-checked) -> staging -> dataset versions (w4-8)
                                            ▼
 Next.js 16 dashboard (frontend/) [shell built w01] -> dealer reviews, approves, opens wa.me link
```
Nothing is ever sent automatically. "Release" hands the dealer a percent-encoded WhatsApp link.

## 2. Repo + shared-dependency mechanics [built w01]
```
work folder/                  <- repo root
  pyproject.toml uv.lock .venv/      ONE Python 3.12 env (uv). torch CUDA in group "train"
  package.json package-lock.json node_modules/   ONE JS install (next, react, tailwind, ts)
  .models/                    ONE model cache (HF_HOME, TORCH_HOME point here)
  .pgdata/                    built-in PostgreSQL 17 + pgvector when no local one (gitignored)
  .env                        shared secrets/settings for every week (DF_* vars)
  tools/devkit/               launcher used by every run_project.py
  tools/weekctl.py            new / merge / verify / templates / status / clean
  tools/templates/            run_project.py, RUN_ME.bat, RUN_TESTS.bat, pytest.ini
  week_NN/<member>/           = week_{N-1}/integrated + that member's week-N work
  week_NN/integrated/         = week_{N-1}/integrated + all 4 members' diffs + glue
```
Why it works with zero per-folder installs:
- **Python:** `uv run` walks up from any week folder to the root `pyproject.toml` and uses the
  root `.venv`. Imports resolve because the launcher/pytest put the week folder on `sys.path`
  (`pytest.ini: pythonpath = .`, uvicorn/scripts run with that folder as cwd). Each folder imports
  its own `backend` package — so week_03 code never leaks into week_02.
- **JS:** Node resolves packages by walking up directories, so `week_NN/x/frontend` finds root
  `node_modules`. Turbopack infers the workspace root from the root `package-lock.json`.
  Tailwind is told to scan only `frontend/` (`@import "tailwindcss" source("..")`).
- **Disk:** code is copied per week (KBs); everything heavy exists once. `weekctl clean`
  removes per-folder `.next/` dev caches.
- **Processes:** the launcher joins a Windows Job Object with KILL_ON_JOB_CLOSE, so closing the
  window/Ctrl+C/crash kills uvicorn + node trees. Ports: 8000/3000, else next free.

## 3. Backend layout (cumulative, one `backend` package per folder)
| path | owner | what |
|---|---|---|
| `backend/core/config.py` | Waleed | Settings (`DF_` env prefix), local/cloud routing [w01] |
| `backend/core/gpu.py` | Waleed | real CUDA probe: matmul vs CPU, fp16 TFLOPS, AMP train steps [w01] |
| `backend/api/system.py` | Waleed | /health, /api/system/{config,gpu,dependencies} [w01] |
| `backend/audio/normalize.py` | Umer | FFmpeg -> 16 kHz mono s16 WAV, ffprobe guards [w01] |
| `backend/audio/synth.py` | Umer | generates real encoded test audio (tones, Windows TTS) [w01] |
| `backend/workflow/state.py` | Rehan | shared state contract + API edge models [w01] |
| `backend/workflow/graph.py` | Rehan | LangGraph graph with review + approval interrupts [w01] |
| `backend/workflow/service.py` | Rehan | start/status/resume; the only workflow API the backend calls [w01] |
| `backend/audio/transcribe.py` | Umer | Faster-Whisper load/decode, cuda float16 / cpu int8 [w02] |
| `backend/workflow/mapping.py` | Rehan | payload <-> state <-> RunStatus + per-step tables [w02] |
| `backend/db/schema.sql`, `db/schema.py` | Waleed | schema v1, apply/describe/probe (psycopg) [w02] |
| `docker-compose.yml` | Waleed | pgvector/pgvector:0.8.6-pg17 on :5433 (optional) [w02] |
| `frontend/components/ui/*`, `app/design` | Rehman | Cyber-Glass parts + living style guide [w02] |
| `backend/api/audio.py`, `api/workflow.py` | integrated | HTTP glue [w01] |

## 4. Contracts
**Config** [w01] — `DF_MODEL_MODE=auto|local|cloud`, default auto: `get_settings()` runs
`hardware.detect()` (nvidia-smi + Ollama `/api/tags`, <1 s) and `resolve_auto()`: big NVIDIA
GPU (>= 8 GB) + qwen3.5:9b pulled -> local; else Gemini key -> cloud; else qwen3:1.7b +
Whisper small on CPU. `auto_reason` is shown in the dashboard. local -> LLM `ollama:qwen3.5:9b`, ASR
`whisper:large-v3-turbo` (device auto). cloud -> Gemini for both (`DF_GEMINI_MODEL`, default
`gemini-3.8-flash`, verify the ID before relying on it). `DF_LLM_PROVIDER` / `DF_ASR_PROVIDER`
override one side. Cloud without `DF_GEMINI_API_KEY` fails at startup with a clear message.
`.env` load order: root `.env`, then folder `.env` (later wins). `public_summary()` is the only
config the browser sees.

**Workflow state** [v0 w01] — `WorkflowState` TypedDict, JSON-native values only:
`source, raw_text, audio_path, lead (LeadRecord dump), draft, redrafts, stage, history[+], errors[+]`.
Keys may be added, never renamed (old checkpoints must load). `LeadRecord` fields: intent
(buy/sell), property_type (house/plot/flat/commercial), city, society, price_pkr (int),
area_marla (float), phone, confidence{field: 0..1}. Pauses are `interrupt()` payloads with a
`kind`: `review_fields` (answer: corrected `lead`) or `approve_draft` (answer: `approved`).
Retry cap: 2 redrafts, then `rejected`. `release` only follows an explicit yes.
Checkpointer: PostgresSaver since w04 (SQLite file only when PostgreSQL is down at startup).

**HTTP** [w01]
- `GET /health` -> `{status, version, model_mode}` (no I/O; launchers poll it)
- `GET /api/system/config|gpu|dependencies|database` (database: reachable, server_version,
  pgvector, schema_version, schema_current, rows; never raises, 3 s connect timeout) [w02]
- `POST /api/audio/normalize` (multipart `file`) -> `{id, duration_s, sample_rate, channels,
  source{codec,sample_rate,channels}, wav_url}`; 415 wrong type, 422 undecodable, 413 too big
- `GET /api/audio/{id}.wav`
- `POST /api/workflow/runs` (StartRun) 201 -> RunStatus; `GET /api/workflow/runs/{id}`;
  `POST /api/workflow/runs/{id}/resume` (Resume). 404 unknown, 409 duplicate/not paused, 422 wrong answer.

**Audio** [w01] — accepted: .ogg .opus .mp3 .m4a .aac .webm .wav; max 600 s; output
`<name>.16k.wav` PCM s16le 16 kHz mono, header verified after conversion.

**Frontend** [w01] — `NEXT_PUBLIC_API_URL` injected by the launcher (empty = frontend-only).
Test hooks: `<body data-app="dealersflow">`, Backend card `data-api-status=unset|checking|online|offline`.
`SystemProvider` (client context) is the one poller (/health + config every 10 s, GPU once);
TopBar pills and the dashboard cards read it. `lib/sections.ts` drives nav, placeholder routes,
pipeline and milestones. Look: Aurora (CSS, replaced by WebGL in w4), glass bento cards,
next/font (Space Grotesk / Inter / JetBrains Mono, self-hosted). Icons: lucide-react 1.70.0.

**DB** [built w02] — `backend/db/schema.sql` v1, idempotent. Enums lead_intent, property_kind,
listing_purpose, listing_source, inventory_status (labels checked on every apply).
`inventory` (dealer stock, `embedding vector(768)` + HNSW cosine) and `market_listings`
(source+source_id unique, price + price_adjusted/adjusted_to pair, area_marla x marla_sqft
225|272.25 -> generated area_sqft, first/last seen, description_masked refuses 03xx/923xx
numbers; no agent name/phone columns). B-tree: comps (city, society, property_type,
area_marla), last_seen, inventory filter (city, type, purpose, status), price. Workflow
checkpoint tables come from PostgresSaver.setup() in w13. Async SQLAlchemy 2 + asyncpg (w3).

**Transcript** [w02] — `TranscriptRecord` {text, language, language_prob, duration_s,
segments[{start_s, end_s, text, avg_logprob, no_speech_prob}], model, device cuda|cpu,
compute_type, decode_s}; state key `transcript` (added w02), `StartRun.transcript` fills
`raw_text` when empty. `LeadRecord` gained optional `phase`.

**Voice pipeline** [w04] — `POST /api/notes` (multipart `file`, form `source`
mic|upload|whatsapp|sample) -> 202 `{id, new, duration_s, url}`: file saved content-named
(`data_dir/notes/<sha256[:16]>.<ext>` + `.16k.wav`), `voice_note` row + `task(kind=transcribe,
payload {note_id}, thread_id voice-<hex>)` in ONE transaction; same sha256 -> `{id: first, new:
false}`. Worker (integrated, one thread) claims with SKIP LOCKED and runs the graph with
`context=Deps` (backend/pipeline.py) and `durability="sync"`: transcribe -> extract -> validate
-> save -> END (message not a lead, stage `filed`) | review (pause) -> save -> draft -> approval.
Model nodes: RetryPolicy 3 tries (429/5xx/timeouts only), then the task backoff (5 s, 10 s,
... 300 s, 3 attempts) continues the same thread; then note `failed` with the reason.
Note status: queued -> transcribing -> extracting -> needs_review | saved | failed.
Reads: `GET /api/notes`, `/api/notes/stats`, `/api/notes/{id}` (NoteDetail: transcript, lead,
events[]), `/api/notes/{id}/audio`, `GET /api/leads?status=needs_review|confirmed|filed`,
`GET /api/system/pipeline`. DB down on a read route -> 503 with the fix.
Tables (schema v3): `voice_note`, `transcript` (text, roman_text, provider whisper|gemini,
device cuda|cpu|cloud, decode_ms, segments), `lead` (message_type lead|price_query|negotiation|
visit|other, intent buy|sell|rent|rent_out, ..., confidence{}, checks{field: why}, evidence
[{field, quote}], extractor "provider/model", status needs_review|confirmed|filed),
`run_event` (node, status ok|error|retry|fallback|paused|skipped, ms, detail). State keys added
w04: note_id, audio{src, wav, duration_s}, extraction, attempts[+], reviewed.
Models [w04]: ASR order gemini (`gemini-3.5-flash-lite`) -> whisper small (en, vocab prompt, VAD
0.35, no carry-over); LLM order gemini (`gemini-3.1-flash-lite`) -> ollama qwen3.5:9b. Phone
numbers masked before cloud extraction; numbers in a lead checked against the quoted words.
Checkpoints: PostgresSaver on the sync psycopg pool; SQLite only if PostgreSQL is down at start.

## 5. Fallbacks
| thing | primary | fallback |
|---|---|---|
| LLM | Gemini 3.1 Flash-Lite (w04, DECISIONS 37) | Qwen 3.5 9B via Ollama (qwen3:1.7b on weak PCs); tried automatically per note, shown as `fallback` on the timeline |
| ASR | Gemini 3.5 Flash-Lite (w04); fine-tuned Whisper if it wins (w21) | Whisper small, en + vocab prompt + VAD (WER 0.305 on our notes); CUDA -> CPU int8 |
| price model | winner of ablations (w24) | CatBoost via registry promotion rule |
| scraping | live Playwright crawl | offline CSV snapshot, circuit breaker (w8) |
| checkpoints | PostgresSaver (w04, PLAN w13 pulled forward) | SQLite file when PostgreSQL is down at startup |
| GPU | RTX 3060 CUDA 13.2 wheels | CPU (no `train` group) |
| Docker | native Postgres 17 on Windows | docker compose pgvector image on :5433 (verified w02, same tests pass on both) |
