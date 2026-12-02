# RATIONALE.md: why every technology and method, with sources

This file answers one question for each part of DealersFlow.AI: **why this, and not the
alternatives?** It is the current state of the stack, kept up to date every week. The dated history
of changes lives in DECISIONS.md; each week's plan-versus-better thinking lives in `week_NN/BRIEF.md`.

**Entry format.** *Use* (what we picked) · *Over* (what we compared it with) · *Why* (the reason in
one or two lines) · *Our evidence* (our own runs, with numbers) · *Sources* (primary only: papers,
specifications, official docs, release notes, package source) · *Verdict* (keep / reconsider, and
the date it was last checked).

**Rules.** Primary sources only, never a blog summary; vendor speed claims are labelled as such.
Every source was opened by a person or agent on the date given; "not confirmed" is said out loud.
A new technology gets its entry before it gets code. A planned item says the week it lands and
is re-checked then. If our own numbers contradict a source, our numbers win and both are kept.

**Last full review:** 2 December 2026 (week 2). Every source below was confirmed on that date.

## Contents
- [A. Product boundaries](#a-product-boundaries) · [B. Speech](#b-speech-pipeline) ·
  [C. Extraction LLMs](#c-extraction-llms) · [D. Matching](#d-matching) ·
  [E. Price model](#e-price-model) · [F. Data documentation](#f-data-documentation-and-formats) ·
  [G. Backend and workflow](#g-backend-and-workflow) · [H. Frontend](#h-frontend-and-accessibility) ·
  [I. Engineering tools](#i-engineering-tools)
- [Adopt list from the 2 Dec 2026 review](#adopt-list-from-the-2-dec-2026-review)

## Adopt list from the 2 Dec 2026 review

Things the source review says we should add or change. Each one lands in the week shown and
moves into its entry below once built.

| # | Change | Why (entry) | Week |
|---|---|---|---|
| 1 | Add TabM (or RealMLP) as an extra price baseline next to CatBoost | E2 | 10 |
| 2 | Sort the 10/50/90 outputs (no quantile crossing) and report the interval score | E4 | 14 |
| 3 | Recency-weighted conformal as an ablation; calibrate on the latest pre-test month | E5 | 12, 23 |
| 4 | Rolling-origin evaluation (several newest-month folds), not one test month | E6 | 12 |
| 5 | Add Meta Omnilingual ASR (`urd_Latn`) as a second speech baseline; test on UrduSpeech's code-switched set | B2 | 3, 21 |
| 6 | Add DoRA as a third fine-tuning arm, several seeds | B5 | 19 |
| 7 | Compare `qwen3.5:2b` with `qwen3:1.7b` on field accuracy for CPU-only laptops | C1 | 10 |
| 8 | Re-check the Gemini model ID and SDK field (`response_format`) before cloud extraction | C2 | 10 |
| 9 | EmbeddingGemma task prompts (`task: search result | query:` / `title: ... | text:`) | D1 | 12 |
| 10 | pgvector `hnsw.iterative_scan` for filtered queries | D2 | 13 |
| 11 | WhatsApp Web capture: local, read-only, user-started only; risk written down | A2 | 17 |

## A. Product boundaries

**A1. The dealer presses send; we only prepare a click-to-chat link.**
- *Use:* `https://wa.me/<number>?text=<urlencoded>` handed to the dealer. *Over:* sending through
  WhatsApp automatically.
- *Why:* click-to-chat is WhatsApp's official way to open a chat with prefilled text; automated or
  bulk messaging is against WhatsApp's terms and business policy, and a human check is also what
  a dealer wants before a price goes out.
- *Sources:* WhatsApp Help Center, "How to use click to chat",
  https://faq.whatsapp.com/5913398998672934/ ; WhatsApp Terms of Service (Acceptable Use),
  https://www.whatsapp.com/legal/terms-of-service ; WhatsApp Business Messaging Policy,
  https://whatsappbusiness.com/policy/
- *Verdict (2 Dec 2026):* keep.

**A2. WhatsApp Web capture (planned, week 17) is a known risk.**
- *Use:* a Chrome Manifest V3 extension, local, read-only, started by the dealer on their own
  chats. *Over:* the WhatsApp Business Platform (Cloud API), which needs opt-in and a business
  account.
- *Why:* MV2 is disabled since Chrome 138 (July 2025), so MV3 is the only option. WhatsApp's terms
  forbid access "through automated or other means" without permission and unauthorised data
  collection; no clause allows browser extensions. Reading WhatsApp Web is therefore a grey area,
  not an approved use. We keep it user-started, read-only, local, never send, and say so plainly.
- *Sources:* Chrome "What is Manifest V3",
  https://developer.chrome.com/docs/extensions/develop/migrate/what-is-mv3 ; MV2 deprecation
  timeline, https://developer.chrome.com/docs/extensions/develop/migrate/mv2-deprecation-timeline ;
  WhatsApp Terms of Service (above).
- *Verdict:* reconsider scope in week 17; paste and voice upload remain the main capture paths.

**A3. Polite scraping, and robots.txt is not permission.**
- *Use:* robots.txt checked and respected, low request rate, portal terms read, no agent names or
  phone numbers stored (no column for them; a CHECK refuses mobile numbers in descriptions).
- *Why:* RFC 9309 says robots rules "are not a form of access authorization", so we also follow
  each portal's terms and collect the minimum.
- *Sources:* RFC 9309, Robots Exclusion Protocol (2022), https://www.rfc-editor.org/rfc/rfc9309
- *Verdict:* keep.

**A4. Privacy law.** Pakistan's Personal Data Protection Bill (2023) is not enacted as of late
2026; PECA 2016 applies. We follow data-minimisation anyway. *Sources:* Chambers, "Data Protection
& Privacy 2026: Pakistan",
https://chambers.com/practice-guides/guides/data-protection-privacy-2026/pakistan/law-and-practice ;
Dawn, 30 Jun 2026, https://www.dawn.com/news/2011804 . *Verdict:* re-check before the final report.

## B. Speech pipeline

**B1. FFmpeg to 16 kHz mono 16-bit WAV.** Whisper and Silero VAD both expect 16 kHz mono; one
conversion step means every later stage sees one format. *Our evidence:* `.ogg/.opus/.m4a/.aac/
.webm/.mp3/.wav` all converted and header-checked (week 1, 16 tests). *Verdict:* keep.

**B2. Whisper large-v3-turbo as the base model.**
- *Over:* Meta Omnilingual ASR, Qwen3-ASR, NVIDIA Canary/Parakeet, cloud ASR.
- *Why:* robust zero-shot ASR from 680k hours of weak supervision, MIT licence, runs on our RTX
  3060, and it is the model we fine-tune. Turbo keeps 4 of 32 decoder layers: much faster, with
  "minor" quality loss that OpenAI says is larger for some languages, so Urdu must be measured.
- *Our evidence (week 2, 3 TTS notes of about 6 s, speed only):* turbo GPU fp16 0.68-0.72 s per note
  (RTF about 0.12), CPU int8 about 25 s (RTF about 4.3). TTS audio says nothing about accuracy.
- *Alternatives checked:* Omnilingual ASR lists `urd_Latn` (Roman Urdu) and has a 1B model that
  fits in about 6 GB; Qwen3-ASR has no Urdu; Canary/Parakeet cover European languages only.
  UrduSpeech (2026) reports Whisper-large-v3 WER 0.532 and OmniASR-LLM-1B 0.499 on code-switched
  Urdu, and that Whisper writes English words in Urdu script.
- *Sources:* Radford et al., "Robust Speech Recognition via Large-Scale Weak Supervision", ICML
  2023, arXiv:2212.04356 ; model card https://huggingface.co/openai/whisper-large-v3-turbo ;
  Keren et al., Omnilingual ASR, arXiv:2511.09690 ; Qwen3-ASR, arXiv:2601.21337 ;
  Canary-1B-v2/Parakeet, arXiv:2509.14128 ; ul Haq et al., UrduSpeech, arXiv:2605.17846
- *Verdict:* keep Whisper; add Omnilingual ASR as a second baseline (adopt #5).

**B3. faster-whisper on CTranslate2: float16 on GPU, int8 on CPU.**
- *Over:* the original openai-whisper package, Hugging Face transformers pipeline.
- *Why:* same weights, "up to 4 times faster" with less memory (vendor benchmark); int8 makes CPU
  laptops usable. CTranslate2 ships CUDA 12 builds with cuDNN inside the Windows wheel, so we add
  only `nvidia-cublas-cu12`.
- *Our evidence:* Whisper small, same 3 notes: CPU int8 5.6-5.8 s, GPU fp16 0.36-0.42 s (about 14x);
  turbo about 36x. 11 tests including a real float16 GPU decode.
- *Sources:* https://github.com/SYSTRAN/faster-whisper (v1.2.1) ;
  https://github.com/OpenNMT/CTranslate2 (v4.9.1)
- *Verdict:* keep; benchmark `BatchedInferencePipeline` in week 8. Pin `av<19`: PyAV 19 removed an
  argument faster-whisper 1.2.1 still passes (found in week 2).

**B4. Silero VAD (planned, week 4).** Under 1 ms per 30 ms chunk on one CPU thread, about 2 MB,
16 kHz, already wired into faster-whisper (`vad_filter=True`), so no extra torch dependency on
laptops. Licence: MIT per the repository's LICENSE file (a badge on the page says otherwise; the
LICENSE file is what we cite). *Source:* https://github.com/snakers4/silero-vad (v6.3).
*Verdict:* keep.

**B5. Fine-tuning: full fine-tune vs LoRA (planned, weeks 17-19).**
- *Why both:* full fine-tuning gives the best accuracy on a new language but can damage the
  others; LoRA protects them but is weaker. On 10 h of low-resource data with Whisper-small, DoRA
  (about 4M trained parameters) matched full fine-tuning (22.0% vs 22.1% WER, within seed noise).
- *Sources:* Hu et al., "LoRA", ICLR 2022, arXiv:2106.09685 ; Qian et al., "Learn and Don't
  Forget", Interspeech 2024, arXiv:2407.06800 ; Imam et al., AfricaNLP 2026,
  doi:10.18653/v1/2026.africanlp-main.19
- *Verdict:* keep the comparison; add DoRA as a third arm, several seeds (adopt #6).

**B6. Augmentation (planned, week 17).** MUSAN noise and speed perturbation at 0.9/1.0/1.1 (4.3%
average relative improvement across four tasks in the original study). *Sources:* Snyder, Chen,
Povey, MUSAN, arXiv:1510.08484, https://www.openslr.org/17/ (CC BY 4.0) ; Ko et al., Interspeech
2015, doi:10.21437/Interspeech.2015-711 . *Verdict:* keep.

**B7. Metrics: WER, CER and field accuracy, after normalisation.**
- *Why:* Roman Urdu has no standard spelling, so the same word scores as an error; we normalise
  both reference and hypothesis, report CER too, and judge the product on field accuracy (did
  we get the price, area, society right?), because WER under-measures what actually gets through.
- *Sources:* Morris, Maier, Green, Interspeech 2004, doi:10.21437/Interspeech.2004-668 ;
  Roark et al., Dakshina dataset, LREC 2020, https://aclanthology.org/2020.lrec-1.294 ; Rafae et
  al., Roman Urdu lexical normalisation, arXiv:2004.00088 ; Butt et al., Roman-Urdu/Urdu
  transliteration, arXiv:2503.21530
- *Verdict:* keep; cite Dakshina and Rafae for the week-11 normaliser.

## C. Extraction LLMs

**C1. Local Qwen through Ollama, schema-constrained.**
- *Use:* `qwen3.5:9b` on the RTX 3060; small model on CPU laptops; Ollama `format` = the Pydantic
  model's JSON schema, temperature 0. *Over:* free-text prompting with regex parsing.
- *Why:* local, private, offline; schema-constrained output plugs straight into our Pydantic
  validation. Qwen3.5 (Feb 2026, Apache-2.0) is confirmed by its official model card; no Qwen3.5
  technical report was found, so we cite the Qwen3 report for the family.
- *Sources:* Yang et al., "Qwen3 Technical Report", arXiv:2505.09388 ;
  https://huggingface.co/Qwen/Qwen3.5-9B ; Ollama structured outputs,
  https://docs.ollama.com/capabilities/structured-outputs
- *Verdict:* keep 9b; test `qwen3.5:2b` against `qwen3:1.7b` (adopt #7).

**C2. Gemini as the cloud fallback.** Same Pydantic schema through `response_format`; model IDs
change fast (the docs page as served on 2 Dec 2026 lists Gemini 4 models and stable 3.x Flash
models, and routes retired 2.x IDs elsewhere). Gemini returned 503 for minutes in week 1, so cloud
is never the only path. *Sources:* https://aistudio.google.com/docs/structured-output ;
https://aistudio.google.com/docs/models . *Verdict:* keep as fallback; re-check IDs (adopt #8).

## D. Matching

**D1. EmbeddingGemma, 768-d.** About 300M parameters, 100+ languages, Matryoshka truncation to
512/256/128, small enough for CPU; it needs task prompts. Qwen3-Embedding-0.6B is the main
alternative (its multilingual score could not be confirmed consistently). *Sources:* Schechter
Vera, Dua et al., arXiv:2509.20354 ; https://gemma.ai/models/embeddinggemma/model-card-v1/ ;
Qwen3-Embedding, arXiv:2506.05176 . *Verdict:* keep; use the task prompts (adopt #9).

**D2. PostgreSQL + pgvector HNSW, after a SQL filter.**
- *Over:* a separate vector database (Qdrant and similar).
- *Why:* one database for listings, leads, checkpoints and vectors; our corpus is tens of
  thousands of rows, not millions. HNSW gives fast approximate search. The filter (same city,
  type, budget) runs first because we never match across cities.
- *Caveat found in review:* pgvector applies the WHERE clause after the index scan, so a filtered
  query can return too few rows; `SET hnsw.iterative_scan = relaxed_order` (since 0.8.0) fixes it.
- *Our evidence:* week 2 schema has `embedding vector(768)` with an HNSW cosine index; a test runs a
  real nearest-neighbour query and refuses a wrong-sized vector.
- *Sources:* Malkov & Yashunin, IEEE TPAMI 2020, arXiv:1603.09320 ;
  https://github.com/pgvector/pgvector ; vendor comparison (biased towards Postgres, as its
  authors state): https://www.tigerdata.com/blog/pgvector-vs-qdrant
- *Verdict:* keep; turn on iterative scan (adopt #10).

## E. Price model

**E1. Hedonic framing, log-price target.** A property's price is the sum of implicit prices of its
attributes (location, size, rooms); ML models are flexible hedonic functions. *Source:* Rosen,
"Hedonic Prices and Implicit Markets", J. Political Economy 1974, doi:10.1086/260169 . *Verdict:* keep.

**E2. Tree baselines first, then our own network.**
- *Use:* CatBoost (ordered target statistics for high-cardinality society/phase), XGBoost,
  LightGBM, Extra Trees; then a PyTorch MLP with entity embeddings and 2-3 residual blocks.
- *Why:* on tabular data of our size, trees are usually the ones to beat. Our network is not
  assumed to win: the rule is to report the baseline if it does. On time-split industrial data
  (closest to ours), MLPs with embeddings and GBDTs are the top methods.
- *Alternatives checked:* TabM and RealMLP (strong modern MLPs), TabPFN v2/2.5 (foundation
  models, strongest on small data; licence not confirmed).
- *Sources:* Prokhorenkova et al., CatBoost, NeurIPS 2018, arXiv:1706.09516 ; Chen & Guestrin,
  XGBoost, KDD 2016, arXiv:1603.02754 ; Ke et al., LightGBM, NeurIPS 2017 ; Geurts et al.,
  Extremely randomized trees, Machine Learning 2006, doi:10.1007/s10994-006-6226-1 ; Grinsztajn
  et al., NeurIPS 2022, arXiv:2207.08815 ; Gorishniy et al., NeurIPS 2021, arXiv:2106.11959 ;
  Rubachev et al., TabReD, ICLR 2025, arXiv:2406.19380 ; Erickson et al., TabArena, NeurIPS 2025,
  arXiv:2506.16791 ; Gorishniy et al., TabM, ICLR 2025, arXiv:2410.24210 ; Holzmüller et al.,
  RealMLP, NeurIPS 2024, arXiv:2407.04491 ; Hollmann et al., TabPFN, Nature 2025,
  doi:10.1038/s41586-024-08328-6
- *Verdict:* keep; add TabM or RealMLP as a baseline (adopt #1).

**E3. Entity embeddings + residual blocks.** Learned embeddings beat one-hot on high-cardinality
categoricals; residual connections make deeper nets trainable; a ResNet-style MLP is a strong
tabular baseline. Numeric embeddings for area are an option to test. *Sources:* Guo & Berkhahn,
arXiv:1604.06737 (preprint) ; He et al., CVPR 2016, arXiv:1512.03385 ; Gorishniy et al. 2021
(above) ; Gorishniy, Rubachev, Babenko, NeurIPS 2022, arXiv:2203.05556 . *Verdict:* keep.

**E4. Quantile heads (10/50/90) with pinball loss.** Directly estimates the range. Heads can cross,
so outputs are sorted; the 80% interval is scored with the interval score, not only coverage.
*Sources:* Koenker & Bassett, Econometrica 1978 ; Chernozhukov, Fernández-Val, Galichon,
Econometrica 2010, doi:10.3982/ECTA7880 ; Gneiting & Raftery, JASA 2007 . *Verdict:* keep + adopt #2.

**E5. Conformal prediction for the 80% range.**
- *Use:* split conformal and conformalized quantile regression (CQR). *Why:* coverage guarantee
  for any model, and CQR adapts the width per listing.
- *Caveat found in review:* the guarantee assumes exchangeability; our test month is newer than
  the calibration data, so coverage can fall short under price drift. Weighted (recency) conformal
  bounds the gap; adaptive conformal inference fixes long-run coverage online.
- *Sources:* Lei et al., JASA 2018, arXiv:1604.04173 ; Romano, Patterson, Candès, NeurIPS 2019,
  arXiv:1905.03222 ; Angelopoulos & Bates, arXiv:2107.07511 ; Gibbs & Candès, NeurIPS 2021,
  arXiv:2106.00170 ; Tibshirani et al., NeurIPS 2019, arXiv:1904.06019 ; Barber, Candès, Ramdas,
  Tibshirani, Annals of Statistics 2023, doi:10.1214/23-AOS2276
- *Verdict:* keep; calibrate on the latest pre-test month and add the weighted ablation (adopt #3).

**E6. Time-based split, no leakage.** Old -> train, second newest -> early stop, newest -> test;
the price-index deflator and CatBoost statistics are fitted on training data only. Random splits
change method rankings on time-dependent data. *Sources:* Kaufman et al., ACM TKDD 2012,
doi:10.1145/2382577.2382579 ; Cerqueira, Torgo, Mozetič, Machine Learning 2020,
doi:10.1007/s10994-020-05910-7 ; TabReD (above). *Verdict:* keep; use several rolling test months
(adopt #4).

**E7. Mixed precision (optional).** For a small MLP the gain is likely tiny; if used, bf16 autocast
on our Ampere GPU (no loss scaling). Measure before claiming. *Sources:* Micikevicius et al.,
ICLR 2018, arXiv:1710.03740 ; Kalamkar et al., arXiv:1905.12322 . *Verdict:* optional.

## F. Data documentation and formats

**F1. Datasheet / data card for the dataset, model card for each model (week 8, week 24).**
*Sources:* Gebru et al., "Datasheets for Datasets", CACM 2021, arXiv:1803.09010 ; Pushkarna,
Zaldivar, Kjartansson, "Data Cards", FAccT 2022, arXiv:2204.01075 ; Mitchell et al., "Model Cards
for Model Reporting", FAT* 2019, arXiv:1810.03993 . *Verdict:* keep.

**F2. Parquet files, versions named by content hash.** Columnar, compressed, read fast by pandas
and pyarrow. Hash-named versions are our own design (no source; the reason: the same data always
gets the same name, so results can be traced to the exact data). *Sources:*
https://parquet.apache.org/docs/overview/ ; https://arrow.apache.org/docs/python/parquet/index.html
*Verdict:* keep.

## G. Backend and workflow

**G1. FastAPI + Pydantic v2 + pydantic-settings.** Request validation and OpenAPI docs come from
the same Pydantic models; settings load from `DF_`-prefixed environment variables and `.env` with a
clear priority order. *Sources:* https://fastapi.tiangolo.com/ ;
https://pydantic.dev/docs/validation/latest/ ;
https://pydantic.dev/docs/validation/latest/concepts/pydantic_settings/ . *Verdict:* keep.

**G2. LangGraph with interrupt() and a checkpointer.**
- *Over:* Temporal (durable workflows, but a separate server), a hand-written state machine.
- *Why:* the dealer may approve a draft hours later, after a restart; `interrupt()` + a
  checkpointer + the same thread id resumes exactly there. SQLite now, PostgresSaver in week 13, as
  the docs recommend for development vs production. A resumed node re-runs from its start, so code
  before `interrupt()` must have no side effects.
- *Our evidence:* week 1 test resumes a run in a new process; week 2 test checks every node's
  reads and writes against the documented state tables.
- *Sources:* https://docs.langchain.com/oss/python/langgraph/interrupts ;
  https://docs.langchain.com/oss/python/langgraph/persistence ; https://docs.temporal.io/workflows
- *Verdict:* keep.

**G3. PostgreSQL 17 (+ pgvector), psycopg 3 for admin, SQLAlchemy 2 async + asyncpg for the app.**
PostgreSQL 18 (Sep 2025) adds async I/O; moving is optional, not urgent. SQLAlchemy's async docs
warn against lazy loading and sharing one `AsyncSession` across tasks; we follow both from week 3.
psycopg 3 is also what LangGraph's PostgresSaver uses.
- *Our evidence:* week 2 schema applies twice with no change; 24 DB tests; same tests pass on the
  optional Docker image (`pgvector/pgvector:0.8.6-pg17`). Docker is never required.
- *Sources:* https://www.postgresql.org/docs/release/17.0/ ;
  https://www.postgresql.org/about/news/postgresql-18-released-3142/ ;
  https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html ;
  https://magicstack.github.io/asyncpg/current/ ; https://www.psycopg.org/psycopg3/docs/
- *Verdict:* keep.

## H. Frontend and accessibility

**H1. Next.js 16 App Router, React 19, Tailwind CSS 4 tokens.** Turbopack is the default bundler;
server components by default; Tailwind 4 is configured in CSS and generates utilities from
`@theme` tokens, which is exactly how our design system works. *Sources:*
https://nextjs.org/blog/next-16 ; https://react.dev/blog/2024/12/05/react-19 ;
https://tailwindcss.com/blog/tailwindcss-v4 ; https://tailwindcss.com/docs/theme . *Verdict:* keep.

**H2. WCAG 2.2 AA.** Text contrast 4.5:1 (1.4.3); targets at least 24x24 px (2.5.8). We use 40 px
controls and test contrast with the WCAG formula on the real token values (22 tests, week 2).
*Sources:* https://www.w3.org/TR/WCAG22/ ;
https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html . *Verdict:* keep.

## I. Engineering tools

**I1. uv, one shared environment; ruff; pytest; Playwright.** uv replaces pip/pip-tools/virtualenv
with one lockfile (speed figures are the vendor's); ruff replaces flake8/black/isort; Playwright
runs our headless phone-width checks. *Sources:* https://docs.astral.sh/uv/ ;
https://docs.astral.sh/ruff/ ; https://docs.pytest.org/en/stable/ ;
https://playwright.dev/python/docs/intro . *Verdict:* keep.

**I2. Weekly snapshot folders + one integrator.** Our own process design (no external source):
every week is a runnable copy, each member's part runs and tests alone, and one person integrates
and commits. The reason is traceability for a 32-week academic project: any week can be shown and
re-run on its own.
