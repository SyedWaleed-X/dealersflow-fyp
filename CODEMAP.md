# CODEMAP: what every file does

Generated from `week_04/integrated` by `weekctl codemap 4`; do not edit
by hand. Each line comes from the file's own docstring or top comment, so it changes
with the code. **Why** a design was chosen lives in RATIONALE.md (the references below);
**how the parts talk to each other** (contracts, data flow) lives in ARCHITECTURE.md.

Size: 99 source files, 12701 lines, 204 test functions.

## HTTP routes (FastAPI) (`backend/api/`)

- **`backend/api/audio.py`** (57 lines, since week 1): Voice note upload -> 16 kHz mono WAV (Umer's normalizer behind HTTP). Week 1 integration glue.
  - `POST /normalize`
  - `GET /{audio_id}.wav`
- **`backend/api/notes.py`** (164 lines, since week 4): Voice notes over HTTP: upload one, list them, read one with its transcript, lead and timeline.
  - `get_pool(request)`: The app's sync psycopg pool (dependency)
  - `store_note(pool, data, filename, source, folder)`: Blocking part of the upload: write the file, FFmpeg it, insert + queue
  - `POST /notes`
  - `GET /notes`
  - `GET /notes/stats`
  - `GET /notes/{note_id}`
  - `GET /notes/{note_id}/audio`
  - `DELETE /notes/{note_id}`
  - `GET /leads`
- **`backend/api/system.py`** (93 lines, since week 1): Health and system info. /health stays cheap (no I/O) so launchers can poll it.
  - `GET /health`
  - `GET /api/system/config`
  - `GET /api/system/gpu`
  - `GET /api/system/dependencies`: What the configured mode needs from the outside world, checked live
  - `GET /api/system/database`: PostgreSQL reachable? pgvector there? schema applied? And the app's pool, live
  - `GET /api/system/database/ping`: Cheap enough to poll: one SELECT 1 through the pool, plus the pool's numbers
  - `GET /api/system/pipeline`: Voice pipeline truth: where checkpoints live, worker health, model order
- **`backend/api/workflow.py`** (60 lines, since week 1): Dealer workflow over HTTP (Rehan's service.py behind FastAPI). Week 1 integration glue.
  - `get_graph(request)`: The compiled workflow graph (dependency)
  - `get_deps(request)`: The run context with models and storage (dependency)
  - `POST /runs`
  - `GET /runs/{thread_id}`
  - `POST /runs/{thread_id}/resume`

## Settings, hardware and GPU detection (`backend/core/`)

- **`backend/core/config.py`** (231 lines, since week 1): All runtime settings in one place, read from env vars / .env files. Why: RATIONALE B9, C5.
  - `class ModelMode`: auto picks from the hardware; local or cloud force one side
  - `class LLMProvider`: Who extracts leads: Ollama (local) or Gemini (cloud)
  - `class ASRProvider`: Who transcribes: Whisper (local) or Gemini (cloud)
  - `class Device`: Where Whisper runs: auto, cuda or cpu
  - `class Settings`: Every runtime setting, read from DF_* env vars and the .env files
  - `resolve_auto(s, hw)`: Pick concrete models for DF_MODEL_MODE=auto
  - `get_settings()`: The settings for this process, with auto mode resolved (cached)
- **`backend/core/gpu.py`** (107 lines, since week 1): Check that this machine can actually train on the GPU, not just that torch imports.
  - `class GpuReport`: What the GPU check found, for the system page
  - `probe()`: Check torch + CUDA and time a few training steps
- **`backend/core/hardware.py`** (63 lines, since week 1): What can this PC run? Used by DF_MODEL_MODE=auto to pick local vs cloud models.
  - `class Hardware`: What this PC has: NVIDIA GPU, VRAM, Ollama models
  - `detect_gpu()`: GPU name and VRAM from nvidia-smi, or (None, 0)
  - `detect_ollama_models(url, timeout)`: Models pulled in Ollama, empty if Ollama is not running
  - `detect(ollama_url)`: Everything auto mode needs to know about this PC (under 1 s)

## Database: schema, pool, admin (`backend/db/`)

- **`backend/db/notes.py`** (354 lines, since week 4): Voice notes, transcripts, leads and the step timeline in PostgreSQL (schema v3, week 4).
  - `new_note_id()`: `note-` + 12 hex characters, the same shape the CHECK constraint accepts
  - `class NoteIn`: A stored voice note's facts, checked before the insert
  - `class RunEvent`: One line of a note's workflow timeline
  - `class TranscriptRow`: The transcript as stored, for the screens
  - `class LeadRow`: A lead as stored, with confidence, reasons and evidence
  - `class NoteSummary`: One row of the notes list
  - `class NoteDetail`: A note with its transcript, lead and full timeline
  - `create_note(conn, note)`: Store a note and queue its transcribe job together
  - `set_status(conn, note_id, status, error)`: Move the note's status (what the list screen shows)
  - `add_event(conn, note_id, node, status, ms, detail)`: One line on the note's timeline
  - `save_transcript(conn, note_id, rec, roman_text)`: Upsert the transcript (`rec` = TranscriptRecord dump)
  - `save_lead(conn, note_id, fields, confidence, checks, evidence, extractor, status)`: Upsert the note's lead
  - `list_notes(session, limit)`: Newest first
  - `get_note(session, note_id)`: The note with its transcript, lead and full timeline, or None
  - `list_leads(session, status, limit)`: Leads newest first, optionally only one status (the review queue = needs_review)
  - `counts(session)`: Notes by status plus leads by status, for the dashboard header
  - `delete_note(conn, note_id)`: Delete a note, its transcript, lead, timeline (cascade) and its queued job, in one transaction
  - `set_roman_text(conn, note_id, roman_text)`: The extractor's Roman-Urdu version of the transcript (when the ASR wrote another script)
  - `note_paths(conn, note_id)`: audio_path, wav_path, duration_s of a note (what the transcribe step reads)
- **`backend/db/schema.py`** (187 lines, since week 2): Create the database, apply schema.sql, and report what is in it.
  - `class DatabaseError`: Postgres is unreachable or refused a step
  - `sync_dsn(url)`: `postgresql+asyncpg://...` (SQLAlchemy style, what .env holds) -> plain libpq URL
  - `with_database(dsn, dbname)`: The same connection string pointing at another database
  - `connect(dsn)`: A psycopg connection (autocommit) or a DatabaseError that says what to do
  - `ensure_database(dsn)`: Create the target database if missing
  - `drop_database(dsn)`: Only for throwaway test databases; refuses anything not named *_test_*
  - `apply(dsn)`: Run schema.sql (idempotent) on the database at `dsn`
  - `class DbInfo`: Server version, pgvector, schema version and row counts
  - `describe(dsn)`: Read DbInfo from a live database
  - `probe(url)`: For /api/system/database: never raises, answers within CONNECT_TIMEOUT_S
  - `main()`: `uv run python -m backend.db.schema`: create + apply on DF_DATABASE_URL, show the result
- **`backend/db/schema.sql`** (264 lines, since week 2): DealersFlow.AI database schema, version 1 (week 2).  Idempotent: running it again on a database that already has it changes nothing, so the app, the tests and the docker container can all apply it on start. A later change gets a new block at the bottom and bumps schema_version (week 3 adds a proper migration step).  Privacy rule (PLAN.md, STANDARDS.md 6): market_listings never stores an agent's name or phone. There is no column for them, and description_masked refuses Pakistani mobile numbers.
- **`backend/db/session.py`** (133 lines, since week 3): The app's async database pool: SQLAlchemy 2 + asyncpg, one engine per app. Why: RATIONALE G3.
  - `app_url(url)`: Any PostgreSQL URL from .env -> the asyncpg form SQLAlchemy needs
  - `make_engine(url, pool_size, max_overflow)`: The app's async engine (asyncpg pool); connects lazily
  - `make_sessionmaker(engine)`: Session factory for the engine
  - `get_session(request)`: One async session per request (dependency)
  - `pool_status(engine)`: Pool size and connections in use, for the system page
  - `ping(engine)`: One round trip through the pool
  - `make_sync_pool(url, max_size)`: psycopg pool for the voice pipeline: upload inserts, workflow nodes, LangGraph's saver

## Voice notes: conversion, speech to text (`backend/audio/`)

- **`backend/audio/asr.py`** (108 lines, since week 4): One call the workflow uses for speech: try each ASR provider in order until one answers.
  - `speech_seconds(wav)`: Seconds of speech Silero VAD finds in a 16 kHz WAV (~25 ms a note, model in the package)
  - `whisper_note(settings, wav)`: The local path: Whisper on this PC with our measured settings
  - `transcribe_note(settings, src, wav, duration_s, providers)`: First provider that answers wins
- **`backend/audio/gemini_asr.py`** (51 lines, since week 4): Voice note -> Roman-Urdu transcript with Gemini (cloud ASR next to local Whisper). Why: RATIONALE B9.
  - `prompt()`: The transcription instruction with our vocabulary (same lists Whisper's prompt uses)
  - `transcribe_gemini(settings, path, duration_s, model)`: One note through Gemini
- **`backend/audio/normalize.py`** (190 lines, since week 1): Turn any voice note into the one format Whisper and Silero VAD expect: 16 kHz, mono, 16-bit little-endian PCM WAV.
  - `class AudioError`: The file can't be turned into usable speech audio
  - `class UnsupportedFormat`: The file type is not a voice note we accept (HTTP 415)
  - `class SourceInfo`: What the original file was: codec, sample rate, channels
  - `class NormalizedAudio`: The 16 kHz mono WAV made from a note, with its length and source
  - `probe(path)`: Read the first audio stream's format with ffprobe
  - `normalize(src, out_dir, max_seconds)`: Convert one voice note to 16 kHz mono 16-bit WAV with FFmpeg and verify it
  - `normalize_bytes(data, filename, out_dir, max_seconds)`: Same as normalize() for an upload held in memory
  - `ffmpeg_available()`: True if ffmpeg and ffprobe are on PATH
- **`backend/audio/spelling.py`** (68 lines, since week 4): Spelling guide v0 (PLAN W4): one Roman-Urdu spelling for every word we care about.
  - `render()`: The guide as markdown
  - `main()`: Rewrite spelling_guide.md next to this folder's README
- **`backend/audio/synth.py`** (90 lines, since week 1): Make real encoded test audio with FFmpeg, so tests never depend on files in git.
  - `make_tone(path, seconds, freq, rate, stereo, right_silent)`: A sine tone
  - `make_speech(path, text)`: Spoken sample via the Windows SAPI voice
- **`backend/audio/transcribe.py`** (194 lines, since week 2): Faster-Whisper decoding on the CPU or the NVIDIA GPU (week 2).
  - `class TranscribeError`: The model could not load or decode
  - `add_cuda_dll_dirs()`: Let Windows find cuBLAS 12 for CTranslate2
  - `cublas_loadable()`: Is the CUDA 12 cuBLAS library loadable? CTranslate2 needs it for every GPU decode
  - `cuda_devices()`: GPUs CTranslate2 can really use
  - `pick_device(requested, cuda_devices)`: auto -> cuda when CTranslate2 sees a GPU, else cpu
  - `class LoadedModel`: A loaded Whisper model with the device and precision it really got
  - `load(name, device, compute_type, models_dir)`: Load a faster-whisper model on the best available device (CUDA, else CPU)
  - `transcribe(m, wav, language, initial_prompt, hotwords, beam_size, vad, condition_on_previous_text, no_repeat_ngram_size)`: Decode one WAV
- **`backend/audio/vocab.py`** (104 lines, since week 3): Lahore property words that Whisper gets wrong without help, and the prompt built from them.
  - `vocabulary()`: Interleaved so a cut prompt still has some of each kind
  - `build_prompt(count_tokens, limit)`: The longest prompt (opening + vocabulary, most important first) that fits `limit` tokens
  - `whisper_token_counter(models_dir, name)`: Token counter from a downloaded faster-whisper model's tokenizer.json (all multilingual Whisper sizes share the BPE vocabulary; large-v3 only adds one language token)

## Measuring quality (WER, later price metrics) (`backend/eval/`)

- **`backend/eval/fields.py`** (60 lines, since week 4): Field accuracy of an extracted lead against a hand label (PLAN W20 harness, pulled into week 4).
  - `field_matches(name, predicted, gold)`: Is `predicted` the same value as `gold` under the rules above?
  - `accuracy(pairs)`: (right, total) per field over (predicted, gold) pairs; "?" gold values are skipped
  - `overall(table)`: Micro-average over all scored fields
- **`backend/eval/wer.py`** (172 lines, since week 3): Word and character error rates for Roman-Urdu transcripts, with an honest normaliser. Why: RATIONALE B7.
  - `normalise(text)`: Lower-case words with one spelling per word and numbers as digits
  - `raw_words(text)`: Only case and punctuation removed: the strict score
  - `class Score`: Edit counts and rates between a reference and a hypothesis
  - `score(reference, hypothesis, normalised)`: WER and CER of `hypothesis` against `reference`

## LangGraph workflow, state contracts, background jobs (`backend/workflow/`)

- **`backend/workflow/graph.py`** (337 lines, since week 1): The dealer workflow graph (week 4: the voice path is real). Why: RATIONALE D1.
  - `class StepFailed`: A model step failed
  - `retry_on(exc)`: RetryPolicy filter: only failures marked retryable
  - `class Deps`: What the nodes need from outside
  - `route_start(state)`: Voice with audio goes to transcribe; everything else to extract
  - `transcribe(state, runtime)`: Speech to text through the configured providers; saves the transcript
  - `extract(state, runtime)`: Transcript to lead through the providers, or pass a typed lead through
  - `validate(state, runtime)`: Business rules a schema can't hold (validators.py); a failed rule weakens its field
  - `save(state, runtime)`: Write the lead (upsert, so running it again after review just updates it)
  - `route_after_save(state)`: END for non-leads, review for weak unreviewed leads, else draft
  - `review(state)`: Pause for the dealer to fix the weak fields
  - `draft(state)`: Write the reply text from the lead
  - `approval(state)`: Pause for the dealer to approve or reject the draft
  - `route_after_approval(state)`: release, another draft, or END when out of retries
  - `release(state)`: Mark the draft approved; the dealer sends it, never us
  - `build_graph(checkpointer)`: Compile the graph
- **`backend/workflow/mapping.py`** (258 lines, since week 2): Route payloads <-> workflow state, plus the per-step state tables.
  - `start_to_state(req)`: First graph input
  - `resume_value(pending, answer)`: What the paused node's interrupt() returns
  - `state_to_status(thread_id, values, interrupts)`: Checkpoint values + pending interrupts -> what GET /runs/{id} returns
  - `class Route`: One API route and how its payload maps to state
  - `class Step`: One graph node: the keys it reads and writes, where it goes next
  - `render_markdown()`: The route and step tables as markdown (state_tables.md)
  - `main()`: `uv run python -m backend.workflow.mapping`: print the tables and save state_tables.md
- **`backend/workflow/service.py`** (110 lines, since week 1): The only functions the API layer should call. They speak Pydantic (state.py), not LangGraph.
  - `class WorkflowError`: Base class; the API maps subclasses to HTTP codes
  - `class RunNotFound`: No run with this thread id (HTTP 404)
  - `class RunConflict`: Thread id already used, or the run is not paused when an answer arrives
  - `class BadAnswer`: The answer doesn't match what the run is waiting for
  - `open_sqlite_checkpointer(path)`: File-backed checkpointer: paused runs survive restarts
  - `open_postgres_checkpointer(pool)`: Checkpoints in PostgreSQL next to the data (week 4, PLAN W13 pulled forward)
  - `start_run(graph, req, deps)`: Start a run and return its status (usually paused)
  - `continue_run(graph, thread_id, deps)`: Re-run from the last saved checkpoint (a step failed or the process died mid-run)
  - `get_status(graph, thread_id)`: The run's stage, pause and data
  - `resume_run(graph, thread_id, answer, deps)`: Answer the run's pause and continue it
- **`backend/workflow/state.py`** (181 lines, since week 1): Shared contract between the FastAPI backend and the LangGraph workflow (v1, week 2).
  - `class Intent`: Buyer, seller, tenant or landlord
  - `class PropertyType`: House, plot, flat or commercial
  - `class Stage`: Where a run is, as the dashboard shows it
  - `class LeadRecord`: One property lead
  - `class TranscriptSegment`: One timed piece of a transcript
  - `class TranscriptRecord`: One decoded voice note
  - `class WorkflowState`: The graph's state: JSON-native values, keys only ever added
  - `class StartRun`: Request to start a run
  - `class Resume`: Answer to whatever the run is paused on
  - `class Pending`: What a paused run is waiting for
  - `class RunStatus`: A run as the API returns it
- **`backend/workflow/tasks.py`** (255 lines, since week 3): Background task lifecycle (week 3): what a queued job is, how it moves, and how a worker takes one without another worker taking the same one. Why: RATIONALE G5.
  - `class TaskStatus`: A job's state in the queue
  - `class TaskEvent`: What can happen to a job
  - `class TaskKind`: Which kind of work a job is
  - `class IllegalTransition`: The event is not allowed from the task's current status
  - `class TaskRecord`: One row of the task table, with its invariants checked
  - `backoff_s(attempt, rand)`: Exponential backoff with "equal jitter": half fixed, half random, so many failing jobs don't all retry at the same second
  - `transition(task, event, now, error, rand, give_up)`: The new task after `event`
  - `enqueue(conn, kind, payload, thread_id, max_attempts)`: Queue a new job and return it
  - `claim(conn, kinds)`: Take the oldest due task (of these kinds), or None
  - `finish(conn, task, event, error, now, give_up)`: Apply `event` and save it, only if nobody changed the task since we read it
  - `lifecycle_table()`: The transition table as markdown (task_lifecycle.md)
  - `main()`: Print and save task_lifecycle.md
- **`backend/workflow/validators.py`** (148 lines, since week 4): Rules a JSON schema can't hold: plausible prices and sizes, and the scrape error contract.
  - `class Issue`: One implausible field and why
  - `check_lead(lead, extracted)`: Implausible values in a lead
  - `class ScrapeProblem`: Why a scraped row was not stored
  - `class ListingIn`: One scraped listing, cleaned enough for market_listings (no agent name or phone)
  - `class ScrapeIssue`: Why a scraped row was not stored
  - `check_listing(raw)`: Clean row or a reason code: never both, never neither
- **`backend/workflow/worker.py`** (112 lines, since week 4): Background worker: takes `transcribe` jobs from the task table and runs each note's graph.
  - `class Worker`: One thread, one job at a time (the GPU or the API quota is the bottleneck, not us)

## Backend entry point (`backend/`)

- **`backend/main.py`** (95 lines, since week 1): FastAPI entry point: `uvicorn backend.main:app` (the launcher does this for you).
  - `create_app(settings, start_worker)`: Pass `settings` in tests to point the app at a temp data dir
- **`backend/pipeline.py`** (117 lines, since week 4): Integration glue (week 4): the real models and PostgreSQL plugged into the workflow graph.
  - `make_deps(settings, pool)`: Real Deps: Gemini first (local fallback), results and timeline rows in PostgreSQL

## Dashboard pages (Next.js App Router) (`frontend/app/`)

- **`frontend/app/[section]/page.tsx`** (55 lines, since week 1): (no top comment)
  - exports: `dynamicParams`, `generateStaticParams`, `SectionPage`
- **`frontend/app/design/page.tsx`** (164 lines, since week 2): Every component of components/ui on one page, so the four of us build screens from the same parts. Everything shown here is an example, never live data.
  - exports: `metadata`, `DesignPage`
- **`frontend/app/globals.css`** (307 lines, since week 1)
- **`frontend/app/intake/page.tsx`** (33 lines, since week 3): Lead Intake: week 3 brought the mic recorder, week 4 the whole voice path (store -> LangGraph -> transcript -> lead -> review). Paste a chat and the quick form land in week 5 with the tabs.
  - exports: `IntakePage`
- **`frontend/app/inventory/page.tsx`** (53 lines, since week 4): Inventory skeleton (PLAN W4): the layout the listing cards will fill. The cards are skeletons on purpose, labelled as such; the only numbers shown are the database's own row counts. Real cards (price, 80% range, deal flag) land in week 6 (card) and week 12 (price).
  - exports: `InventoryPage`
- **`frontend/app/layout.tsx`** (47 lines, since week 1): next/font downloads these once at build/dev time and serves them from our own origin: no request to Google from the browser, no layout shift
  - exports: `metadata`, `viewport`, `RootLayout`
- **`frontend/app/leads/page.tsx`** (29 lines, since week 4): The database view (week 4): every lead the voice pipeline stored, with its status.
  - exports: `LeadsPage`
- **`frontend/app/notes/[id]/page.tsx`** (21 lines, since week 4): One voice note's run, shareable by link (the intake screen and the leads table link here).
  - exports: `NotePage`
- **`frontend/app/page.tsx`** (61 lines, since week 1): (no top comment)
  - exports: `Overview`

## Dashboard components (`frontend/components/`)

- **`frontend/components/Aurora.tsx`** (17 lines, since week 1): Drifting aurora behind every page. Pure CSS (transform-only animation, no blur filters), so it costs almost nothing. The 60 FPS WebGL fluid canvas replaces it in week 4 (PLAN.md).
  - exports: `Aurora`
- **`frontend/components/DraftBox.tsx`** (74 lines, since week 4): The `approval` pause: the drafted reply, approve or ask for another try. After approval the dealer copies it or opens WhatsApp with the text filled in, and presses send there: we never send anything ourselves (project rule).
  - exports: `DraftBox`
- **`frontend/components/GlField.tsx`** (170 lines, since week 4): A WebGL2 "signal field" behind the hero: flowing contour lines in the theme's mint, cyan and violet, like a voice note's waveform spread over a map. Week 4 PLAN: "60 FPS WebGL canvas". Budget rules that keep it at 60 FPS on a laptop iGPU: * one full-screen triangle, one fragment shader, no textures, no blur; * device pixel ratio capped at 1.5, the canvas sized to its box, not the window, and the resolution lowered (to 40% at most) while a 1 s sample is under 50 FPS; * paused when off screen (IntersectionObserver) or the tab is hidden; * prefers-reduced-motion: one still frame, no loop. The measured frame rate is written to data-fps (the smoke check reads it). Colours come from the CSS @theme tokens, so there are no hex values here. No WebGL2: renders nothing, the CSS aurora behind it stays.
  - exports: `GlField`
- **`frontend/components/HeroDemo.tsx`** (67 lines, since week 1): An illustration of the pipeline, clearly labelled as an example. No real lead data here.
  - exports: `HeroDemo`
- **`frontend/components/IntakeWorkbench.tsx`** (62 lines, since week 4): Lead Intake, week 4: record or drop a voice note, watch it go through the workflow, fix and approve. Left: the ways in + the recent notes. Right: the selected note's live run.
  - exports: `IntakeWorkbench`
- **`frontend/components/InventoryCounts.tsx`** (18 lines, since week 4): Row counts of the listing tables, from the live database check (/api/system/database).
  - exports: `InventoryCounts`
- **`frontend/components/LeadPanel.tsx`** (153 lines, since week 4): What the pipeline read from one note: the Roman-Urdu transcript with the exact words each field came from highlighted, and the fields with their confidence and the reason for it. Confidence is ours (backend/extract/lead.py checks), never the model's own guess.
  - exports: `highlight`, `LeadPanel`
- **`frontend/components/LeadsTable.tsx`** (140 lines, since week 4): Every lead in PostgreSQL (GET /api/leads), filterable by status. A row opens its voice note. Counts in the tabs come from GET /api/notes/stats, so they are the database's numbers.
  - exports: `LeadsTable`
- **`frontend/components/LivePipeline.tsx`** (226 lines, since week 4): One voice note going through the LangGraph workflow, live: the graph's nodes light up as the worker reaches them (from the run_event rows), then the transcript, the extracted lead with a confidence per field, and the dealer's next step (fix fields, approve the draft). Polls GET /api/notes/{id} fast while the note is moving, slowly once it waits on a person.
  - exports: `STATUS_TONE`, `LivePipeline`
- **`frontend/components/NoteDropzone.tsx`** (88 lines, since week 4): Drop (or pick) WhatsApp voice notes: .ogg/.opus from "Export chat", or .m4a/.mp3/.wav/.webm. Each file is POSTed to /api/notes and starts its own LangGraph run; the same file twice is recognised by the API (sha256) and opens the first note instead of a duplicate.
  - exports: `NoteDropzone`
- **`frontend/components/NotesFeed.tsx`** (79 lines, since week 4): Recent voice notes straight from PostgreSQL (GET /api/notes), refreshed every few seconds. Picking one shows its live run. Empty and offline states say what to do next.
  - exports: `NotesFeed`
- **`frontend/components/PipelineFlow.tsx`** (53 lines, since week 1): (no top comment)
  - exports: `PipelineFlow`
- **`frontend/components/ReviewForm.tsx`** (143 lines, since week 4): The dealer's half of the `review` pause: the fields the workflow was unsure about come first and are marked; Save resumes the LangGraph run (POST /api/workflow/runs/{id}/resume), which stores the lead as confirmed and drafts the reply. Prices are typed the way dealers say them ("3 crore", "75 hazar") or as digits.
  - exports: `parsePrice`, `ReviewForm`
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
- **`frontend/components/VoiceRecorder.tsx`** (361 lines, since week 3): Record a voice note in the browser, watch it live, play it back, send it to the API. Format: whatever this browser can record (Chrome/Edge/Firefox -> WebM or Ogg Opus, Safari -> MP4/AAC). The API's FFmpeg step turns any of them into 16 kHz mono WAV.
  - exports: `MAX_SECONDS`, `MIC`, `QUIET_DB`, `loudness`, `pickFormat`, `VoiceRecorder`

## Frontend helpers (`frontend/lib/`)

- **`frontend/lib/api.ts`** (142 lines, since week 1): Backend base URL, injected by the launcher (NEXT_PUBLIC_API_URL). Empty = frontend-only mode.
  - exports: `API_URL`, `ModelMode`, `Health`, `SystemConfig`, `GpuReport`, `DbStatus`, `DbPool`, `getJson`, `NoteStatus`, `EventStatus`, `LeadStatus`, `NoteSummary`, `RunEvent`, `TranscriptRow`, `Lead`, `NoteDetail`, `RunStatus`, `send`
- **`frontend/lib/format.ts`** (39 lines, since week 4): How a Lahore dealer says numbers: 3 crore, 1.5 lakh, 75 hazar (not 30,000,000). Used on every price in the UI; the exact rupee value stays in a title tooltip.
  - exports: `pkr`, `marla`, `seconds`, `ago`
- **`frontend/lib/sections.ts`** (69 lines, since week 1): One list drives the top bar, the routes and the "coming in week N" pages. When a section gets real UI, give it its own app/<slug>/page.tsx (that file wins over [section]).
  - exports: `TOTAL_WEEKS`, `CURRENT_WEEK`, `Section`, `SECTIONS`, `PIPELINE`, `MILESTONES`, `findSection`
- **`frontend/lib/tokens.ts`** (32 lines, since week 2): Names and jobs of the colour tokens, for the /design page. The values live only in app/globals.css (@theme); swatches read them through var(--color-<name>).
  - exports: `COLOR_TOKENS`, `TYPE_SCALE`, `MOTION`

## Command-line scripts and the live smoke check (`scripts/`)

- **`scripts/asr_bench.py`** (72 lines, since week 2): Faster-Whisper speed check: CPU int8 vs GPU float16 on the same voice notes.
  - `main(argv)`: Run the benchmark and print the table
- **`scripts/e2e_eval.py`** (140 lines, since week 4): The whole system on our 15 real notes: upload -> worker -> LangGraph -> PostgreSQL, scored.
  - `main(argv)`: Upload, wait, score, print and save
- **`scripts/explain_plans.py`** (142 lines, since week 4): EXPLAIN ANALYZE of the queries the app really runs, at a volume a busy dealer reaches.
  - `walk(plan)`: Every node of an EXPLAIN plan tree
  - `main(argv)`: Fill a throwaway DB, explain each query, drop the DB
- **`scripts/extract_eval.py`** (119 lines, since week 4): Field accuracy of lead extraction on our 15 real notes: Gemini vs local Qwen.
  - `load_inputs(args)`: Note id -> text: the script lines or one ASR run's output
  - `main(argv)`: Run the extractors, score them, print and save
- **`scripts/smoke.py`** (220 lines, since week 1): End-to-end check against the REAL running servers (the launcher sets API_URL / WEB_URL).
  - `check(name, ok, detail)`: Record one named check and print it
  - `main()`: Run every live check against API_URL / WEB_URL
  - `launch(pw, args)`: Playwright's Chromium, else the installed Edge, else Chrome (same order as the launcher)
  - `check_recorder_page()`: Record 2 s from a fake microphone at phone width, play it back, send it to the API and get a 16 kHz WAV id back
  - `check_design_page()`: The style guide is a real page: render it like a phone and look for problems
- **`scripts/vad_eval.py`** (84 lines, since week 4): Silero VAD tuning on our real notes: WER and speed with VAD off / default / tuned.
  - `main(argv)`: Decode every note with every setting, print and save
- **`scripts/wer_eval.py`** (193 lines, since week 3): First baseline WER on real voice notes: no prompt vs initial_prompt vs hotwords.
  - `read_references(tsv)`: Note id -> reference text from the TSV
  - `find_notes(audio_dir, ids)`: Note id -> audio file, for the ids that have a recording
  - `run(audio_dir, refs_tsv, models, languages, device, out_dir, gemini_models)`: Decode every note with every model / language / prompt setting and score it
  - `table(report)`: The report as a text table
  - `main(argv)`: Parse arguments, run, print and save the report

## Tests (`tests/`)

- `tests/test_api.py` (61 lines, since week 1, 6 test functions): (no docstring)
- `tests/test_audio.py` (133 lines, since week 1, 11 test functions): (no docstring)
- `tests/test_config.py` (138 lines, since week 1, 16 test functions): (no docstring)
- `tests/test_db_schema.py` (247 lines, since week 2, 17 test functions): schema.sql: static rules always, then the real thing on PostgreSQL 17 + pgvector.
- `tests/test_db_session.py` (171 lines, since week 3, 9 test functions): The async pool (session.py): URL handling everywhere, then the real thing on PostgreSQL.
- `tests/test_design_system.py` (119 lines, since week 2, 9 test functions): Cyber-Glass rules that a typecheck can't catch: tokens only, readable contrast, 40 px taps.
- `tests/test_extract.py` (307 lines, since week 4, 20 test functions): Lead extraction: confidence checks, provider fallback, field scoring, and the clients' errors.
- `tests/test_gpu.py` (20 lines, since week 1, 2 test functions): (no docstring)
- `tests/test_intake_contract.py` (45 lines, since week 3, 2 test functions): The dashboard recorder and the voice endpoint agree (PLAN W8 "Rm: mic -> voice endpoint", done in week 3): the component posts a multipart `file` (+ `source` "mic", week 4) to /api/notes, which stores it and runs normalize() on it; normalize turns each format a browser records (WebM/Ogg Opus, Safari's MP4 sent as .m4a) into 16 kHz mono WAV, checked here through /api/audio/normalize (same function, no database needed). The stored-note half is tests/test_notes_db.py; the browser half (a fake microphone in headless Edge) is in scripts/smoke.py.
- `tests/test_integration.py` (102 lines, since week 1, 6 test functions): Week 1 glue: audio upload and the dealer workflow through the real FastAPI app.
- `tests/test_notes_db.py` (281 lines, since week 4, 12 test functions): Voice-note tables (schema v3) and backend/db/notes.py on a real PostgreSQL, plus the routes.
- `tests/test_numbers.py` (77 lines, since week 4, 5 test functions): Spoken amounts and areas: every line of our 15-note script, plus the traps.
- `tests/test_pipeline_e2e.py` (202 lines, since week 4, 3 test functions): Voice note -> API -> PostgreSQL -> worker -> LangGraph -> transcript + lead in PostgreSQL.
- `tests/test_privacy.py` (34 lines, since week 4, 2 test functions): Adopt #17: phone numbers in a transcript never reach the cloud model (extraction needs none).
- `tests/test_speech_gate.py` (27 lines, since week 4, 2 test functions): The speech gate before ASR: real Silero VAD on a beep and on a real note.
- `tests/test_spelling.py` (30 lines, since week 4, 2 test functions): Spelling guide v0: the committed document matches the scorer's tables, and the variants we really saw in our transcripts are scored as the same word.
- `tests/test_state_mapping.py` (229 lines, since week 2, 13 test functions): Route payload <-> state mapping, and the per-step tables checked against the real graph.
- `tests/test_tasks.py` (247 lines, since week 3, 18 test functions): Task lifecycle: every (status, event) pair, retries and backoff without a database; then the `task` table and SKIP LOCKED claiming on real PostgreSQL with two workers at once.
- `tests/test_transcribe.py` (118 lines, since week 2, 9 test functions): Faster-Whisper decoding: device choice (pure), then real decodes on CPU and on the GPU.
- `tests/test_voice_graph.py` (368 lines, since week 4, 17 test functions): The voice path through LangGraph with fake models: routing, retries, crash-resume, the worker.
- `tests/test_wer.py` (132 lines, since week 3, 11 test functions): WER/CER on hand-counted examples, the normaliser, the vocab prompt against Whisper's real tokenizer, and the eval script end to end (pipeline only: a synthetic voice proves the plumbing, never accuracy).
- `tests/test_workflow.py` (126 lines, since week 1, 12 test functions): (no docstring)

## Other

- **`backend/ai/gemini.py`** (182 lines, since week 4): Gemini over plain REST (generateContent): audio transcription and JSON-schema output. Why: RATIONALE C4.
  - `class ModelError`: A model call failed
  - `class CallMeta`: What one call cost: for the run timeline and the evaluation tables
  - `audio_part(path)`: An inline audio part
  - `generate(settings, parts, model, thinking, timeout_s)`: Plain text answer
  - `generate_json(settings, parts, schema, model, thinking, timeout_s)`: An answer forced into `schema` (responseJsonSchema)
- **`backend/ai/ollama.py`** (71 lines, since week 4): Local LLM through Ollama's /api/chat with a JSON schema (`format`), thinking off.
  - `chat_json(settings, system, user, schema, model, timeout_s)`: One structured answer from the local model (cold start can take ~10 s to load it)
- **`backend/extract/lead.py`** (329 lines, since week 4): Transcript -> structured property lead, with a confidence per field that we compute ourselves.
  - `class MessageType`: What kind of message a note is
  - `class LeadIntent`: Who the client is: buyer, seller, tenant or landlord
  - `class Kind`: Property type, in the database's four kinds
  - `class Evidence`: The exact words a field was read from
  - `class ExtractedPropertyLead`: What the model must return
  - `schema()`: JSON schema both providers accept: plain types, enums, nullable via type lists
  - `class Extraction`: A checked lead with our confidence, reasons, cost and the tries made
  - `describe(fields)`: The one-line summary of a lead, written from its checked fields (never the model's own sentence: a live run said "budget of 30 crore" while the checked price was 3 crore)
  - `score(lead, transcript)`: Per-field confidence 0..1 from checks we can explain (see module docstring)
  - `mask_phones(text)`: Replace phone numbers before text leaves the PC (adopt #17); extraction never needs them
  - `extract(settings, transcript, providers)`: Try each provider in order; the first valid answer wins
- **`backend/extract/numbers.py`** (219 lines, since week 4): Spoken Roman-Urdu amounts and areas -> numbers (converter v1; PLAN W6/W7 pulled into week 4).
  - `parse_amount(text)`: Rupees said in `text` ("ek lakh pachaas hazar" -> 150000), or None if no amount
  - `parse_area(text)`: Area in marla ("ek kanal" -> 20.0, "aath marla" -> 8.0), or None if no area unit
- **`frontend/next.config.ts`** (15 lines, since week 1): No node_modules in this folder. Next/Turbopack find the repo-root package-lock.json, treat the repo root as the workspace root, and resolve every package from there.

## Undocumented (to fix)

- Nothing: every module and public function has a docstring.
