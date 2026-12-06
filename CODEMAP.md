# CODEMAP: what every file does

Generated from `week_03/integrated` by `weekctl codemap 3`; do not edit
by hand. Each line comes from the file's own docstring or top comment, so it changes
with the code. **Why** a design was chosen lives in RATIONALE.md (the references below);
**how the parts talk to each other** (contracts, data flow) lives in ARCHITECTURE.md.

Size: 60 source files, 6663 lines, 139 test functions.

## HTTP routes (FastAPI) (`backend/api/`)

- **`backend/api/audio.py`** (57 lines, since week 1): Voice note upload -> 16 kHz mono WAV (Umer's normalizer behind HTTP). Week 1 integration glue.
  - `POST /normalize`
  - `GET /{audio_id}.wav`
- **`backend/api/system.py`** (75 lines, since week 1): Health and system info. /health stays cheap (no I/O) so launchers can poll it.
  - `GET /health`
  - `GET /api/system/config`
  - `GET /api/system/gpu`
  - `GET /api/system/dependencies`: What the configured mode needs from the outside world, checked live
  - `GET /api/system/database`: PostgreSQL reachable? pgvector there? schema applied? And the app's pool, live
  - `GET /api/system/database/ping`: Cheap enough to poll: one SELECT 1 through the pool, plus the pool's numbers
- **`backend/api/workflow.py`** (48 lines, since week 1): Dealer workflow over HTTP (Rehan's service.py behind FastAPI). Week 1 integration glue.
  - `get_graph(request)`
  - `POST /runs`
  - `GET /runs/{thread_id}`
  - `POST /runs/{thread_id}/resume`

## Settings, hardware and GPU detection (`backend/core/`)

- **`backend/core/config.py`** (187 lines, since week 1): All runtime settings in one place, read from env vars / .env files.
  - `class ModelMode`
  - `class LLMProvider`
  - `class ASRProvider`
  - `class Device`
  - `class Settings`
  - `resolve_auto(s, hw)`: Pick concrete models for DF_MODEL_MODE=auto
  - `get_settings()`
- **`backend/core/gpu.py`** (104 lines, since week 1): Check that this machine can actually train on the GPU, not just that torch imports.
  - `class GpuReport`
  - `probe()`
- **`backend/core/hardware.py`** (58 lines, since week 1): What can this PC run? Used by DF_MODEL_MODE=auto to pick local vs cloud models.
  - `class Hardware`
  - `detect_gpu()`
  - `detect_ollama_models(url, timeout)`
  - `detect(ollama_url)`

## Database: schema, pool, admin (`backend/db/`)

- **`backend/db/schema.py`** (172 lines, since week 2): Create the database, apply schema.sql, and report what is in it.
  - `class DatabaseError`: Postgres is unreachable or refused a step
  - `sync_dsn(url)`: `postgresql+asyncpg://...` (SQLAlchemy style, what .env holds) -> plain libpq URL
  - `with_database(dsn, dbname)`
  - `connect(dsn)`
  - `ensure_database(dsn)`: Create the target database if missing
  - `drop_database(dsn)`: Only for throwaway test databases; refuses anything not named *_test_*
  - `apply(dsn)`
  - `class DbInfo`
  - `describe(dsn)`
  - `probe(url)`: For /api/system/database: never raises, answers within CONNECT_TIMEOUT_S
  - `main()`: `uv run python -m backend.db.schema`: create + apply on DF_DATABASE_URL, show the result
- **`backend/db/schema.sql`** (171 lines, since week 2): DealersFlow.AI database schema, version 1 (week 2).  Idempotent: running it again on a database that already has it changes nothing, so the app, the tests and the docker container can all apply it on start. A later change gets a new block at the bottom and bumps schema_version (week 3 adds a proper migration step).  Privacy rule (PLAN.md, STANDARDS.md 6): market_listings never stores an agent's name or phone. There is no column for them, and description_masked refuses Pakistani mobile numbers.
- **`backend/db/session.py`** (101 lines, since week 3): The app's async database pool: SQLAlchemy 2 + asyncpg, one engine per app. Why: RATIONALE G3.
  - `app_url(url)`: Any PostgreSQL URL from .env -> the asyncpg form SQLAlchemy needs
  - `make_engine(url, pool_size, max_overflow)`
  - `make_sessionmaker(engine)`
  - `get_session(request)`
  - `pool_status(engine)`
  - `ping(engine)`: One round trip through the pool

## Voice notes: conversion, speech to text (`backend/audio/`)

- **`backend/audio/normalize.py`** (182 lines, since week 1): Turn any voice note into the one format Whisper and Silero VAD expect: 16 kHz, mono, 16-bit little-endian PCM WAV.
  - `class AudioError`: The file can't be turned into usable speech audio
  - `class UnsupportedFormat`
  - `class SourceInfo`
  - `class NormalizedAudio`
  - `probe(path)`: Read the first audio stream's format with ffprobe
  - `normalize(src, out_dir, max_seconds)`
  - `normalize_bytes(data, filename, out_dir, max_seconds)`: Same as normalize() for an upload held in memory
  - `ffmpeg_available()`
- **`backend/audio/synth.py`** (90 lines, since week 1): Make real encoded test audio with FFmpeg, so tests never depend on files in git.
  - `make_tone(path, seconds, freq, rate, stereo, right_silent)`: A sine tone
  - `make_speech(path, text)`: Spoken sample via the Windows SAPI voice
- **`backend/audio/transcribe.py`** (172 lines, since week 2): Faster-Whisper decoding on the CPU or the NVIDIA GPU (week 2).
  - `class TranscribeError`: The model could not load or decode
  - `add_cuda_dll_dirs()`: Let Windows find cuBLAS 12 for CTranslate2
  - `cublas_loadable()`: Is the CUDA 12 cuBLAS library loadable? CTranslate2 needs it for every GPU decode
  - `cuda_devices()`: GPUs CTranslate2 can really use
  - `pick_device(requested, cuda_devices)`: auto -> cuda when CTranslate2 sees a GPU, else cpu
  - `class LoadedModel`
  - `load(name, device, compute_type, models_dir)`
  - `transcribe(m, wav, language, initial_prompt, hotwords, beam_size)`: Decode one WAV
- **`backend/audio/vocab.py`** (104 lines, since week 3): Lahore property words that Whisper gets wrong without help, and the prompt built from them.
  - `vocabulary()`: Interleaved so a cut prompt still has some of each kind
  - `build_prompt(count_tokens, limit)`: The longest prompt (opening + vocabulary, most important first) that fits `limit` tokens
  - `whisper_token_counter(models_dir, name)`: Token counter from a downloaded faster-whisper model's tokenizer.json (all multilingual Whisper sizes share the BPE vocabulary; large-v3 only adds one language token)

## Measuring quality (WER, later price metrics) (`backend/eval/`)

- **`backend/eval/wer.py`** (157 lines, since week 3): Word and character error rates for Roman-Urdu transcripts, with an honest normaliser. Why: RATIONALE B7.
  - `normalise(text)`
  - `raw_words(text)`: Only case and punctuation removed: the strict score
  - `class Score`
  - `score(reference, hypothesis, normalised)`

## LangGraph workflow, state contracts, background jobs (`backend/workflow/`)

- **`backend/workflow/graph.py`** (105 lines, since week 1): The dealer workflow graph, week-1 prototype.
  - `extract(state)`
  - `route_after_extract(state)`
  - `review(state)`
  - `draft(state)`
  - `approval(state)`
  - `route_after_approval(state)`
  - `release(state)`
  - `build_graph(checkpointer)`
- **`backend/workflow/mapping.py`** (225 lines, since week 2): Route payloads <-> workflow state, plus the per-step state tables.
  - `start_to_state(req)`: First graph input
  - `resume_value(pending, answer)`: What the paused node's interrupt() returns
  - `state_to_status(thread_id, values, interrupts)`: Checkpoint values + pending interrupts -> what GET /runs/{id} returns
  - `class Route`
  - `class Step`
  - `render_markdown()`
  - `main()`: `uv run python -m backend.workflow.mapping`: print the tables and save state_tables.md
- **`backend/workflow/service.py`** (71 lines, since week 1): The only functions the API layer should call. They speak Pydantic (state.py), not LangGraph.
  - `class WorkflowError`: Base class; the API maps subclasses to HTTP codes
  - `class RunNotFound`
  - `class RunConflict`: Thread id already used, or the run is not paused when an answer arrives
  - `class BadAnswer`: The answer doesn't match what the run is waiting for
  - `open_sqlite_checkpointer(path)`: File-backed checkpointer: paused runs survive restarts
  - `start_run(graph, req)`
  - `get_status(graph, thread_id)`
  - `resume_run(graph, thread_id, answer)`
- **`backend/workflow/state.py`** (150 lines, since week 1): Shared contract between the FastAPI backend and the LangGraph workflow (v1, week 2).
  - `class Intent`
  - `class PropertyType`
  - `class Stage`
  - `class LeadRecord`: One property lead
  - `class TranscriptSegment`
  - `class TranscriptRecord`: One decoded voice note
  - `class WorkflowState`
  - `class StartRun`
  - `class Resume`: Answer to whatever the run is paused on
  - `class Pending`
  - `class RunStatus`
- **`backend/workflow/tasks.py`** (240 lines, since week 3): Background task lifecycle (week 3): what a queued job is, how it moves, and how a worker takes one without another worker taking the same one. Why: RATIONALE G5.
  - `class TaskStatus`
  - `class TaskEvent`
  - `class TaskKind`
  - `class IllegalTransition`: The event is not allowed from the task's current status
  - `class TaskRecord`
  - `backoff_s(attempt, rand)`: Exponential backoff with "equal jitter": half fixed, half random, so many failing jobs don't all retry at the same second
  - `transition(task, event, now, error, rand)`: The new task after `event`
  - `enqueue(conn, kind, payload, thread_id, max_attempts)`
  - `claim(conn, kinds)`: Take the oldest due task (of these kinds), or None
  - `finish(conn, task, event, error, now)`: Apply `event` and save it, only if nobody changed the task since we read it
  - `lifecycle_table()`
  - `main()`

## Backend entry point (`backend/`)

- **`backend/main.py`** (46 lines, since week 1): FastAPI entry point: `uvicorn backend.main:app` (the launcher does this for you).
  - `create_app(settings)`: Pass `settings` in tests to point the app at a temp data dir

## Dashboard pages (Next.js App Router) (`frontend/app/`)

- **`frontend/app/[section]/page.tsx`** (55 lines, since week 1): (no top comment)
  - exports: `dynamicParams`, `generateStaticParams`, `SectionPage`
- **`frontend/app/design/page.tsx`** (164 lines, since week 2): Every component of components/ui on one page, so the four of us build screens from the same parts. Everything shown here is an example, never live data.
  - exports: `metadata`, `DesignPage`
- **`frontend/app/globals.css`** (307 lines, since week 1)
- **`frontend/app/intake/page.tsx`** (33 lines, since week 3): First working piece of Lead Intake (week 3): the mic recorder. The other intake ways (drop a WhatsApp file, paste a chat, quick form) land in week 5 with the tabs.
  - exports: `IntakePage`
- **`frontend/app/layout.tsx`** (47 lines, since week 1): next/font downloads these once at build/dev time and serves them from our own origin: no request to Google from the browser, no layout shift
  - exports: `metadata`, `viewport`, `RootLayout`
- **`frontend/app/page.tsx`** (57 lines, since week 1): (no top comment)
  - exports: `Overview`

## Dashboard components (`frontend/components/`)

- **`frontend/components/Aurora.tsx`** (17 lines, since week 1): Drifting aurora behind every page. Pure CSS (transform-only animation, no blur filters), so it costs almost nothing. The 60 FPS WebGL fluid canvas replaces it in week 4 (PLAN.md).
  - exports: `Aurora`
- **`frontend/components/HeroDemo.tsx`** (67 lines, since week 1): An illustration of the pipeline, clearly labelled as an example. No real lead data here.
  - exports: `HeroDemo`
- **`frontend/components/PipelineFlow.tsx`** (53 lines, since week 1): (no top comment)
  - exports: `PipelineFlow`
- **`frontend/components/SystemCards.tsx`** (216 lines, since week 1): data-api-status on the backend card is a test contract: the smoke check waits for "online".
  - exports: `SystemCards`
- **`frontend/components/SystemProvider.tsx`** (75 lines, since week 1): One poller for the whole app: the top bar and the dashboard cards read the same state.
  - exports: `ApiStatus`, `SystemState`, `SystemProvider`, `useSystem`
- **`frontend/components/TopBar.tsx`** (114 lines, since week 1): (no top comment)
  - exports: `TopBar`
- **`frontend/components/ui/Badge.tsx`** (39 lines, since week 2): Status pill. Tone carries meaning, so pick by state, not by taste: mint = ok / live, amber = waiting, rose = error, violet = later, cyan = info, neutral = none.
  - exports: `Tone`, `Badge`
- **`frontend/components/ui/Button.tsx`** (41 lines, since week 2): One solid mint primary per screen, everything else ghost (our UI principles). min-h-10 = 40 px tap target, focus ring comes from :focus-visible in globals.css.
  - exports: `buttonClass`, `Button`, `ButtonLink`
- **`frontend/components/ui/Card.tsx`** (40 lines, since week 2): The bento card: glass surface, mono micro-label title with an icon, optional right slot (usually a Badge). Extra props (data-*, aria-*) go straight to the <article>.
  - exports: `Card`, `Tile`
- **`frontend/components/ui/Field.tsx`** (41 lines, since week 2): Labelled text input. The hint and the error are wired with aria-describedby, and an error sets aria-invalid, so screen readers say what is wrong, not just that it is red.
  - exports: `Field`
- **`frontend/components/ui/Metric.tsx`** (25 lines, since week 2): A number with its label. Numbers, ids and prices are always JetBrains Mono.
  - exports: `Metric`
- **`frontend/components/ui/States.tsx`** (44 lines, since week 2): Honest states: a skeleton while loading, an empty/offline panel that says what to do next. Never fake numbers to look alive.
  - exports: `Skeleton`, `Loading`, `EmptyState`
- **`frontend/components/VoiceRecorder.tsx`** (295 lines, since week 3): Record a voice note in the browser, watch it live, play it back, send it to the API. Format: whatever this browser can record (Chrome/Edge/Firefox -> WebM or Ogg Opus, Safari -> MP4/AAC). The API's FFmpeg step turns any of them into 16 kHz mono WAV.
  - exports: `MAX_SECONDS`, `pickFormat`, `VoiceRecorder`

## Frontend helpers (`frontend/lib/`)

- **`frontend/lib/api.ts`** (48 lines, since week 1): Backend base URL, injected by the launcher (NEXT_PUBLIC_API_URL). Empty = frontend-only mode.
  - exports: `API_URL`, `ModelMode`, `Health`, `SystemConfig`, `GpuReport`, `DbStatus`, `DbPool`, `getJson`
- **`frontend/lib/sections.ts`** (66 lines, since week 1): One list drives the top bar, the routes and the "coming in week N" pages. When a section gets real UI, give it its own app/<slug>/page.tsx (that file wins over [section]).
  - exports: `TOTAL_WEEKS`, `CURRENT_WEEK`, `Section`, `SECTIONS`, `PIPELINE`, `MILESTONES`, `findSection`
- **`frontend/lib/tokens.ts`** (32 lines, since week 2): Names and jobs of the colour tokens, for the /design page. The values live only in app/globals.css (@theme); swatches read them through var(--color-<name>).
  - exports: `COLOR_TOKENS`, `TYPE_SCALE`, `MOTION`

## Command-line scripts and the live smoke check (`scripts/`)

- **`scripts/asr_bench.py`** (71 lines, since week 2): Faster-Whisper speed check: CPU int8 vs GPU float16 on the same voice notes.
  - `main(argv)`
- **`scripts/smoke.py`** (214 lines, since week 1): End-to-end check against the REAL running servers (the launcher sets API_URL / WEB_URL).
  - `check(name, ok, detail)`
  - `main()`
  - `launch(pw, args)`: Playwright's Chromium, else the installed Edge, else Chrome (same order as the launcher)
  - `check_recorder_page()`: Record 2 s from a fake microphone at phone width, play it back, send it to the API and get a 16 kHz WAV id back
  - `check_design_page()`: The style guide is a real page: render it like a phone and look for problems
- **`scripts/wer_eval.py`** (141 lines, since week 3): First baseline WER on real voice notes: no prompt vs initial_prompt vs hotwords.
  - `read_references(tsv)`
  - `find_notes(audio_dir, ids)`
  - `run(audio_dir, refs_tsv, models, languages, device, out_dir)`
  - `table(report)`
  - `main(argv)`

## Tests (`tests/`)

- `tests/test_api.py` (61 lines, since week 1, 6 test functions): (no docstring)
- `tests/test_audio.py` (133 lines, since week 1, 11 test functions): (no docstring)
- `tests/test_config.py` (130 lines, since week 1, 15 test functions): (no docstring)
- `tests/test_db_schema.py` (247 lines, since week 2, 17 test functions): schema.sql: static rules always, then the real thing on PostgreSQL 17 + pgvector.
- `tests/test_db_session.py` (171 lines, since week 3, 9 test functions): The async pool (session.py): URL handling everywhere, then the real thing on PostgreSQL.
- `tests/test_design_system.py` (119 lines, since week 2, 9 test functions): Cyber-Glass rules that a typecheck can't catch: tokens only, readable contrast, 40 px taps.
- `tests/test_gpu.py` (20 lines, since week 1, 2 test functions): (no docstring)
- `tests/test_intake_contract.py` (43 lines, since week 3, 2 test functions): The dashboard recorder and the voice endpoint agree (PLAN W8 "Rm: mic -> voice endpoint", done in week 3): the component posts a multipart `file` to /api/audio/normalize, and that endpoint turns each format a browser records (WebM/Ogg Opus, Safari's MP4 sent as .m4a) into 16 kHz mono WAV. The browser half (a fake microphone in headless Edge) is in scripts/smoke.py.
- `tests/test_integration.py` (95 lines, since week 1, 6 test functions): Week 1 glue: audio upload and the dealer workflow through the real FastAPI app.
- `tests/test_state_mapping.py` (207 lines, since week 2, 13 test functions): Route payload <-> state mapping, and the per-step tables checked against the real graph.
- `tests/test_tasks.py` (229 lines, since week 3, 17 test functions): Task lifecycle: every (status, event) pair, retries and backoff without a database; then the `task` table and SKIP LOCKED claiming on real PostgreSQL with two workers at once.
- `tests/test_transcribe.py` (118 lines, since week 2, 9 test functions): Faster-Whisper decoding: device choice (pure), then real decodes on CPU and on the GPU.
- `tests/test_wer.py` (132 lines, since week 3, 11 test functions): WER/CER on hand-counted examples, the normaliser, the vocab prompt against Whisper's real tokenizer, and the eval script end to end (pipeline only: a synthetic voice proves the plumbing, never accuracy).
- `tests/test_workflow.py` (126 lines, since week 1, 12 test functions): (no docstring)

## Other

- **`frontend/next.config.ts`** (15 lines, since week 1): No node_modules in this folder. Next/Turbopack find the repo-root package-lock.json, treat the repo root as the workspace root, and resolve every package from there.

## Undocumented (to fix)

- `backend/api/workflow.py`: `get_graph`
- `backend/audio/normalize.py`: `UnsupportedFormat`
- `backend/audio/normalize.py`: `SourceInfo`
- `backend/audio/normalize.py`: `NormalizedAudio`
- `backend/audio/normalize.py`: `normalize`
- `backend/audio/normalize.py`: `ffmpeg_available`
- `backend/audio/transcribe.py`: `LoadedModel`
- `backend/audio/transcribe.py`: `load`
- `backend/core/config.py`: `ModelMode`
- `backend/core/config.py`: `LLMProvider`
- `backend/core/config.py`: `ASRProvider`
- `backend/core/config.py`: `Device`
- `backend/core/config.py`: `Settings`
- `backend/core/config.py`: `get_settings`
- `backend/core/gpu.py`: `GpuReport`
- `backend/core/gpu.py`: `probe`
- `backend/core/hardware.py`: `Hardware`
- `backend/core/hardware.py`: `detect_gpu`
- `backend/core/hardware.py`: `detect_ollama_models`
- `backend/core/hardware.py`: `detect`
- `backend/db/schema.py`: `with_database`
- `backend/db/schema.py`: `connect`
- `backend/db/schema.py`: `apply`
- `backend/db/schema.py`: `DbInfo`
- `backend/db/schema.py`: `describe`
- `backend/db/session.py`: `make_engine`
- `backend/db/session.py`: `make_sessionmaker`
- `backend/db/session.py`: `get_session`
- `backend/db/session.py`: `pool_status`
- `backend/eval/wer.py`: `normalise`
- `backend/eval/wer.py`: `Score`
- `backend/eval/wer.py`: `score`
- `backend/workflow/graph.py`: `extract`
- `backend/workflow/graph.py`: `route_after_extract`
- `backend/workflow/graph.py`: `review`
- `backend/workflow/graph.py`: `draft`
- `backend/workflow/graph.py`: `approval`
- `backend/workflow/graph.py`: `route_after_approval`
- `backend/workflow/graph.py`: `release`
- `backend/workflow/graph.py`: `build_graph`
- `backend/workflow/mapping.py`: `Route`
- `backend/workflow/mapping.py`: `Step`
- `backend/workflow/mapping.py`: `render_markdown`
- `backend/workflow/service.py`: `RunNotFound`
- `backend/workflow/service.py`: `start_run`
- `backend/workflow/service.py`: `get_status`
- `backend/workflow/service.py`: `resume_run`
- `backend/workflow/state.py`: `Intent`
- `backend/workflow/state.py`: `PropertyType`
- `backend/workflow/state.py`: `Stage`
- `backend/workflow/state.py`: `TranscriptSegment`
- `backend/workflow/state.py`: `WorkflowState`
- `backend/workflow/state.py`: `StartRun`
- `backend/workflow/state.py`: `Pending`
- `backend/workflow/state.py`: `RunStatus`
- `backend/workflow/tasks.py`: `TaskStatus`
- `backend/workflow/tasks.py`: `TaskEvent`
- `backend/workflow/tasks.py`: `TaskKind`
- `backend/workflow/tasks.py`: `TaskRecord`
- `backend/workflow/tasks.py`: `enqueue`
- `backend/workflow/tasks.py`: `lifecycle_table`
- `backend/workflow/tasks.py`: `main`
- `scripts/asr_bench.py`: `main`
- `scripts/smoke.py`: `check`
- `scripts/smoke.py`: `main`
- `scripts/wer_eval.py`: `read_references`
- `scripts/wer_eval.py`: `find_notes`
- `scripts/wer_eval.py`: `run`
- `scripts/wer_eval.py`: `table`
- `scripts/wer_eval.py`: `main`
