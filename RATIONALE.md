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
opened on that date. Same day, a second pass tried to knock down every entry (Hard questions):
it changed one decision (G3, one database driver) and added Adopt items 13-21.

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
- [Adopt list from the 2 Dec 2026 reviews](#adopt-list-from-the-2-dec-2026-reviews)

## Adopt list from the 2 Dec 2026 reviews

Changes the comparisons below say we should make. Each lands in the week shown and moves into
its entry once built and measured.

| # | Change | Entry | Week |
|---|---|---|---|
| 1 | Add TabM (or RealMLP) as an extra price baseline next to CatBoost | E2 | 10 |
| 2 | Sort the 10/50/90 outputs (no quantile crossing); report the interval score | E4 | 14 |
| 3 | Calibrate on the latest pre-test month; recency-weighted conformal as an ablation | E5 | 12, 23 |
| 4 | Rolling-origin evaluation (several newest-month folds), not one test month | E6 | 12 |
| 5 | Meta Omnilingual ASR (`urd_Latn`) as a second speech baseline; test on UrduSpeech's code-switched set. Week 3: its fairseq2 library has no native Windows support (WSL only), and no real notes yet, so moved to the first week with real recordings | B2 | 10, 21 |
| 6 | DoRA as a third fine-tuning arm, several seeds | B5 | 19 |
| 7 | `qwen3.5:2b` vs `qwen3:1.7b` on field accuracy for CPU-only laptops | C1 | 10 |
| 8 | Re-check the Gemini model ID and SDK field (`response_format`) before cloud extraction. Week 4: models listed live with our key, REST `responseJsonSchema` + `thinkingLevel` used and measured | C2 | done |
| 9 | EmbeddingGemma task prompts (`task: search result | query:` / `title: ... | text:`) | D1 | 12 |
| 10 | pgvector `hnsw.iterative_scan` for filtered queries | D2 | 13 |
| 11 | Extension built with the four safeguards in A2, plus an in-product notice | A2 | 17-19 |
| 12 | Extension on mobile: spike Firefox + Edge on Android (desktop site), iPhone best-effort; one cross-browser build | A2 | 17 |
| 13 | Gemini audio transcription on our own test set. Week 4: done on the 15 notes (B9), and it became the main speech model on the user's decision | B9 | done |
| 14 | On a real CPU laptop: whisper.cpp vs faster-whisper int8 (small and turbo), plus `BatchedInferencePipeline` | B3 | 8 |
| 15 | Speaker-disjoint test set: no speaker in both training and test; WER vs hours (learning curve) | B5, B7 | 17 |
| 16 | Codec augmentation: re-encode training copies through Opus at low bitrates; keep only if WER drops | B6 | 17 |
| 17 | Remove phone numbers and names from text before any cloud model call. Week 4: phone numbers masked (tests/test_privacy.py); names still open; audio can't be masked (paid key or local mode) | C2, A4 | 4 (phones), 10 (names) |
| 18 | Remove near-duplicate listings (cross-portal, re-listed) before any train/test split; report the count | E6 | 8 |
| 19 | One database driver: SQLAlchemy async on psycopg 3. Week 3: tested and reversed (psycopg async refuses Windows' default event loop, asyncpg faster); kept asyncpg | G3 | done |
| 20 | RUN_ME: warn and offer to copy data when the database changes; `.pgdata` backup command; download link when winget is missing. Week 3: built (`tools/devkit/dbtools.py`), real copy tested | G4, I3 | done |
| 21 | Keyword search (PostgreSQL full-text) vs EmbeddingGemma after the same SQL filters, on our listings | D1 | 12 |

## A. Product boundaries

**A1. The dealer presses send; we only prepare a click-to-chat link.**
- **Use:** `https://wa.me/<number>?text=<urlencoded>` handed to the dealer. It opens WhatsApp
  (phone or desktop) with our draft typed in; the dealer reads it and presses send.
- **Compared:** (1) wa.me click-to-chat: read WhatsApp's help page, it is the official way to open
  a chat with prefilled text. (2) Sending automatically from our server: read the Terms of Service
  (Acceptable Use) and Business Messaging Policy, which forbid automated or bulk messaging without
  permission and require opt-in. (3) WhatsApp Business Platform (Cloud API): allowed, but needs a
  business account and a registered number, and messages the business starts are paid per
  message since 1 July 2025 (Meta's pricing page; messages from users are free).
- **Why it won:** the only option that is allowed, free, works on any WhatsApp number, and keeps a
  human check before any price goes out.
- **Hard questions:**
  - *Isn't a human click a bottleneck?* It is one tap per reply, and it is the point: a wrong
    price sent automatically costs a dealer a client. The time we save is in writing the reply.
  - *What if the draft is wrong?* The dealer sees and can edit it before sending; nothing leaves
    without them. Draft quality is measured with real dealers in the user-testing weeks.
  - *What if WhatsApp drops wa.me?* It has been public for years and is in their help centre; if
    it went, copy-to-clipboard plus "open chat" does the same job.
- **If it fails:** copy the draft to the clipboard and open the chat. Switch to the Cloud API only
  if dealers ask for sending at scale and accept its cost and opt-in rules.
- **Sources:** https://faq.whatsapp.com/5913398998672934/ ;
  https://www.whatsapp.com/legal/terms-of-service ; https://whatsappbusiness.com/policy/ ;
  https://developers.facebook.com/docs/whatsapp/pricing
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
    registered business number, not the dealer's existing personal chats and groups. Meta also
    describes a "coexistence" mode for WhatsApp Business app numbers; whether it is available
    for Pakistani numbers is not confirmed. It is a candidate addition, not a replacement.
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
- **Hard questions:**
  - *Why scrape at all?* Pakistan has no public dataset of property sale prices; public listings
    are the only large, recent source. What we can predict from them is the asking price, and
    we say so (E1).
  - *What if a portal forbids it or blocks us?* We follow its terms: drop that portal, or ask it
    for permission. More than one portal is used so one loss does not end the dataset.
  - *Does storing listings break privacy?* We keep only property facts (area, size, price,
    date); the people who posted them are not stored, and the database refuses phone numbers.
- **Our evidence (week 4, read 6 Dec 2026):** robots.txt leaves listing pages open on Zameen,
  Graana and OLX, but Zameen's terms (2.17) forbid "automated software ... spiders, robots,
  crawlers, data mining tools" without consent, OLX's terms forbid automated means "to download
  or scrape data" (and OLX has gone to court over scraping), and Graana's forbid copying and
  republishing its content. So none of the three may be crawled as planned. Public datasets
  exist (Kaggle / opendata.com.pk, Zameen-derived, labelled CC0 / CC BY, 2018-2025) and the
  Zameen Price Index is public to read; both carry the caveat that the uploader chose the licence.
- **If it fails:** a smaller dataset from the allowed sources, reported as such, plus listings
  dealers enter themselves, plus written permission from a portal if we get it.
- **Sources:** RFC 9309 (2022), https://www.rfc-editor.org/rfc/rfc9309 ;
  https://www.zameen.com/terms.html ; https://www.graana.com/terms ;
  https://help.olx.com.pk/hc/en-us/articles/35615763019793-What-are-the-terms-of-use
- **Verdict:** keep the rule; crawling paused until the user and Sir decide the data source
  (DECISIONS 40).

**A4. Privacy and the law.**
- **Use:** data minimisation by design: store only what a step needs; client phone numbers only
  inside the dealer's own system (needed for wa.me, A1); nothing personal goes to a cloud model
  (C2).
- **Compared:** searched for Pakistan's data protection status: the Personal Data Protection Bill
  (2023) is not enacted as of late 2026, and PECA 2016 applies. We compared "do what the law
  requires today" with "follow the bill's principles anyway" and chose the second.
- **Why it won:** the bill may pass during or after the project, and a CRM full of client numbers
  is exactly what such laws cover; building it right now is cheaper than retrofitting.
- **Hard questions:**
  - *A CRM must store client numbers; isn't that against minimisation?* The number is needed to
    reply (A1), so it is kept, but only in the dealer's own database, never sent to a cloud model
    or the public repo.
  - *What if a client asks to be deleted?* A lead can be deleted with its transcript and audio;
    built with the lead screens, tested in the security week (27).
- **If it fails:** if the bill passes with stricter rules, its checklist is applied in the final
  report and the gaps are listed openly.
- **Sources:**
  https://chambers.com/practice-guides/guides/data-protection-privacy-2026/pakistan/law-and-practice ;
  https://www.dawn.com/news/2011804
- **Verdict:** keep; re-check the law before the final report.

## B. Speech pipeline

**B1. FFmpeg to 16 kHz mono 16-bit WAV.**
- **Use:** every incoming audio file is converted once to 16 kHz, one channel, 16-bit WAV.
- **Compared:** converting once up front vs letting each model resample. Whisper and Silero VAD
  both expect 16 kHz mono, so one conversion means every later stage sees one known format.
- **Why it won:** one known format, one place to reject broken or empty files, and the exact
  duration is known before any model runs.
- **Hard questions:**
  - *faster-whisper can read OGG directly, so isn't this a wasted step?* For Whisper alone, mostly
    yes. But the same audio also feeds VAD, length checks, the dataset and fine-tuning, and one
    fixed format makes all of them simpler and testable.
  - *Does converting lose quality?* WhatsApp notes are already compressed (Opus); 16 kHz is what
    the models use anyway, so nothing the model could use is lost.
  - *Disk cost?* About 1.9 MB per minute of audio; a few thousand notes is a few GB.
- **If it fails:** FFmpeg missing means RUN_ME installs it (I3); a file FFmpeg cannot read is
  refused with a clear message.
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
- **Hard questions:**
  - *Gemini scores 0.028 and Whisper 0.53 on that benchmark; why not just use Gemini?* Four
    reasons: voice notes contain client details we will not send to a free cloud service (C2);
    it costs money per minute at scale; it needs the internet; and fine-tuning our own model is
    one of the project's research questions. The gap is real, so Gemini is run on our own test
    set as a reference and the number is reported as it is (adopt #13).
  - *Why turbo and not full large-v3?* Turbo keeps 4 of 32 decoder layers, so it decodes several
    times faster; the accuracy cost on our audio is measured, not assumed, when the real notes
    arrive.
  - *Our week-2 tests used a synthetic voice; doesn't that prove nothing?* It proves speed and
    the pipeline only. Accuracy is measured only on real recorded notes.
- **If it fails:** if Omnilingual beats fine-tuned Whisper on our test set, we switch the base
  model and report it.
- **Our evidence (week 2, 3 TTS notes of about 6 s, speed only):** turbo GPU fp16 0.68-0.72 s per
  note (RTF about 0.12), CPU int8 about 25 s (RTF about 4.3). TTS says nothing about accuracy.
- **Sources:** Radford et al., ICML 2023, arXiv:2212.04356 ;
  https://huggingface.co/openai/whisper-large-v3-turbo ; Keren et al., arXiv:2511.09690 ;
  Qwen3-ASR, arXiv:2601.21337 ; Canary-1B-v2/Parakeet, arXiv:2509.14128 ; ul Haq et al.,
  UrduSpeech, arXiv:2605.17846
- **Verdict:** keep; Omnilingual as a second baseline (adopt #5), Gemini as a reference (adopt #13).

**B3. faster-whisper on CTranslate2: float16 on GPU, int8 on CPU.**
- **Compared:** faster-whisper vs the original openai-whisper package. Their published benchmark
  (vendor claim, large-v2 on an RTX 3070 Ti, 13 min of audio): openai-whisper fp16 2m23s,
  faster-whisper fp16 1m03s, int8 59s, batched 16-17s; on CPU, small model fp32 6m58s vs int8
  1m42s. Then measured ourselves (below).
- **Why it won:** same weights, several times faster, and int8 makes CPU laptops usable.
- **Hard questions:**
  - *Turbo on a CPU runs at about 4.3x real time, so a 30 s note takes about 2 minutes. Is the
    laptop path really usable?* Not with turbo. On a laptop, auto mode uses a smaller model
    (small: about real time) or the cloud fallback. That is a real weakness, so whisper.cpp,
    built for CPUs, is benchmarked against it on a real laptop (adopt #14).
  - *Our fine-tuned model is a Hugging Face model; can CTranslate2 run it?* Yes, through its
    converter; this is checked in the fine-tuning weeks before results are reported.
  - *What if the GPU libraries are missing?* Already hit: a GPU without cuBLAS 12 now counts as
    no GPU, so it falls back to the CPU instead of crashing (see evidence).
- **If it fails:** switch the runtime to whisper.cpp or the Hugging Face pipeline; the model
  weights stay the same, so only the loading code changes.
- **Our evidence (week 2):** Whisper small on the same 3 notes, CPU int8 5.6-5.8 s vs GPU fp16
  0.36-0.42 s (about 14x); turbo about 36x. 11 tests including a real float16 GPU decode.
  Found and fixed: CTranslate2 needs CUDA 12 cuBLAS (`nvidia-cublas-cu12`), and PyAV 19 broke
  faster-whisper 1.2.1 (pinned `av<19`). A visible GPU without cuBLAS 12 now counts as no GPU
  (found by the fresh-laptop test, 2 Dec 2026), so auto mode falls back to CPU instead of crashing.
- **Sources:** https://github.com/SYSTRAN/faster-whisper (v1.2.1) ;
  https://github.com/OpenNMT/CTranslate2 (v4.9.1) ; https://github.com/ggml-org/whisper.cpp
- **Verdict:** keep; benchmark `BatchedInferencePipeline` and whisper.cpp in week 8 (adopt #14).

**B4. Silero VAD (week 4).**
- **Use:** voice activity detection: find the parts of a note that contain speech and skip the
  silence before Whisper runs.
- **Compared:** Silero vs no VAD vs a torch-based VAD package. Read the repo: under 1 ms per 30 ms
  chunk on one CPU thread, about 2 MB, and already inside faster-whisper (`vad_filter=True`), so
  no extra torch install on laptops.
- **Why it won:** the cheapest option that removes silence before decoding.
- **Hard questions:**
  - *Can it cut off quiet speech?* Yes, if the threshold is too strict. Thresholds are tuned on
    real notes in week 4, and WER is compared with and without VAD on the same notes.
  - *Why bother on short notes?* Whisper is known to invent text on silence; skipping silence
    also saves decode time on long, pause-heavy notes.
- **Our evidence (week 4, 15 real notes, scripts/vad_eval.py):** Whisper small, English + vocab
  prompt: VAD off 0.341, default 0.336, threshold 0.35 + 500 ms silence + 200 ms pad 0.318, and
  that plus no carry-over between windows (`condition_on_previous_text=False`,
  `no_repeat_ngram_size=3`) 0.305. large-v3-turbo: off 0.740, the same setting 0.471 with
  insertions 43 -> 11 (its runaway "I I I ..." on note 04) and 4x faster.
- **If it fails:** turn it off (`vad_filter=False`) if it raises WER on our notes.
- **Sources:** https://github.com/snakers4/silero-vad (v6.3; MIT per its LICENSE file, which we
  cite over a conflicting badge on the page); faster-whisper 1.2.1 source (VadOptions).
- **Verdict:** keep, with threshold 0.35 and no carry-over (Whisper is now the fallback, B9).

**B5. Fine-tuning: full vs LoRA vs DoRA (weeks 17-19).**
- **Use:** train Whisper further on our own Roman-Urdu voice notes, comparing three ways of
  doing it: all weights (full), small low-rank adapters (LoRA), and DoRA (an improved adapter).
- **Compared:** read Qian et al. (Interspeech 2024): full fine-tuning gives the best accuracy on
  a new language but damages the others; LoRA protects them but is weaker. Read Imam et al.
  (AfricaNLP 2026, Whisper-small, 10 h): DoRA with about 4M trained parameters 22.0% WER vs full
  fine-tuning 22.1%, within seed noise.
- **Why it won:** no paper settles it for Roman Urdu, so we run all three arms on our data with
  several seeds and pick by field accuracy.
- **Hard questions:**
  - *If the team records most notes, won't the model just learn our four voices?* Yes, that is
    the biggest risk to an honest result. The test set uses only speakers who are not in the
    training set (adopt #15), so the score shows how it does on new people.
  - *How many hours are enough?* Not known for Roman Urdu; the paper above used 10 h. We report
    WER against hours used (a learning curve), so the reader sees whether more data would help.
  - *Can a 12 GB GPU fine-tune turbo?* LoRA and DoRA fit easily; full fine-tuning of turbo is
    tight, so it may run on a smaller Whisper, and that is stated with the result.
- **If it fails:** if no arm beats the base model on the held-out speakers, we report that, and
  the product uses the base model with normalisation (B7).
- **Sources:** Hu et al., ICLR 2022, arXiv:2106.09685 ; Qian et al., arXiv:2407.06800 ; Imam et
  al., doi:10.18653/v1/2026.africanlp-main.19
- **Verdict:** keep the comparison; add DoRA (adopt #6) and a speaker-disjoint test set (adopt #15).

**B6. Augmentation: MUSAN noise + speed perturbation (week 17).**
- **Use:** make extra training copies of each note with background noise added and the speed
  changed slightly, so the model copes with real-world audio.
- **Compared:** read Ko et al. (Interspeech 2015): speed factors 0.9/1.0/1.1 gave 4.3% average
  relative WER improvement across four tasks; MUSAN is the standard free noise set (CC BY 4.0).
- **Why it won:** cheap, well tested, and our notes come from noisy places (streets, cars).
- **Hard questions:**
  - *Is MUSAN noise like a Lahore street?* Only partly. WhatsApp also compresses voice notes
    heavily, so we add our own idea to test: re-encode training copies through the Opus codec at
    low bitrates (adopt #16). It is kept only if it lowers WER on real notes.
  - *Can augmentation hurt?* Yes, if overdone; each type is an ablation, kept only if it helps.
- **If it fails:** train without the augmentation that did not help.
- **Sources:** Snyder, Chen, Povey, arXiv:1510.08484, https://www.openslr.org/17/ ; Ko et al.,
  doi:10.21437/Interspeech.2015-711
- **Verdict:** keep; add codec augmentation as an ablation (adopt #16).

**B7. Metrics: WER, CER and field accuracy, after normalisation.**
- **Use:** WER (word error rate), CER (character error rate) and field accuracy (did the system
  get the price, area and society right?).
- **Compared:** WER alone vs WER + CER + field accuracy. Read Morris et al. (2004): WER is a poor
  measure of how much information gets through. Read Rafae et al. and the Dakshina dataset:
  Roman Urdu has no standard spelling, so the same word scores as an error unless normalised.
- **Why it won:** we normalise reference and hypothesis, report CER, and judge the product by
  field accuracy (price, area, society right?).
- **Hard questions:**
  - *Couldn't normalisation hide real errors?* The normaliser is fixed before testing, applied
    the same way to every model, and WER is also reported without it.
  - *Who writes the correct transcripts?* A team member writes them; a sample is checked by a
    second member and the agreement is reported.
- **If it fails:** if field accuracy and WER disagree, field accuracy decides for the product and
  both are reported.
- **Sources:** doi:10.21437/Interspeech.2004-668 ; https://aclanthology.org/2020.lrec-1.294 ;
  arXiv:2004.00088 ; arXiv:2503.21530
- **Verdict:** keep.

**B8. Vocabulary prompt for Whisper: initial_prompt vs hotwords (week 3).**
- **Use:** a list of Lahore property words (societies, marla/kanal, lakh/crore, intiqal, NOC)
  written in the Roman-Urdu spelling we want back, given to Whisper as a prompt.
- **Compared:** read the installed faster-whisper 1.2.1 source: `initial_prompt` is placed before
  the first 30 s window only, `hotwords` is added to every window, and both are cut to the last
  223 tokens. No published result for Roman-Urdu property speech, so `scripts/wer_eval.py` runs
  all three (none, initial_prompt, hotwords) on the same real notes, with language detection
  on and forced to English.
- **Hard questions:**
  - *Could the prompt make Whisper invent words it heard nowhere?* Yes, prompts can bias
    output; that is why "none" is always in the table and per-note results are saved.
  - *Does the prompt fit?* Measured with Whisper's own tokenizer: 167 of 223 tokens.
- **If it fails:** no prompt; vocabulary fixes move to the normaliser after decoding.
- **Our evidence (6 Dec 2026, the 15 real notes, one speaker, desktop mic, WER after
  normalisation):** small: auto 1.664 / 0.399 prompt / 0.426 hotwords; en 0.848 / 0.341 / 0.341;
  ur 1.022 / 0.713 / 0.722. large-v3-turbo: auto 1.000 / 0.857 / 0.789; en 0.982 / 0.596 /
  1.206; ur 1.063 / 1.117 / 1.058. The prompt helps a lot (small en 0.848 -> 0.341); hotwords
  are no better and once made turbo much worse (insertions). Forcing "ur" gives Urdu script,
  which can't match a Roman reference. Every transcript is in .data/wer_*.json.
- **Verdict:** keep `initial_prompt` with English output for the Whisper path; Whisper itself is
  now the fallback (B9).

**B9. Gemini Flash-Lite as the main speech model, Whisper as the offline fallback (week 4).**
- **Use:** the original voice note goes to `gemini-3.5-flash-lite` with an instruction to write
  Roman Urdu and our vocabulary; if it fails (429, 503, offline, no key) local Whisper small runs.
- **Compared (15 real notes, WER vs the script, scripts/wer_eval.py):** Whisper small / large-v3-
  turbo x language auto / en / ur x no prompt / initial_prompt / hotwords (18 runs): best small +
  en + prompt 0.341, turbo best 0.596, auto-language runs 0.79-1.66 (it answers in English
  translation, Urdu script or Hindi script). Gemini: 3.5-transcribe 0.915 (ignores instructions,
  writes Urdu/Hindi script; its docs list no Urdu), 3.8-flash and flash-latest timed out (90 s
  queue that day), 3.6-flash 0.256 with 4 timeouts, 3.1-flash-lite 0.076 (~4 s), 3.5-flash-lite
  0.090 (~1.5 s).
- **Why it won:** Whisper cannot be asked for Roman Urdu; Gemini can, and is 4x more accurate on
  our notes. 3.5 over 3.1 Flash-Lite: 2.6x faster for ~3 words more error on 15 notes.
- **Hard questions:**
  - *One speaker, a desktop mic, scripted lines: is 0.090 real?* It is real for these notes and
    optimistic for dealers on phones in traffic. Round 1 recordings (week 10, 4 speakers, quiet
    and noisy) re-test this choice; the numbers will be reported even if they are worse.
  - *Isn't this the end of fine-tuning Whisper?* No: the research question (weeks 17-19) is
    whether our own fine-tuned Whisper closes the gap offline. Gemini is now the baseline to beat.
  - *Privacy?* Audio can't be masked like text. Real client notes need a paid key (free-tier
    content may be used by Google), or `DF_MODEL_MODE=local`. Written into C2 and DECISIONS 37.
  - *Free-tier limits?* 15 requests a minute per model; measured: the fallback carried notes 10,
    13 and 15 through 429/503 in a live run. Using a different model for extraction doubles it.
- **If it fails:** Whisper small (WER 0.305 with B4 settings) and a review of every lead.
- **Sources:** https://aistudio.google.com/docs/audio ; https://aistudio.google.com/docs/thinking ;
  https://aistudio.google.com/docs/models/gemini-3.5-transcribe ; our .data/wer_*.json files.
- **Verdict:** keep; re-run on round 1 recordings (week 10).

## C. Extraction LLMs

**C1. Local Qwen through Ollama, schema-constrained.**
- **Use:** a local language model reads the transcript and fills a fixed lead form (area, size,
  budget, intent); the output must match our Pydantic schema.
- **Compared:** (1) local Qwen3.5 9B on the RTX 3060 vs (2) cloud only vs (3) free-text prompting
  with regex parsing. Read the Qwen3.5-9B model card (Apache-2.0, Feb 2026, 201 languages; no
  Qwen3.5 technical report found, so the Qwen3 report is cited for the family) and Ollama's
  structured-output docs (`format` takes the Pydantic JSON schema; temperature 0 recommended).
  Cloud-only was ruled out by our week-1 Gemini 503s.
- **Why it won:** local, private, works offline, and schema-constrained output plugs straight into
  our Pydantic validation.
- **Hard questions:**
  - *A schema makes the output well-formed, but can the model still invent a price?* Yes. The
    schema only fixes the shape. Every field is validated, a field the note does not mention
    must stay empty, the dealer reviews the lead, and field accuracy is measured on real notes.
  - *Can the 3060 run Whisper and a 9B model together?* Not measured yet; measured in week 10.
    If they do not fit, the two run one after the other, which is fine for one note at a time.
  - *What about a laptop?* 9B is too heavy; auto mode picks a 1.7-2B model or the cloud, and
    the smaller model's field accuracy is reported separately (adopt #7).
- **If it fails:** if the small local model's field accuracy is too low, laptops use the cloud
  fallback (C2) by default.
- **Sources:** arXiv:2505.09388 ; https://huggingface.co/Qwen/Qwen3.5-9B ;
  https://docs.ollama.com/capabilities/structured-outputs
- **Our evidence (week 4, scripts/extract_eval.py, hand labels for 15 notes):** field accuracy
  on the script text: Qwen3.5 9B 0.932 (median 15.8 s), Gemini 3.5 Flash-Lite 0.971 (1.3 s),
  3.1 Flash-Lite 0.990 (2.5 s). From real Gemini transcripts: Qwen 0.922, both Flash-Lites 0.981.
  From Whisper transcripts (fully offline): Qwen 0.893, Gemini 0.961. Qwen runs at 28 tokens/s
  on the RTX 3060 with thinking off; the time is ~370 output tokens of JSON, not thinking.
- **Verdict:** keep 9b as the offline fallback (week 4: Gemini is first, C2); measure
  `qwen3.5:2b` vs `qwen3:1.7b` (adopt #7).

**C2. Gemini first (since week 4), local models as the fallback.**
- **Compared:** read the Gemini models and structured-output pages as served on 2 Dec 2026: they
  list Gemini 4 models and stable 3.x Flash models, route retired 2.x IDs elsewhere, and take the
  schema in `response_format`. Same Pydantic contract as C1.
- **Why it won:** strongest cloud option with the same schema contract; never the only path.
- **Hard questions:**
  - *Is client data safe on the free tier?* Not fully: Google's Gemini API terms say content sent
    to unpaid services may be used to improve Google's products and seen by human reviewers.
    So phone numbers and names are removed before any cloud call (adopt #17), and a paid key
    (which the terms exclude from this) is the advice for real use.
  - *What if Gemini is down or rate-limited?* Happened in week 1 (503) and in the week-4 live
    run (429 and 503): the local model took over and every note still became a lead. Week 4
    made Gemini first on the user's decision, backed by C1/B9 numbers (DECISIONS 37).
  - *Model names keep changing.* The model ID lives in config, and is re-checked before use
    (adopt #8).
- **If it fails:** fall back to the small local model and mark the lead "needs review".
- **Sources:** https://aistudio.google.com/docs/structured-output ;
  https://aistudio.google.com/docs/models ; https://ai.google.dev/gemini-api/terms
- **Our evidence (week 4):** phone numbers are masked before any text goes to Gemini
  (tests/test_privacy.py); audio cannot be masked, so the paid-key advice now matters more.
- **Verdict:** keep, now first; re-check IDs (adopt #8); text masked (adopt #17 done for text).

## D. Matching

**D1. EmbeddingGemma, 768-d.**
- **Use:** turn listing and lead text into 768-number vectors so similar meanings sit close
  together, for the "similar listings" part of matching.
- **Compared:** EmbeddingGemma vs Qwen3-Embedding-0.6B. Read the EmbeddingGemma paper and card:
  about 300M parameters, 100+ languages, multilingual MTEB mean 61.15, Matryoshka truncation to
  512/256/128, needs task prompts. Read the Qwen3-Embedding paper: up to 1024-d, but its
  multilingual score could not be confirmed consistently (two sources disagree).
- **Why it won:** half the size, CPU-friendly, confirmed scores.
- **Hard questions:**
  - *Is it any good on Roman Urdu?* Not confirmed: benchmarks do not test Roman Urdu. It is
    measured on our own listings in week 12 with a retrieval score.
  - *Are embeddings even needed?* Most matching is hard facts (area, size, budget), which SQL
    filters do exactly (D2). Embeddings only rank the free-text part. So we also test plain
    keyword search on the same data and keep whatever ranks better (adopt #21).
- **If it fails:** keyword search (PostgreSQL full-text) after the same SQL filters.
- **Sources:** arXiv:2509.20354 ; https://gemma.ai/models/embeddinggemma/model-card-v1/ ;
  arXiv:2506.05176
- **Verdict:** keep; use task prompts (adopt #9); compare with keyword search (adopt #21).

**D2. PostgreSQL + pgvector HNSW, after a SQL filter.**
- **Compared:** pgvector vs a separate vector database (Qdrant). Read a published benchmark (vendor
  claim, its authors say they are biased towards Postgres): on 50M 768-d vectors at 99% recall,
  pgvector + pgvectorscale 471.57 QPS vs Qdrant 41.47, Qdrant better tail latency and 3x faster
  index build. Our corpus is tens of thousands of rows, so either is fast; one database for
  listings, leads, checkpoints and vectors is simpler. Read the pgvector docs and found a trap:
  WHERE filters apply after the index scan, so a filtered query can return too few rows; since
  0.8.0 `hnsw.iterative_scan` fixes it.
- **Why it won:** one database, no extra service, and the filter-first matching we need.
- **Hard questions:**
  - *Does pgvector scale?* Far beyond our size (benchmark above); at tens of thousands of rows
    even a plain scan is fast.
  - *What about the filter trap?* Known and handled with iterative scan (adopt #10), plus a test
    that a filtered query returns the number of rows asked for.
- **If it fails:** an exact (non-index) scan, which is fast at our size.
- **Our evidence (week 2):** `embedding vector(768)` + HNSW cosine index; a test runs a real
  nearest-neighbour query and refuses a wrong-sized vector.
- **Sources:** Malkov & Yashunin, IEEE TPAMI 2020, arXiv:1603.09320 ;
  https://github.com/pgvector/pgvector ; https://www.tigerdata.com/blog/pgvector-vs-qdrant
- **Verdict:** keep; iterative scan (adopt #10).

## E. Price model

**E1. Hedonic framing, log-price target.**
- **Use:** treat a property's price as the sum of what its features are worth (location, size,
  type), and predict the logarithm of the price.
- **Compared:** plain price regression vs the hedonic view (Rosen 1974: price is the sum of
  implicit prices of attributes). The hedonic view tells us which features matter, and a log
  target fits effects that scale prices up or down by a percentage.
- **Hard questions:**
  - *Listings are asking prices, not sale prices. What are you really predicting?* The asking
    price. Real sale prices are not public in Pakistan, and official valuation tables sit below
    market. Every result says "asking price", and the report names this limit.
  - *Why a log?* Prices range from lakhs to crores; with a log, a 10% error counts the same on
    a cheap and an expensive plot.
- **If it fails:** if the log target hurts on our data (checked against a plain target in week
  10), we switch and say why.
- **Source:** doi:10.1086/260169 . **Verdict:** keep.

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
- **Hard questions:**
  - *If trees usually win on data like ours, why build a network?* Because it is a research
    question, not an assumption. The network gives calibrated ranges (E4-E5) in one model, and
    a fair comparison on the same splits is the contribution, whichever side wins.
  - *Is the comparison fair?* Same data, same splits, same tuning budget for every model, and
    several random seeds.
  - *Why not TabPFN?* Its licence and its claims are not confirmed for our use; it stays an
    optional extra baseline.
- **If it fails:** if CatBoost wins, the product uses CatBoost with conformal ranges (E5).
- **Sources:** arXiv:1706.09516 ; arXiv:1603.02754 ; Ke et al., NeurIPS 2017 ;
  doi:10.1007/s10994-006-6226-1 ; arXiv:2207.08815 ; arXiv:2106.11959 ; arXiv:2406.19380 ;
  arXiv:2506.16791 ; arXiv:2410.24210 ; arXiv:2407.04491 ; doi:10.1038/s41586-024-08328-6
- **Verdict:** keep; add TabM or RealMLP (adopt #1).

**E3. Entity embeddings + residual blocks.**
- **Use:** each society or phase gets a small learned vector instead of a long on/off column;
  the network layers have shortcut (residual) connections.
- **Compared:** one-hot vs learned embeddings (Guo & Berkhahn: embeddings generalise better on
  sparse high-cardinality data; preprint) and plain vs residual MLPs (He et al.; Gorishniy et al.
  for tabular). Numeric embeddings for area (Gorishniy et al. 2022) are an option to test.
- **Hard questions:**
  - *What about a society with almost no listings?* Its embedding barely trains; rare societies
    share one "other" embedding below a minimum count, and their error is reported separately.
- **If it fails:** one-hot encoding with the same network, as an ablation.
- **Sources:** arXiv:1604.06737 ; arXiv:1512.03385 ; arXiv:2106.11959 ; arXiv:2203.05556 .
  **Verdict:** keep.

**E4. Quantile heads (10/50/90) with pinball loss.**
- **Use:** the network predicts three prices at once: a low (10th percentile), a middle (50th)
  and a high (90th) estimate, trained with pinball loss.
- **Compared:** a point estimate plus fixed margin vs quantile heads (Koenker & Bassett: pinball
  loss estimates conditional quantiles). Found that heads can cross (Chernozhukov et al.: sorting
  fixes it) and that coverage alone does not score an interval (Gneiting & Raftery: interval
  score).
- **Hard questions:**
  - *Why an 80% range and not 95%?* A 95% range on property prices is too wide to help a dealer;
    80% is useful and still honest, and the true coverage is measured.
- **If it fails:** a point estimate plus a conformal range (E5) gives a valid range anyway.
- **Sources:** Econometrica 1978 ; doi:10.3982/ECTA7880 ; JASA 2007 . **Verdict:** keep + adopt #2.

**E5. Conformal prediction for the 80% range.**
- **Use:** a calibration step that widens or narrows the range so that about 80% of real prices
  fall inside it, checked on data the model never saw.
- **Compared:** split conformal (Lei et al.) vs CQR (Romano et al.: adaptive width, shorter
  intervals on 11 datasets) vs shift-aware methods. Read that the coverage guarantee needs
  exchangeability, which our time split breaks; weighted conformal (Barber et al. 2023) bounds
  the gap under drift; adaptive conformal inference (Gibbs & Candès) fixes long-run coverage
  online.
- **Why it won:** CQR for width, plus calibration on the latest month and a recency-weighted
  ablation for drift.
- **Hard questions:**
  - *Prices rise over time; doesn't that break the guarantee?* Yes, the exact guarantee needs
    data that does not drift. That is why we calibrate on the newest month, test a
    recency-weighted version, and report the coverage we actually get on later months.
- **If it fails:** if coverage falls well below 80% on the test months, the range is widened by
  adaptive conformal inference and the drop is reported.
- **Sources:** arXiv:1604.04173 ; arXiv:1905.03222 ; arXiv:2107.07511 ; arXiv:2106.00170 ;
  arXiv:1904.06019 ; doi:10.1214/23-AOS2276
- **Verdict:** keep + adopt #3.

**E6. Time-based split, no leakage.**
- **Use:** train on older listings, test on newer ones, as in real use.
- **Compared:** random vs time splits: Kaufman et al. formalise leakage from the future;
  Cerqueira et al. find repeated out-of-sample holdout over several test periods estimates best
  on non-stationary data; TabReD shows random splits change method rankings. Deflator and
  CatBoost statistics fit on training data only.
- **Hard questions:**
  - *The same plot is often listed on two portals, or re-listed next month. Doesn't that leak
    test answers into training?* Yes, and a random split would hide it. Near-duplicates are
    removed before any split (adopt #18), and the count removed is reported.
- **If it fails:** if too few recent months exist for several test folds, one test month is used
  and the limit is stated.
- **Sources:** doi:10.1145/2382577.2382579 ; doi:10.1007/s10994-020-05910-7 .
  **Verdict:** keep + adopt #4 and #18.

**E7. Mixed precision (optional).**
- **Compared:** fp16 with loss scaling (Micikevicius et al.) vs bf16 (Kalamkar et al.: same range
  as fp32, no loss scaling). For a small MLP the gain is probably tiny; measure before claiming.
- **Hard questions:** *Is it worth the risk?* Only if it measurably speeds training without
  changing accuracy; otherwise fp32 stays.
- **If it fails:** fp32. **Sources:** arXiv:1710.03740 ; arXiv:1905.12322 . **Verdict:** optional.

## F. Data documentation and formats

**F1. Datasheet, data card, model cards (weeks 8, 24).**
- **Compared:** the three standard templates; we use the datasheet questions for the dataset and
  model cards for each model.
- **Hard questions:** *Isn't this paperwork?* It is where the limits live (asking prices, which
  portals, which speakers), so anyone using our numbers knows what they mean.
- **If it fails:** n/a; it is a document, written as the data is built.
- **Sources:** arXiv:1803.09010 ; arXiv:2204.01075 ; arXiv:1810.03993 . **Verdict:** keep.

**F2. Parquet files, versions named by content hash.**
- **Compared:** CSV vs Parquet: Parquet is columnar and compressed with types kept. Hash-named
  versions are our own design (no source): the same data always gets the same name, so every
  result traces to its exact data.
- **Hard questions:** *Why not a tool like DVC?* At our size, a hash in the file name gives the
  same traceability with nothing to install; DVC is the switch if the data outgrows one disk.
- **If it fails:** DVC or plain dated folders.
- **Sources:** https://parquet.apache.org/docs/overview/ ;
  https://arrow.apache.org/docs/python/parquet/index.html . **Verdict:** keep.

## G. Backend and workflow

**G1. FastAPI + Pydantic v2 + pydantic-settings.**
- **Compared:** writing validation by hand vs Pydantic models that also generate the OpenAPI docs
  (read FastAPI and Pydantic docs); settings load from `DF_` environment variables and `.env`
  with a clear priority.
- **Hard questions:** *Why not Django?* We need an API and typed contracts, not Django's admin
  and templates; the dashboard is Next.js (H1). The same Pydantic models check HTTP bodies,
  workflow state and files, so one definition is used everywhere.
- **If it fails:** the Pydantic contracts carry over to any Python web framework.
- **Sources:** https://fastapi.tiangolo.com/ ; https://pydantic.dev/docs/validation/latest/ ;
  https://pydantic.dev/docs/validation/latest/concepts/pydantic_settings/ . **Verdict:** keep.

**G2. LangGraph with interrupt() and a checkpointer.**
- **Compared:** (1) LangGraph: read the interrupts and persistence docs; `interrupt()` +
  checkpointer + same thread id resumes after a restart; SQLite for development, PostgresSaver for
  production. (2) Temporal: read its docs; durable workflows that retry crashed runs, but a
  separate server to run. (3) A hand-written state machine: we would rebuild persistence
  ourselves.
- **Why it won:** durable pause/resume with no extra server. Caveat from the docs: a resumed node
  re-runs from its start, so code before `interrupt()` must have no side effects.
- **Hard questions:**
  - *LangGraph changes fast; what if an update breaks us?* The version is pinned, and our state
    is plain JSON checked by Pydantic, so the graph could be ported to a hand-written loop.
  - *Isn't this overkill for a straight pipeline?* The pipeline pauses for the dealer, sometimes
    for hours, and must survive a restart; that is exactly what the checkpointer gives us.
- **If it fails:** a small hand-written state machine storing the same JSON state in PostgreSQL.
- **Our evidence:** week 1, a run resumes in a new process; week 2, every node's reads and writes
  checked against the state tables. Week 4 (tests/test_voice_graph.py, real PostgresSaver):
  with `durability="sync"`, a run that crashes in `save` resumes there and does NOT call
  transcribe or extract again; a 503 twice is retried inside the node (RetryPolicy, custom
  `retry_on`, because the default does not retry 429); an outage longer than 3 tries goes back
  to the task queue with backoff and the next try continues the same thread; a bad key stops at
  once. Models are injected through the run context (`Deps`), so the graph has no import of
  Gemini, Whisper or PostgreSQL. Checkpoints live in PostgreSQL (langgraph-checkpoint-postgres
  3.2.1, sync psycopg pool; PLAN W13 pulled forward); SQLite only if PostgreSQL is down at start.
- **Sources:** https://docs.langchain.com/oss/python/langgraph/interrupts ;
  https://docs.langchain.com/oss/python/langgraph/persistence ; https://docs.temporal.io/workflows ;
  installed source langgraph/types.py (RetryPolicy, Durability)
- **Verdict:** keep.

**G3. PostgreSQL 17 (+ pgvector), psycopg 3 for admin, SQLAlchemy 2 async + asyncpg for the app.**
- **Compared:** PostgreSQL 17 vs 18 (read the 18 release notes: async I/O, up to 3x faster reads;
  worth it later, not urgent); Docker vs a native install (ran both in week 2, same results;
  native is the default because Docker Desktop is slow on laptops); asyncpg vs psycopg async
  (both fine; psycopg 3 is what LangGraph's PostgresSaver uses).
- **Hard questions:**
  - *Why two database drivers (psycopg and asyncpg)?* On 2 Dec we planned to drop asyncpg and
    use psycopg 3 for everything (adopt #19). Before building it in week 3 we tested it (5 Dec,
    this PC, SQLAlchemy 2.1.9, psycopg 3.3.9, asyncpg 0.32.0, PostgreSQL 17.11, 2000 sequential
    and 2000 pooled concurrent queries, two runs): psycopg's async mode **refuses Windows' default
    event loop** ("cannot use the 'ProactorEventLoop'"), and its docs say to switch the whole
    program to the selector loop, which on Windows cannot run asyncio subprocesses. On the
    selector loop it worked but was slower (146-220 us per query, 653-700 ms for the pooled
    batch) than asyncpg on the default loop (112-119 us, 288-293 ms). So the plan was reversed:
    asyncpg for the app's async pool, psycopg only for sync admin steps and LangGraph's sync
    saver. Two drivers, each where it fits, beat one driver plus an event-loop workaround on
    every Windows PC.
  - *Will LangGraph's async Postgres saver hit the same problem?* Yes, it uses psycopg async. The
    checkpointer stays on the sync saver (run in a thread) or SQLite until that is solved.
  - *Why not PostgreSQL 18?* The built-in database (G4) ships 17, and both must match; we move
    when the built-in one does.
- **If it fails:** if asyncpg ever blocks us (a feature only psycopg has), switch the app to
  psycopg async and set the selector event loop at startup, accepting no asyncio subprocesses.
- **Our evidence (week 2):** schema applies twice with no change; 24 DB tests pass on the native
  install and on `pgvector/pgvector:0.8.6-pg17` in Docker. Docker is optional, never required.
- **Sources:** https://www.postgresql.org/docs/release/17.0/ ;
  https://www.postgresql.org/about/news/postgresql-18-released-3142/ ;
  https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html ;
  https://docs.sqlalchemy.org/en/20/dialects/postgresql.html ;
  https://magicstack.github.io/asyncpg/current/ ; https://www.psycopg.org/psycopg3/docs/
- **Our evidence (week 3):** `backend/db/session.py` (pool 5 + 5 overflow, pre-ping, 30 min
  recycle); 50 concurrent requests to `/api/system/database/ping` through the real app in 145 ms,
  the pool never past its limit and empty after shutdown; a rollback-per-test fixture proves a
  test's commits never leak into the next test.
- **Verdict (5 Dec 2026):** keep asyncpg for the app (adopt #19 reversed with evidence). Follow
  the SQLAlchemy async caveats (no lazy loading, `expire_on_commit=False`, one session per task).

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
- **Hard questions:**
  - *Is the built-in one a toy?* No: it is the real PostgreSQL 17 server program; only the way it
    is started differs. The same tests pass on both (evidence).
  - *`pgembed` is young (0.2.x); what if it is abandoned?* Our code never imports it outside this
    one file; the app only sees a normal PostgreSQL URL, so replacing it is one setting.
  - *If someone later installs PostgreSQL, does their data move?* Since week 3: RUN_ME notices the
    switch, says the old data is still in `.pgdata`, and offers to copy it (`dbtools copy`, which
    refuses if the target already has rows). Tested with a real built-in -> native copy.
  - *Is `.pgdata` backed up?* `dbtools backup` writes a `pg_dump` to `.backups/` (week 3).
- **If it fails:** a Docker or hosted PostgreSQL URL in `.env` (option 1).
- **Our evidence (2 Dec 2026):** week 2 integrated, this PC (native 17.11): 129 tests + smoke pass.
  Same folder with `DF_NATIVE_DB=off` (built-in 17.9, fresh `.pgdata`): 129 tests + smoke pass,
  server stopped cleanly afterwards. Hard-kill test (window closed with X): restart in 0.1 s; found
  that pgembed then never stopped the server again (dead process id kept in its handle list);
  fixed with `forget_dead_handles()` and a regression test.
- **Sources:** https://github.com/Ladybug-Memory/pgembed ; https://pypi.org/project/pgembed/ ;
  https://pypi.org/project/pgserver/
- **Week 4:** the voice pipeline writes through a sync psycopg pool (dict rows, autocommit,
  prepare_threshold=0, what LangGraph's PostgresSaver needs), shared with the saver; reads stay
  on the asyncpg pool. EXPLAIN (ANALYZE, BUFFERS) at 20k notes / 50k tasks
  (scripts/explain_plans.py, throwaway DB): all 5 app queries use their index, 0.02-4.5 ms.
- **Verdict:** keep; add the switch warning, data copy and backup (adopt #20). Native minor
  version (17.11) is newer than built-in (17.9); both are PostgreSQL 17, and the same tests pass.

**G5. Background jobs: a PostgreSQL `task` table with `FOR UPDATE SKIP LOCKED` (week 3).**
- **Use:** one `task` table (status, attempts, backoff time, error) and a claim query that takes
  the oldest due job and skips rows another worker has locked. Rules for moving between states
  live in one pure function (`transition()`), tested without a database.
- **Compared:** searched "Postgres task queue SKIP LOCKED vs Celery Redis" (5 Dec 2026). Celery +
  Redis is much faster at volume (one published benchmark: about 5000 vs 95 tasks a second on one
  machine; vendor and blog numbers, not ours) but needs a Redis server, which Windows laptops do
  not have and our zero-setup rule forbids. PostgreSQL queues (PgQueuer, Procrastinate, or a
  plain table) are reported fine below about 100 tasks a second. We expect a few voice notes a
  minute. Libraries vs our own table: a library hides its table; ours is what the dashboard will
  read to show "transcribing, 2nd try", so we keep it small and visible.
- **Why it won:** no extra server, transactions shared with the rest of our data, and enough
  speed by two orders of magnitude.
- **Hard questions:**
  - *Can two workers take the same job?* Tested on real PostgreSQL: two workers, 40 jobs, each
    taken exactly once; and a locked row is skipped, not waited for (`lock_timeout` 1 s).
  - *What if a worker crashes mid-job?* The row stays `running`. Week 8 adds a timeout that puts
    stale running jobs back in the queue; until then the dashboard shows them.
  - *Why backoff with jitter?* So many failing jobs (say Ollama down) do not all retry in the
    same second; the delay doubles (5 s, 10 s, ...) up to 5 minutes, half of it random.
  - *Why text + CHECK and not an enum for status?* Values can be added and removed later without
    rewriting the type; the CHECK still refuses anything unknown.
- **If it fails:** PgQueuer (same database, more features); Celery + Redis only if volume ever
  passes about 100 jobs a second.
- **Our evidence (week 3):** 43 tests (every status/event pair, retries, backoff bounds, database
  CHECKs, the two-worker race).
- **Sources:** https://www.postgresql.org/docs/17/sql-select.html#SQL-FOR-UPDATE-SHARE ;
  https://janbjorge.github.io/pgqueuer/ ;
  https://aws.amazon.com/blogs/architecture/exponential-backoff-and-jitter/
- **Verdict (5 Dec 2026):** keep.

## H. Frontend and accessibility

**H1. Next.js 16 App Router, React 19, Tailwind CSS 4 tokens.**
- **Compared:** read the release notes: Turbopack is the default bundler (2-5x faster builds,
  vendor claim), server components by default, and Tailwind 4 generates utilities from CSS
  `@theme` tokens, which is exactly how our design system works.
- **Hard questions:**
  - *Why not a phone app?* The dashboard already works at 375 px phone width (checked by the
    smoke test) and can be installed as a web app later; one codebase instead of two.
  - *Isn't Next.js heavy for a dashboard?* It gives routing, server rendering and a typed build
    out of the box; a plain Vite app would need those added by hand.
- **If it fails:** the components are plain React and Tailwind, which move to Vite with little
  change.
- **Sources:** https://nextjs.org/blog/next-16 ; https://react.dev/blog/2024/12/05/react-19 ;
  https://tailwindcss.com/blog/tailwindcss-v4 ; https://tailwindcss.com/docs/theme .
  **Verdict:** keep.

**H2. WCAG 2.2 AA.**
- **Compared:** read the Recommendation: text contrast 4.5:1 (1.4.3), targets at least 24x24 px
  (2.5.8). We go further: 40 px controls, and contrast tested with the WCAG formula on the real
  token values (22 tests, week 2).
- **Hard questions:** *Does a dark glass design pass contrast?* It is tested, not eyeballed: the
  22 tests compute the ratio for every text colour on every surface.
- **If it fails:** a failing token is changed; the test stops it from coming back.
- **Sources:** https://www.w3.org/TR/WCAG22/ ;
  https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html . **Verdict:** keep.

**H3. Browser voice recorder: MediaRecorder + Web Audio, no library (week 3).**
- **Use:** `getUserMedia` for the mic, `MediaRecorder` with the first format the browser supports
  (WebM Opus, Ogg Opus, or MP4 on Safari), an `AnalyserNode` drawing live bars on a canvas, then
  playback and upload to `/api/audio/normalize`, which converts any of them to 16 kHz WAV (B1).
- **Compared:** wavesurfer.js (good for showing a finished file, extra weight, not built for a
  live mic) vs our own canvas (about 40 lines) vs a CSS-only meter (no live shape). Spiked in
  headless Edge with a fake microphone: 2 s recorded as 24.5 KB WebM Opus, live level read.
- **Why it won:** no new dependency, and the format choice is explicit, so Safari works too.
- **Hard questions:**
  - *Does it work on a phone?* On https or localhost yes; on a plain `http://` LAN address the
    browser hides the microphone API entirely (found in the spike), so the page says exactly
    that instead of failing silently.
  - *What if the user refuses permission, has no mic, or another app holds it?* Each browser
    error maps to its own plain message; the refused case is tested in the smoke run.
  - *Reduced motion?* Users who ask for it get a still level bar instead of moving bars.
- **If it fails:** upload a recorded file instead (the intake page gets file drop in week 5).
- **Our evidence (week 3):** smoke run in headless Edge at 375 px: records a fake mic, the
  visualiser draws, the API returns 2.3 s converted to 16 kHz mono, a refused permission shows
  the "denied" message, no page errors, no sideways scroll.
- **Sources:** https://developer.mozilla.org/en-US/docs/Web/API/MediaRecorder ;
  https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia ;
  https://developer.mozilla.org/en-US/docs/Web/API/AnalyserNode ;
  https://www.w3.org/TR/mediacapture-streams/
- **Verdict (5 Dec 2026):** keep.

**H4. The live run view: poll, draw the graph from timeline rows, highlight the evidence (week 4).**
- **Use:** the intake screen polls GET /api/notes/{id} every 0.7 s while a note moves and every
  5 s once it waits on a person; the four graph nodes light up from `run_event` rows (status,
  ms, provider, fallback); the transcript marks the exact words each field came from; each
  field shows our confidence and the reason. Raw WebGL2 shader behind the hero (week 4 PLAN).
- **Compared:** polling vs Server-Sent Events vs WebSocket. A note takes ~3 s; polling needs no
  new server code, works through any proxy and on phones, and stops when the run settles. SSE
  is the upgrade if many dealers watch many notes (weeks 13-15). WebGL: three.js vs raw WebGL2;
  one full-screen shader needs no 600 KB library.
- **Why it won:** simplest thing that shows system truth live (UI principle).
- **Hard questions:**
  - *Polling cost?* One small JSON every 0.7 s for one open note, only while it moves.
  - *60 FPS on a weak laptop?* DPR capped at 1.5, one triangle, paused off screen and in hidden
    tabs, a still frame for reduced motion; the measured rate is in the canvas's data-fps.
- **Our evidence (headless Edge, 1280x800):** RTX 3060: 60 FPS with the field. Software
  rendering (SwiftShader): the page runs at 26 FPS with or without the field, so the CSS glass
  is the cost there; the field lowers its own resolution to 40% under 50 FPS and costs ~1 FPS.
- **If it fails:** SSE for the run view; the CSS aurora alone for the hero.
- **Sources:** https://registry.khronos.org/webgl/specs/latest/2.0/ ;
  node_modules/next/dist/docs (App Router, client components)
- **Week 4 (the user's first real recording):** words were missing; the file showed flat
  -74 dBFS gaps right after speech at -28, i.e. the browser's noise suppression / echo
  cancellation / auto gain gating speech on a desktop mic. Now the raw mic is requested (all
  three off; our pipeline handles noise: VAD + Gemini/Whisper) and the applied settings are shown.
  Fake-mic check: the processing really runs in Edge (auto gain +18 dB) but did not cut words on
  our simulated input, so the user's own re-test is the final word. Bars: a scrolling RMS-in-dB
  wave instead of frequency bins (speech sits in the lowest bins, so most bars never moved).
- **Verdict:** keep.

## I. Engineering tools

**I1. uv, one shared environment; ruff; pytest; Playwright.**
- **Compared:** uv vs pip + virtualenv vs poetry: uv replaces all of them with one lockfile
  (10-100x faster, vendor claim); in practice one `uv sync` sets up any teammate's PC. ruff
  replaces flake8 + black + isort. Playwright runs our headless phone-width checks.
- **Hard questions:** *uv is from one company; what if it changes?* It reads the standard
  `pyproject.toml`, so pip still works from the same file, just slower.
- **If it fails:** pip + venv from `pyproject.toml`.
- **Sources:** https://docs.astral.sh/uv/ ; https://docs.astral.sh/ruff/ ;
  https://docs.pytest.org/en/stable/ ; https://playwright.dev/python/docs/intro . **Verdict:** keep.

**I2. Weekly snapshot folders + one integrator.**
- **Use:** every week has a folder per member plus one merged ("integrated") copy.
- **Compared:** our own process design (no external source), compared with plain git branches:
  every week is a runnable copy, each member's part runs and tests alone, and any week can be
  shown and re-run on its own, which matters for a 32-week academic project.
- **Hard questions:** *Isn't copying the code every week wasteful?* Git stores identical files
  once, so the repository barely grows; the gain is that any week can be run exactly as it was.
- **If it fails:** git tags per week on a single folder.
- **Verdict:** keep.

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
- **Hard questions:**
  - *It is a Windows .bat file; what about macOS or Linux?* The team is on Windows, so that is
    what is tested. On other systems `uv run python run_project.py` does the same work; it is
    not tested there, and we say so.
  - *What if winget is missing (older Windows)?* RUN_ME names what is missing and gives the
    official download page (fixed in week 3, with a test).
- **If it fails:** the plain commands still work: `uv sync`, `npm ci`, `uv run python
  run_project.py`.
- **Our evidence (2 Dec 2026):** fresh clone of the public repo, no `.env`/`.venv`/
  `node_modules`/database, `DF_GPU=off` + `DF_NATIVE_DB=off`, started through `py.bat`: full
  setup + tests in about 3 minutes. It found a real bug: a GPU without cuBLAS 12 crashed speech
  decoding; fixed (CPU fallback, B3). Re-run: 127 passed, 2 skipped (GPU-only tests), typecheck
  and smoke pass, 3 min 18 s from a bare clone; a second run with everything in place took 37 s.
  11 unit tests for the setup logic, including the key never being printed.
- **Verdict:** keep; every new dependency must install itself or explain one step.
