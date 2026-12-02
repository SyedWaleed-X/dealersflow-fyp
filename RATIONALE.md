# RATIONALE.md: why every technology and method, with sources

This file answers one question for each part of DealersFlow.AI: **why this, and not the
alternatives?** It is the current state of the stack and is re-checked every week. The dated
history of changes lives in DECISIONS.md; each week's plan-versus-better thinking lives in
`week_NN/BRIEF.md`.

## How an entry is written

Every entry has these lines, in this order:
- **Use:** what we picked.
- **Compared:** every serious alternative, **how** it was compared (which search, which paper or
  benchmark, which run of ours) and **what each one showed**, written as evidence, for example:
  "Searched X and read Y: Y reports A=0.53 vs B=0.50 WER on code-switched Urdu. Ran both on our
  notes: A 0.71 s, B 1.9 s. So A." Never "it has good docs" or "it is popular".
- **Why it won:** the deciding reason in one or two lines, following from the comparison.
- **Hard questions:** the 3-5 hardest questions we asked ourselves about this choice, each
  answered in one or two lines with evidence: "why not X?", "what if it fails / the service
  disappears / the laptop has no GPU?", "what does it cost (money, RAM, time)?", "where is it weak?",
  "what result would make us switch?". Weaknesses are written plainly, not hidden.
- **If it fails:** the fallback, and the trigger (a number or event) that makes us switch.
- **Our evidence:** our own runs, with numbers and the week.
- **Sources:** primary only (papers, specifications, official docs, release notes, package
  source), each one actually opened. Vendor claims are labelled "vendor claim".
- **Verdict:** keep / reconsider / replace, and the date last checked.

**Rules.** A new technology gets its entry, with its comparison, before it gets code. Each week the
agent re-checks the entries for everything it touches that week (new versions, newer rivals,
broken links) and updates the date. If our own numbers contradict a source, our numbers win and
both are written down. "Not confirmed" is said out loud.

**How we decide.** The goal is the best decision, not a defence of the first idea. Before writing
an entry, try to knock the choice down: what else could do this job, what happens if it breaks or
the PC is weak, what it costs, where it is weak, and what result would make us switch. If an
answer shows a better option, we change the decision; the entry then records why. Write so the
file stands on its own: simple words, terms explained the first time, numbers with units, dates
and hardware, and whether each part is built (week) or planned (week). Anyone reading only this
file should understand what we built and why. Older entries without **Hard questions** / **If it
fails** get them the next time their week touches them.

**Last full review:** 2 December 2026 (week 2): three independent source checks, every citation
opened on that date.

## The system in one page

DealersFlow.AI is a WhatsApp-first CRM for property dealers in Lahore (BSSE final-year project,
GIFT University, 32 weeks). A lead arrives as a WhatsApp voice note or chat. The pipeline:
1. **Ingest:** the dealer's own browser extension on WhatsApp Web reads the open chat (A2), or a
   voice note is uploaded. Audio is normalised by FFmpeg to 16 kHz mono WAV (B1, built week 1).
2. **Transcribe:** Whisper large-v3-turbo through faster-whisper, GPU float16 or CPU int8 picked
   automatically (B2-B3, built week 2), later fine-tuned on our own Roman-Urdu voice notes (B5).
3. **Extract:** an LLM (local Qwen via Ollama, Gemini in the cloud) fills a fixed lead schema:
   area, plot size, budget, intent (C1-C2).
4. **Price:** our own PyTorch network gives a price with an 80% range from conformal prediction,
   compared fairly to tree baselines (E1-E6).
5. **Match:** SQL filters then pgvector similarity over listing embeddings (D1-D2).
6. **Draft:** a reply is written and shown to the dealer; the dealer reviews it and presses send
   in WhatsApp through a click-to-chat link. The system never sends anything itself (A1).
The workflow is a LangGraph graph that pauses for the dealer's approval (G2); the backend is
FastAPI + PostgreSQL 17 + pgvector (G1, G3); the dashboard is Next.js (H1). Every part runs on a
GPU PC (RTX 3060) and on a CPU-only laptop with zero setup; only speed and model size change
(B3, C1, G4, I3). Research contributions: the price network with calibrated ranges, and the
fine-tuned Whisper, each measured against baselines on held-out data.

## Contents
- [A. Product boundaries](#a-product-boundaries) · [B. Speech](#b-speech-pipeline) ·
  [C. Extraction LLMs](#c-extraction-llms) · [D. Matching](#d-matching) ·
  [E. Price model](#e-price-model) · [F. Data documentation](#f-data-documentation-and-formats) ·
  [G. Backend and workflow](#g-backend-and-workflow) · [H. Frontend](#h-frontend-and-accessibility) ·
  [I. Engineering tools](#i-engineering-tools)
- [Adopt list from the 2 Dec 2026 review](#adopt-list-from-the-2-dec-2026-review)

## Adopt list from the 2 Dec 2026 review

Changes the comparisons below say we should make. Each lands in the week shown and moves into
its entry once built and measured.

| # | Change | Entry | Week |
|---|---|---|---|
| 1 | Add TabM (or RealMLP) as an extra price baseline next to CatBoost | E2 | 10 |
| 2 | Sort the 10/50/90 outputs (no quantile crossing); report the interval score | E4 | 14 |
| 3 | Calibrate on the latest pre-test month; recency-weighted conformal as an ablation | E5 | 12, 23 |
| 4 | Rolling-origin evaluation (several newest-month folds), not one test month | E6 | 12 |
| 5 | Meta Omnilingual ASR (`urd_Latn`) as a second speech baseline; test on UrduSpeech's code-switched set | B2 | 3, 21 |
| 6 | DoRA as a third fine-tuning arm, several seeds | B5 | 19 |
| 7 | `qwen3.5:2b` vs `qwen3:1.7b` on field accuracy for CPU-only laptops | C1 | 10 |
| 8 | Re-check the Gemini model ID and SDK field (`response_format`) before cloud extraction | C2 | 10 |
| 9 | EmbeddingGemma task prompts (`task: search result | query:` / `title: ... | text:`) | D1 | 12 |
| 10 | pgvector `hnsw.iterative_scan` for filtered queries | D2 | 13 |
| 11 | Extension built with the four safeguards in A2, plus an in-product notice | A2 | 17-19 |
| 12 | Extension on mobile: spike Firefox + Edge on Android (desktop site), iPhone best-effort; one cross-browser build | A2 | 17 |

## A. Product boundaries

**A1. The dealer presses send; we only prepare a click-to-chat link.**
- **Use:** `https://wa.me/<number>?text=<urlencoded>` handed to the dealer.
- **Compared:** (1) wa.me click-to-chat: read WhatsApp's help page, it is the official way to open
  a chat with prefilled text. (2) Sending automatically from our server: read the Terms of Service
  (Acceptable Use) and Business Messaging Policy, which forbid automated or bulk messaging without
  permission and require opt-in. (3) WhatsApp Business Cloud API: allowed, but needs a business
  account, opt-in and paid templates per conversation; too heavy for a single dealer's phone.
- **Why it won:** the only option that is both allowed and keeps a human check before any price
  goes out.
- **Sources:** https://faq.whatsapp.com/5913398998672934/ ;
  https://www.whatsapp.com/legal/terms-of-service ; https://whatsappbusiness.com/policy/
- **Verdict (2 Dec 2026):** keep.

**A2. The browser extension for WhatsApp Web is a required deliverable (weeks 17-19), on desktop and mobile, built safely.**
- **Use:** a Manifest V3 extension the dealer installs and starts on their own WhatsApp Web
  session, which reads the open chat and sends it to our backend for extraction. It must work,
  on desktop (Chrome, Edge, Firefox) and on Android phones (Firefox and Edge). One codebase builds
  every browser's package (a cross-browser build tool such as WXT, to be compared in week 17).
- **Compared:** (1) MV2 vs MV3: Chrome's deprecation timeline shows MV2 disabled since Chrome 138
  (July 2025), so MV3 is the only option. (2) Reading WhatsApp Web vs the Business Cloud API: the
  API is sanctioned but only receives messages sent to a registered business number, not a
  dealer's existing personal chats and groups, which is the whole point of the feature. (3) Risk
  check: read WhatsApp's Terms of Service; they forbid access "through automated or other means"
  without permission and unauthorised data collection, and no clause mentions extensions, so the
  feature sits in a grey area that we have to manage rather than ignore. (4) Mobile, searched
  2 Dec 2026: Firefox for Android installs add-ons from addons.mozilla.org, and an existing add-on
  (WhatsApp Web Mobile Adapter, v0.2.5, Feb 2026) shows WhatsApp Web runs in a phone browser once
  it is asked for the desktop site (otherwise WhatsApp redirects to web.whatsapp.com/mobile). Edge
  for Android has had an extension store since March 2025, but a curated one: getting our own
  extension onto it is not confirmed. iPhone: Safari extensions need a native app wrapper and an
  Apple developer account; the Orion browser loads some extensions. Not confirmed, spike in week 17.
- **Why it won:** dealers' leads already live in their WhatsApp chats; only an extension on their
  own session can read them.
- **Hard questions:**
  - *Why not just the official WhatsApp Business Cloud API?* It only sees messages sent to a
    registered business number from now on, not the dealer's existing personal chats and groups.
    It is the better route for new business-number traffic and is a candidate addition later.
  - *What if WhatsApp changes its page and the extension breaks?* It reads the page, so it can.
    Selectors live in one file with a test against a saved page snapshot, and a failed read
    tells the dealer "couldn't read this chat" instead of sending wrong data; voice-note upload
    keeps working regardless.
  - *Is this against WhatsApp's terms?* It is a grey area (comparison 3); the four safeguards
    keep it to what the dealer could do by hand: read their own open chat, on request.
  - *Does it work on a phone?* Android through Firefox (and Edge where the store allows it) with
    the desktop site; iPhone is best-effort. Proven only by a real phone run in week 17-19.
- **If it fails:** voice notes and chats can still be uploaded or shared into the dashboard by
  hand; switch the mobile route to Android's share-to-app (a web app share target) if no mobile
  browser can run the extension in the week 17 spike.
- **The four safeguards:** (a) user-started only: nothing runs until the dealer clicks; (b)
  read-only: no clicking, typing or sending inside WhatsApp, ever; (c) only the chat the dealer
  has open, no background crawling or bulk export; (d) data goes only to the dealer's own backend,
  with agent phone numbers handled per A3. Plus a notice in the extension popup saying what it
  reads. These safeguards are tested in week 27 (security).
- **Sources:** https://developer.chrome.com/docs/extensions/develop/migrate/what-is-mv3 ;
  https://developer.chrome.com/docs/extensions/develop/migrate/mv2-deprecation-timeline ;
  https://www.whatsapp.com/legal/terms-of-service ;
  https://addons.mozilla.org/en-US/android/addon/wa-web-mobile-adapter/ ;
  https://www.androidauthority.com/microsoft-edge-extensions-android-3535402 (news report, not
  vendor documentation; re-check against Microsoft's docs in week 17)
- **Verdict:** keep as a required feature; the terms risk is written openly in the report, together
  with the safeguards above that keep it in check.

**A3. Polite scraping, and robots.txt is not permission.**
- **Use:** robots.txt checked and respected, low request rate, each portal's terms read, no agent
  names or phone numbers stored (no column for them; a CHECK refuses mobile numbers in text).
- **Compared:** robots-only compliance vs robots plus portal terms plus data minimisation. Read RFC
  9309: it says robots rules "are not a form of access authorization", so robots alone is not
  enough.
- **Why it won:** the stricter option is the only defensible one.
- **Sources:** RFC 9309 (2022), https://www.rfc-editor.org/rfc/rfc9309
- **Verdict:** keep.

**A4. Privacy law.** Searched for Pakistan's data protection status: the Personal Data Protection
Bill (2023) is not enacted as of late 2026 and PECA 2016 applies. We follow data minimisation
anyway. **Sources:**
https://chambers.com/practice-guides/guides/data-protection-privacy-2026/pakistan/law-and-practice ;
https://www.dawn.com/news/2011804 . **Verdict:** re-check before the final report.

## B. Speech pipeline

**B1. FFmpeg to 16 kHz mono 16-bit WAV.**
- **Compared:** converting once up front vs letting each model resample. Whisper and Silero VAD
  both expect 16 kHz mono, so one conversion means every later stage sees one known format.
- **Our evidence:** week 1, 7 input formats converted and header-checked, 16 tests.
- **Verdict:** keep.

**B2. Whisper large-v3-turbo as the base model.**
- **Compared:**
  - Whisper: read the paper (robust zero-shot from 680k hours) and the turbo model card (4 of 32
    decoder layers kept, "way faster" with minor loss, larger loss on some languages).
  - Meta Omnilingual ASR: read its repo; `lang_ids.py` lists `urd_Latn` (Roman Urdu) and the 1B
    model needs about 6 GB, so it fits our GPU.
  - Qwen3-ASR: read the paper; 30 languages, no Urdu, so out.
  - NVIDIA Canary-1B-v2 / Parakeet: read the paper; 25 European languages only, so out.
  - Head to head on our kind of audio: UrduSpeech (2026) reports on code-switched Urdu WER 0.532
    for Whisper-large-v3 and 0.499 for OmniASR-LLM-1B (Gemini-2.5-Pro 0.028 as a cloud
    reference), and notes Whisper writes English words in Urdu script.
- **Why it won (for now):** Whisper is the model we can fine-tune well on our hardware with a
  mature runtime (B3); Omnilingual is close on raw WER and natively supports Roman Urdu, so it
  becomes a second baseline and the winner is decided on our own notes, not on papers.
- **Our evidence (week 2, 3 TTS notes of about 6 s, speed only):** turbo GPU fp16 0.68-0.72 s per
  note (RTF about 0.12), CPU int8 about 25 s (RTF about 4.3). TTS says nothing about accuracy.
- **Sources:** Radford et al., ICML 2023, arXiv:2212.04356 ;
  https://huggingface.co/openai/whisper-large-v3-turbo ; Keren et al., arXiv:2511.09690 ;
  Qwen3-ASR, arXiv:2601.21337 ; Canary-1B-v2/Parakeet, arXiv:2509.14128 ; ul Haq et al.,
  UrduSpeech, arXiv:2605.17846
- **Verdict:** keep; add Omnilingual as baseline (adopt #5).

**B3. faster-whisper on CTranslate2: float16 on GPU, int8 on CPU.**
- **Compared:** faster-whisper vs the original openai-whisper package. Their published benchmark
  (vendor claim, large-v2 on an RTX 3070 Ti, 13 min of audio): openai-whisper fp16 2m23s,
  faster-whisper fp16 1m03s, int8 59s, batched 16-17s; on CPU, small model fp32 6m58s vs int8
  1m42s. Then measured ourselves (below).
- **Why it won:** same weights, several times faster, and int8 makes CPU laptops usable.
- **Our evidence (week 2):** Whisper small on the same 3 notes, CPU int8 5.6-5.8 s vs GPU fp16
  0.36-0.42 s (about 14x); turbo about 36x. 11 tests including a real float16 GPU decode.
  Found and fixed: CTranslate2 needs CUDA 12 cuBLAS (`nvidia-cublas-cu12`), and PyAV 19 broke
  faster-whisper 1.2.1 (pinned `av<19`). A visible GPU without cuBLAS 12 now counts as no GPU
  (found by the fresh-laptop test, 2 Dec 2026), so auto mode falls back to CPU instead of crashing.
- **Sources:** https://github.com/SYSTRAN/faster-whisper (v1.2.1) ;
  https://github.com/OpenNMT/CTranslate2 (v4.9.1)
- **Verdict:** keep; benchmark `BatchedInferencePipeline` in week 8.

**B4. Silero VAD (week 4).**
- **Compared:** Silero vs no VAD vs a torch-based VAD package. Read the repo: under 1 ms per 30 ms
  chunk on one CPU thread, about 2 MB, and already inside faster-whisper (`vad_filter=True`), so
  no extra torch install on laptops.
- **Why it won:** the cheapest option that removes silence before decoding.
- **Sources:** https://github.com/snakers4/silero-vad (v6.3; MIT per its LICENSE file, which we
  cite over a conflicting badge on the page).
- **Verdict:** keep; tune thresholds on real notes in week 4.

**B5. Fine-tuning: full vs LoRA vs DoRA (weeks 17-19).**
- **Compared:** read Qian et al. (Interspeech 2024): full fine-tuning gives the best accuracy on
  a new language but damages the others; LoRA protects them but is weaker. Read Imam et al.
  (AfricaNLP 2026, Whisper-small, 10 h): DoRA with about 4M trained parameters 22.0% WER vs full
  fine-tuning 22.1%, within seed noise.
- **Why it won:** no paper settles it for Roman Urdu, so we run all three arms on our data with
  several seeds and pick by field accuracy.
- **Sources:** Hu et al., ICLR 2022, arXiv:2106.09685 ; Qian et al., arXiv:2407.06800 ; Imam et
  al., doi:10.18653/v1/2026.africanlp-main.19
- **Verdict:** keep the comparison, add DoRA (adopt #6).

**B6. Augmentation: MUSAN noise + speed perturbation (week 17).**
- **Compared:** read Ko et al. (Interspeech 2015): speed factors 0.9/1.0/1.1 gave 4.3% average
  relative WER improvement across four tasks; MUSAN is the standard free noise set (CC BY 4.0).
- **Sources:** Snyder, Chen, Povey, arXiv:1510.08484, https://www.openslr.org/17/ ; Ko et al.,
  doi:10.21437/Interspeech.2015-711
- **Verdict:** keep.

**B7. Metrics: WER, CER and field accuracy, after normalisation.**
- **Compared:** WER alone vs WER + CER + field accuracy. Read Morris et al. (2004): WER is a poor
  measure of how much information gets through. Read Rafae et al. and the Dakshina dataset:
  Roman Urdu has no standard spelling, so the same word scores as an error unless normalised.
- **Why it won:** we normalise reference and hypothesis, report CER, and judge the product by
  field accuracy (price, area, society right?).
- **Sources:** doi:10.21437/Interspeech.2004-668 ; https://aclanthology.org/2020.lrec-1.294 ;
  arXiv:2004.00088 ; arXiv:2503.21530
- **Verdict:** keep.

## C. Extraction LLMs

**C1. Local Qwen through Ollama, schema-constrained.**
- **Compared:** (1) local Qwen3.5 9B on the RTX 3060 vs (2) cloud only vs (3) free-text prompting
  with regex parsing. Read the Qwen3.5-9B model card (Apache-2.0, Feb 2026, 201 languages; no
  Qwen3.5 technical report found, so the Qwen3 report is cited for the family) and Ollama's
  structured-output docs (`format` takes the Pydantic JSON schema; temperature 0 recommended).
  Cloud-only was ruled out by our week-1 Gemini 503s.
- **Why it won:** local, private, works offline, and schema-constrained output plugs straight into
  our Pydantic validation.
- **Sources:** arXiv:2505.09388 ; https://huggingface.co/Qwen/Qwen3.5-9B ;
  https://docs.ollama.com/capabilities/structured-outputs
- **Verdict:** keep 9b; measure `qwen3.5:2b` vs `qwen3:1.7b` (adopt #7).

**C2. Gemini as the cloud fallback.**
- **Compared:** read the Gemini models and structured-output pages as served on 2 Dec 2026: they
  list Gemini 4 models and stable 3.x Flash models, route retired 2.x IDs elsewhere, and take the
  schema in `response_format`. Same Pydantic contract as C1.
- **Why it won:** strongest cloud option with the same schema contract; never the only path.
- **Sources:** https://aistudio.google.com/docs/structured-output ;
  https://aistudio.google.com/docs/models
- **Verdict:** keep as fallback; re-check IDs (adopt #8).

## D. Matching

**D1. EmbeddingGemma, 768-d.**
- **Compared:** EmbeddingGemma vs Qwen3-Embedding-0.6B. Read the EmbeddingGemma paper and card:
  about 300M parameters, 100+ languages, multilingual MTEB mean 61.15, Matryoshka truncation to
  512/256/128, needs task prompts. Read the Qwen3-Embedding paper: up to 1024-d, but its
  multilingual score could not be confirmed consistently (two sources disagree).
- **Why it won:** half the size, CPU-friendly, confirmed scores.
- **Sources:** arXiv:2509.20354 ; https://gemma.ai/models/embeddinggemma/model-card-v1/ ;
  arXiv:2506.05176
- **Verdict:** keep; use task prompts (adopt #9).

**D2. PostgreSQL + pgvector HNSW, after a SQL filter.**
- **Compared:** pgvector vs a separate vector database (Qdrant). Read a published benchmark (vendor
  claim, its authors say they are biased towards Postgres): on 50M 768-d vectors at 99% recall,
  pgvector + pgvectorscale 471.57 QPS vs Qdrant 41.47, Qdrant better tail latency and 3x faster
  index build. Our corpus is tens of thousands of rows, so either is fast; one database for
  listings, leads, checkpoints and vectors is simpler. Read the pgvector docs and found a trap:
  WHERE filters apply after the index scan, so a filtered query can return too few rows; since
  0.8.0 `hnsw.iterative_scan` fixes it.
- **Why it won:** one database, no extra service, and the filter-first matching we need.
- **Our evidence (week 2):** `embedding vector(768)` + HNSW cosine index; a test runs a real
  nearest-neighbour query and refuses a wrong-sized vector.
- **Sources:** Malkov & Yashunin, IEEE TPAMI 2020, arXiv:1603.09320 ;
  https://github.com/pgvector/pgvector ; https://www.tigerdata.com/blog/pgvector-vs-qdrant
- **Verdict:** keep; iterative scan (adopt #10).

## E. Price model

**E1. Hedonic framing, log-price target.** Compared plain price regression with the hedonic view
(Rosen 1974: price is the sum of implicit prices of attributes); the hedonic view tells us which
features matter and why a log target fits multiplicative price effects. **Source:**
doi:10.1086/260169 . **Verdict:** keep.

**E2. Tree baselines first, then our own network.**
- **Use:** CatBoost, XGBoost, LightGBM, Extra Trees; then a PyTorch MLP with entity embeddings and
  2-3 residual blocks.
- **Compared:** read Grinsztajn et al. 2022 (trees beat deep nets at about 10K rows), Gorishniy et
  al. 2021 (a ResNet-MLP is a strong deep baseline, no universal winner), TabArena 2025 (GBDTs
  "still strong contenders"; deep models catch up with bigger budgets and ensembling; IID data
  only), and TabReD 2025 (time-split industrial data, the closest to ours: MLP with embeddings and
  GBDTs on top, and time splits change rankings). Also read TabM, RealMLP and TabPFN v2/2.5
  (TabPFN-2.5's win over tuned trees is the authors' own claim; licence not confirmed).
- **Why it won:** CatBoost's ordered target statistics handle our high-cardinality society/phase
  without leakage; our MLP design matches TabReD's winners. The network is not assumed to win:
  if a baseline beats it, we report the baseline.
- **Sources:** arXiv:1706.09516 ; arXiv:1603.02754 ; Ke et al., NeurIPS 2017 ;
  doi:10.1007/s10994-006-6226-1 ; arXiv:2207.08815 ; arXiv:2106.11959 ; arXiv:2406.19380 ;
  arXiv:2506.16791 ; arXiv:2410.24210 ; arXiv:2407.04491 ; doi:10.1038/s41586-024-08328-6
- **Verdict:** keep; add TabM or RealMLP (adopt #1).

**E3. Entity embeddings + residual blocks.** Compared one-hot vs learned embeddings (Guo &
Berkhahn: embeddings generalise better on sparse high-cardinality data; preprint) and plain vs
residual MLPs (He et al.; Gorishniy et al. for tabular). Numeric embeddings for area (Gorishniy et
al. 2022) are an option to test. **Sources:** arXiv:1604.06737 ; arXiv:1512.03385 ;
arXiv:2106.11959 ; arXiv:2203.05556 . **Verdict:** keep.

**E4. Quantile heads (10/50/90) with pinball loss.** Compared a point estimate plus fixed margin
vs quantile heads (Koenker & Bassett: pinball loss estimates conditional quantiles). Found that
heads can cross (Chernozhukov et al.: sorting fixes it) and that coverage alone does not score an
interval (Gneiting & Raftery: interval score). **Sources:** Econometrica 1978 ;
doi:10.3982/ECTA7880 ; JASA 2007 . **Verdict:** keep + adopt #2.

**E5. Conformal prediction for the 80% range.**
- **Compared:** split conformal (Lei et al.) vs CQR (Romano et al.: adaptive width, shorter
  intervals on 11 datasets) vs shift-aware methods. Read that the coverage guarantee needs
  exchangeability, which our time split breaks; weighted conformal (Barber et al. 2023) bounds
  the gap under drift; adaptive conformal inference (Gibbs & Candès) fixes long-run coverage
  online.
- **Why it won:** CQR for width, plus calibration on the latest month and a recency-weighted
  ablation for drift.
- **Sources:** arXiv:1604.04173 ; arXiv:1905.03222 ; arXiv:2107.07511 ; arXiv:2106.00170 ;
  arXiv:1904.06019 ; doi:10.1214/23-AOS2276
- **Verdict:** keep + adopt #3.

**E6. Time-based split, no leakage.** Compared random vs time splits: Kaufman et al. formalise
leakage from the future; Cerqueira et al. find repeated out-of-sample holdout over several test
periods estimates best on non-stationary data; TabReD shows random splits change method rankings.
Deflator and CatBoost statistics fit on training data only. **Sources:**
doi:10.1145/2382577.2382579 ; doi:10.1007/s10994-020-05910-7 . **Verdict:** keep + adopt #4.

**E7. Mixed precision (optional).** Compared fp16 with loss scaling (Micikevicius et al.) vs bf16
(Kalamkar et al.: same range as fp32, no loss scaling). For a small MLP the gain is probably tiny;
measure before claiming. **Sources:** arXiv:1710.03740 ; arXiv:1905.12322 . **Verdict:** optional.

## F. Data documentation and formats

**F1. Datasheet, data card, model cards (weeks 8, 24).** Compared the three standard templates;
we use the datasheet questions for the dataset and model cards for each model. **Sources:**
arXiv:1803.09010 ; arXiv:2204.01075 ; arXiv:1810.03993 . **Verdict:** keep.

**F2. Parquet files, versions named by content hash.** Compared CSV vs Parquet: Parquet is
columnar and compressed with types kept. Hash-named versions are our own design (no source): the
same data always gets the same name, so every result traces to its exact data. **Sources:**
https://parquet.apache.org/docs/overview/ ;
https://arrow.apache.org/docs/python/parquet/index.html . **Verdict:** keep.

## G. Backend and workflow

**G1. FastAPI + Pydantic v2 + pydantic-settings.** Compared writing validation by hand vs
Pydantic models that also generate the OpenAPI docs (read FastAPI and Pydantic docs); settings
load from `DF_` environment variables and `.env` with a clear priority. **Sources:**
https://fastapi.tiangolo.com/ ; https://pydantic.dev/docs/validation/latest/ ;
https://pydantic.dev/docs/validation/latest/concepts/pydantic_settings/ . **Verdict:** keep.

**G2. LangGraph with interrupt() and a checkpointer.**
- **Compared:** (1) LangGraph: read the interrupts and persistence docs; `interrupt()` +
  checkpointer + same thread id resumes after a restart; SQLite for development, PostgresSaver for
  production. (2) Temporal: read its docs; durable workflows that retry crashed runs, but a
  separate server to run. (3) A hand-written state machine: we would rebuild persistence
  ourselves.
- **Why it won:** durable pause/resume with no extra server. Caveat from the docs: a resumed node
  re-runs from its start, so code before `interrupt()` must have no side effects.
- **Our evidence:** week 1, a run resumes in a new process; week 2, every node's reads and writes
  checked against the state tables.
- **Sources:** https://docs.langchain.com/oss/python/langgraph/interrupts ;
  https://docs.langchain.com/oss/python/langgraph/persistence ; https://docs.temporal.io/workflows
- **Verdict:** keep.

**G3. PostgreSQL 17 (+ pgvector), psycopg 3 for admin, SQLAlchemy 2 async + asyncpg for the app.**
- **Compared:** PostgreSQL 17 vs 18 (read the 18 release notes: async I/O, up to 3x faster reads;
  worth it later, not urgent); Docker vs a native install (ran both in week 2, same results;
  native is the default because Docker Desktop is slow on laptops); asyncpg vs psycopg async
  (both fine; psycopg 3 is what LangGraph's PostgresSaver uses).
- **Our evidence (week 2):** schema applies twice with no change; 24 DB tests pass on the native
  install and on `pgvector/pgvector:0.8.6-pg17` in Docker. Docker is optional, never required.
- **Sources:** https://www.postgresql.org/docs/release/17.0/ ;
  https://www.postgresql.org/about/news/postgresql-18-released-3142/ ;
  https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html ;
  https://magicstack.github.io/asyncpg/current/ ; https://www.psycopg.org/psycopg3/docs/
- **Verdict:** keep; follow the SQLAlchemy async caveats in week 3 (no lazy loading, one session
  per task).

**G4. Zero-setup database: yours, else native :5432, else built-in `pgembed`.**
- **Use:** `tools/devkit/database.py` picks, on every RUN_ME/RUN_TESTS: your `DF_DATABASE_URL`,
  else a PostgreSQL on localhost:5432 with pgvector, else PostgreSQL 17 + pgvector from the
  `pgembed` Python package (Apache-2.0, March 2026) in `<repo>/.pgdata`. Then the schema is applied.
- **Compared:** (1) Docker `pgvector/pgvector:0.8.6-pg17`: ran it in week 2, all 24 DB tests pass,
  but Docker Desktop runs a VM in the background and is slow on the team's laptops. (2) The
  PostgreSQL Windows installer: needs admin and does not include pgvector, which on Windows must be
  built separately. (3) `pgserver` (pip): last release June 2024 (PyPI), stale. (4) `pgembed`
  (pip): read its README and opened the wheel: PostgreSQL 17 binaries with `vector.dll` (pgvector
  0.8.2) inside, no admin; spiked it: started in 5.6 s from nothing, applied our real schema
  twice, answered a vector query. Its separate `pgembed-pgvector` add-on named in the README is
  not on PyPI (404), but pgvector is already inside the base wheel.
- **Why it won:** the only option that needs no installer, no admin and no Docker, on Windows,
  Linux and macOS, with the same PostgreSQL major version and pgvector as production.
- **Our evidence (2 Dec 2026):** week 2 integrated, this PC (native 17.11): 129 tests + smoke pass.
  Same folder with `DF_NATIVE_DB=off` (built-in 17.9, fresh `.pgdata`): 129 tests + smoke pass,
  server stopped cleanly afterwards. Hard-kill test (window closed with X): restart in 0.1 s; found
  that pgembed then never stopped the server again (dead process id kept in its handle list);
  fixed with `forget_dead_handles()` and a regression test.
- **Sources:** https://github.com/Ladybug-Memory/pgembed ; https://pypi.org/project/pgembed/ ;
  https://pypi.org/project/pgserver/
- **Verdict:** keep. Native minor version (17.11) is newer than built-in (17.9); both are
  PostgreSQL 17, and the same tests pass on both.

## H. Frontend and accessibility

**H1. Next.js 16 App Router, React 19, Tailwind CSS 4 tokens.** Read the release notes: Turbopack
is the default bundler (2-5x faster builds, vendor claim), server components by default, and
Tailwind 4 generates utilities from CSS `@theme` tokens, which is exactly how our design system
works. **Sources:** https://nextjs.org/blog/next-16 ; https://react.dev/blog/2024/12/05/react-19 ;
https://tailwindcss.com/blog/tailwindcss-v4 ; https://tailwindcss.com/docs/theme .
**Verdict:** keep.

**H2. WCAG 2.2 AA.** Read the Recommendation: text contrast 4.5:1 (1.4.3), targets at least 24x24
px (2.5.8). We go further: 40 px controls, and contrast tested with the WCAG formula on the real
token values (22 tests, week 2). **Sources:** https://www.w3.org/TR/WCAG22/ ;
https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html . **Verdict:** keep.

## I. Engineering tools

**I1. uv, one shared environment; ruff; pytest; Playwright.** Compared uv vs pip + virtualenv vs
poetry: uv replaces all of them with one lockfile (10-100x faster, vendor claim); in practice one
`uv sync` sets up any teammate's PC. ruff replaces flake8 + black + isort. Playwright runs our
headless phone-width checks. **Sources:** https://docs.astral.sh/uv/ ; https://docs.astral.sh/ruff/ ;
https://docs.pytest.org/en/stable/ ; https://playwright.dev/python/docs/intro . **Verdict:** keep.

**I3. RUN_ME sets the PC up itself: questions first, long work after, one summary.**
- **Use:** `tools/py.bat` (uv sync, only what changed) then `tools/devkit` setup: `.env` from
  `.env.example`; on PCs without the big local models a hidden Gemini key prompt, checked with
  Google (header, never the URL; 400 = invalid, asked again) and saved; one question for missing
  Node.js/FFmpeg, installed with winget, PATH refreshed in the same window; `npm ci` only when the
  lockfile changed; database chosen and schema applied (G4); then a "ready" table.
- **Compared:** (1) a README of manual steps (copy .env, paste key, install Node, Postgres): every
  step is a chance to get stuck, and teammates got stuck in week 1. (2) Docker for everything:
  slow on the laptops (G4). (3) Asking questions as each tool is reached (the week-1 behaviour):
  a long install then stops for input halfway, and a winget install needed "close and run
  again". Checked Google's API on 2 Dec 2026: a fake key gets HTTP 400 `API_KEY_INVALID`, a real
  one 200, so the check is reliable.
- **Our evidence (2 Dec 2026):** fresh clone of the public repo, no `.env`/`.venv`/
  `node_modules`/database, `DF_GPU=off` + `DF_NATIVE_DB=off`, started through `py.bat`: full
  setup + tests in about 3 minutes. It found a real bug: a GPU without cuBLAS 12 crashed speech
  decoding; fixed (CPU fallback, B3). Re-run: 127 passed, 2 skipped (GPU-only tests), typecheck
  and smoke pass, 3 min 18 s from a bare clone; a second run with everything in place took 37 s.
  11 unit tests for the setup logic, including the key never being printed.
- **Verdict:** keep; every new dependency must install itself or explain one step (AGENTS §7).

**I2. Weekly snapshot folders + one integrator.** Our own process design (no external source),
compared with plain git branches: every week is a runnable copy, each member's part runs and tests
alone, and any week can be shown and re-run on its own, which matters for a 32-week academic
project.
