# PLAN.md — 32-week checklist

Source of truth: `DealersFlow_AI_32-Week_Master_Project_Plan_v2.docx` (Nov 2026 revision).
W = Waleed, Rh = Rehan, Rm = Rehman, U = Umer, All = everyone. Tick a box only after
`weekctl verify N` passes. Gates are in **bold**. Lahore first; other cities only after the w28 gate.
Work finished before its week is marked on its item, with the test that proves it:
`{done w03 | tests/x.py}` (whole item) or `{part w03: what is done | tests/y.py::test_z}`.
`weekctl progress` re-runs those proofs (verify does too); a failing proof means not done.

## Phase 1 — Semester 1: data, baselines, voice dataset, core workflow

### Month 1 — foundations
- [x] **W1 scaffolding + config engine** — W: FastAPI skeleton, Pydantic-Settings + .env local/cloud switch, git workflow, GPU/CUDA/PyTorch check · Rh: LangGraph state/persistence/interrupt prototype + shared state contract · Rm: Next.js 16 + Tailwind 4 layout shell · U: FFmpeg 16 kHz mono WAV for .ogg/.mp3/.m4a/.webm · integrated launcher + smoke
- [x] W2 DB layer — W: schema.sql (enums, inventory, market_listings, B-tree, no agent name/phone) + docker compose verified · Rh: route payload <-> state mapping, per-step state tables · Rm: Cyber-Glass design system · U: Faster-Whisper CPU+GPU decode; agree record fields with Rh
- [x] W3 async pool + speech baseline — W: async SQLAlchemy 2 + asyncpg pool · Rh: task-lifecycle queue schemas · Rm: Web Audio visualizer + mic recorder · U: Roman-Urdu vocab prompt, first baseline WER (measured 6 Dec on 15 real notes: best Whisper 0.341)
- [ ] W4 scraping rules + prototype + VAD (all done except the scrape prototype: blocked by portal terms, DECISIONS 40) — W: robots/terms review, Playwright prototype ~500 Lahore listings, EXPLAIN ANALYZE · Rh: validators for incomplete records, malformed-scrape error contract · Rm: 60 FPS WebGL canvas, Inventory skeleton · U: Silero VAD tuning, spelling guide v0

### Month 2 — Lahore dataset, inflation, converters
- [ ] W5 crawl at scale (15k+ target) — W: Zameen/OLX weekly crawls, masked descriptions, no agent data · Rh: dead-letter retries {part w03: retries with backoff, final 'failed' state | tests/test_tasks.py::test_three_failures_walk_the_whole_retry_path; tests/test_tasks.py::test_failed_job_is_not_claimable_until_its_backoff_ends} · Rm: Lead Intake tabs · U: ExtractedPropertyLead schema w/ per-field confidence {done w04 | tests/test_extract.py}, spelling guide v1 {part w04: v0 generated from the scorer's tables | tests/test_spelling.py}
- [ ] W6 public datasets + inflation — W: 4 Kaggle sets (note research-only licence), unit mapping, price_adjusted via Zameen Index, fill-rate report · Rh: workflow test plan + pytest harness · Rm: inventory card · U: spoken price converter v1 (lac/crore/arab/dedh/dhayi/sawa) {done w04 | tests/test_numbers.py::test_amounts}
- [ ] W7 cleaning + land converter — W: cross-portal dedup, flag booking/installment/outliers (log every drop) · Rh: converter test list + exact-match runner · Rm: city/transaction filter tabs · U: marla/kanal/gaz with per-society marla (225 vs 272.25 sq ft) {part w04: marla/kanal/gaz/sq ft at 225 sq ft; per-society size left | tests/test_numbers.py::test_areas}
- [ ] **W8 dataset v1 freeze** — W: data card, time split (old->train, 2nd newest->stop, newest->test), reserved fresh set, hashed dataset versions, crawler scheduler/circuit breaker/offline CSV · Rh: audio upload -> threadpool worker + queue tracking {done w04 | tests/test_voice_graph.py; tests/test_pipeline_e2e.py} · Rm: mic -> voice endpoint {done w03 | tests/test_intake_contract.py} · U: CUDA->CPU fallback {part w03: at load time when no usable GPU; not mid-run | tests/test_transcribe.py::test_gpu_without_cublas_counts_as_no_gpu}, FFmpeg->VAD->Whisper->normalizer end to end {done w04 | tests/test_extract.py::test_asr_chain_falls_back_to_whisper; tests/test_pipeline_e2e.py}

### Month 3 — price baselines, voice dataset, extraction, matching
- [ ] W9 features + first CatBoost + recording scripts — W: features (log area, beds/baths + plot flag, months since 2020-01, index), CatBoost ordered TS, log target · Rh: recording protocol, consent, manifest format · Rm: recording tracker page · U: ~300 scripts, spelling guide v2
- [ ] W10 tree baselines + recording round 1 — W: CatBoost MultiQuantile, XGBoost, LightGBM, Extra Trees on one split; experiment tracking (config/seed/data version/metrics, 1-command repro) · Rh: 500-message labelling tool (2 labellers + tiebreak) · Rm: price on cards · U: extraction prompts + validators v1 (Qwen/Gemini) {done w04 | tests/test_extract.py; tests/test_voice_graph.py::test_lead_validators_flag_nonsense}, EmbeddingGemma singleton · All: ~40 quiet notes each via WhatsApp
- [ ] W11 dataset option comparison + round 2 — W: Option A/B/combined; inflation vs month feature vs recent window, keep lowest newest-month error · Rh: sample 300 real descriptions, double labelling · Rm: intake review screen {done w04 | tests/test_pipeline_e2e.py::test_a_note_goes_all_the_way_to_a_confirmed_lead_and_a_draft} · U: 200 buyer requests, Roman-Urdu normalizer · All: noisy + ~15 unscripted notes each
- [ ] **W12 conformal baselines + valuation API + voice train set** — W: conformal ranges + newest-month coverage, valuation API (estimate, 80% range, flag), benchmark report v1, audio manifest + loader, model registry v1 · Rh: CPU/GPU latency, per-field accuracy runner · Rm: View Analysis modal · U: 768-d embedding backfill, transcripts vs spelling guide · All: transcripts + first labelling pass

### Month 4 — price network v1, orchestration, mid-term
- [ ] W13 network v1 + graph + matching filter — W: embeddings (society/phase/type, phase added to society, ~5% society dropout), 2-3 residual blocks x128 · Rh: full graph nodes + PostgresSaver every step {part w04: transcribe/extract/validate/save/review/draft on PostgresSaver; price and match nodes left | tests/test_voice_graph.py} · Rm: progress indicators, Matchmaker layout · U: SQL filter + HNSW, never cross-city
- [ ] W14 range head + routing + match score — W: median + two positive gaps, pinball loss (10/50/90) · Rh: conditional routing with retry limits {done w04 | tests/test_voice_graph.py::test_a_short_outage_is_retried_inside_the_node; tests/test_voice_graph.py::test_worker_requeues_with_backoff_then_resumes_from_the_checkpoint} · Rm: error toasts · U: match score (similarity + budget/size fit), validation retries (<=2)
- [ ] W15 network vs baselines + approval gate — W: fair comparison table, review/state endpoints · Rh: interrupt/resume hours later · Rm: Dealer Review screen · U: 50 buyer-request test set, MSISDN 923XX, first extraction accuracy
- [ ] **W16 mid-term defense** — working prototype voice/chat -> reviewed record -> price range -> match -> approved draft; docs submitted

## Phase 2 — Semester 2: speech model, capture, scouting, evaluation

### Month 5 — Whisper fine-tuning, extension, chat capture
- [ ] W17 fine-tune pipeline + MV3 extension — W: Whisper-small fine-tune (AMP, speaker-aware split, early stop) · Rh: extension->backend schema, batch chat endpoint · Rm: MV3 popup + content script, read-only capture · U: WA Web parser, MUSAN/speed augmentation · All: recruit 8+ outside speakers
- [ ] W18 sweeps + chat dissector — W: LR/epochs/noise/speed sweeps · Rh: multi-lead orchestration, no duplicates · Rm: chat capture tab · U: chit-chat filter
- [ ] W19 LoRA vs full + chat accuracy — W: large-v3-turbo LoRA vs full FT · Rh: dissector on 50+ mixed messages · Rm: sender/phone confirm + chat review · U: chat extraction accuracy fixes
- [ ] W20 best speech model in Faster-Whisper — W: CTranslate2 convert, registry promotion rule (auto base fallback), latency · Rh: scouting subgraph design · Rm: audio playback/transcript view, Scout workspace start · U: outside-set labels, WER/CER/field-accuracy harness {part w04: WER/CER + field accuracy against hand labels (scripts/extract_eval.py, e2e_eval.py); outside-set labels left | tests/test_wer.py; tests/test_extract.py::test_field_rules} · All: ~100 outside notes

### Month 6 — speech eval, scouting, drafts
- [ ] **W21 five-setup speech eval** — base+prompt, +normalizer, fine-tuned, fine-tuned+normalizer, cloud reference; ship rule: FT only if it beats base on field accuracy · Rh: scouting steps + circuit breaker · Rm: Scout Findings · U: field + extraction accuracy on voice
- [ ] W22 network ablations + scouting reliability — W: embedding size, phase sharing, dropout rate, time encoding · Rh: simulated 403/layout changes, no-match -> scouting · Rm: inventory + scouted together · U: query builder, liveness, fit scoring
- [ ] W23 remaining ablations + calibration + drafts — W: one-hot + no-time variants, CQR to ~80% · Rh: per-match draft, percent-encoded wa.me, dealer presses send · Rm: draft editor + open-in-WhatsApp · U: phone sanitization 15+ edge cases
- [ ] **W24 final price model** — W: CatBoost+network blend + recalibration, registry with CatBoost fallback, society-vector plot, ms CPU serving, fresh newest-month crawl · Rh: 50 scouting runs · Rm: Android (Edge/Kiwi) test · U: tune match score, 50-request test

## Final phase — evaluation, hardening, packaging, viva
- [ ] **W25 final price + extraction results** — target 10–15% median error, 75–85% coverage on newest month · Rh: scripted workflow cases (long pause, rejected, failed extraction) · Rm: model name/range/flag explanation, a11y pass · U: 500-message accuracy, 200+ converter list
- [ ] W26 drift + refresh + eval service — W: drift check -> retrain trigger, dataset refresh as new version, eval/model-health API + command · Rh: one command reruns every test · Rm: health indicator, results page · U: error analysis, zero wrong-city
- [ ] W27 security — W: payload/rate limits, SQLi probes · Rh: prompt-injection tests · Rm: input sanitization, read-only extension permissions · U: adversarial text, long/noisy audio, memory profile
- [ ] **W28 multi-city go/no-go** — only if every Lahore eval is done; else fixes · Rh: 15 back-to-back cycles, no model reloads · Rm: city pills, bundle + WebGL cleanup · U: society dictionary for new city
- [ ] W29 cross-device — W: setup script, low-RAM test · Rh: sequential model queue + API fallback · Rm: responsive + Android extension · U: Gemini fallback on no-GPU machine
- [ ] **W30 demo fixtures + feature freeze**
- [ ] W31 thesis + defense Q&A guide
- [ ] **W32 code freeze, tag v1.0.0-release, viva**

## Contingency (from the plan, always honoured)
Network loses -> report CatBoost/blend + ablations. Fine-tune loses -> base Whisper + normalizer,
explain why. Scrape < 15k -> add inflation-adjusted public data if it tests better. No accuracy
claim for an untested city. No auto-send. No AI-generated listings in datasets.
