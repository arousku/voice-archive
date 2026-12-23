# Voice Archive Research Report: Current Problems, Literature Synthesis, and Comparative Methodology Assessment

**Date:** 2026-12-23  
**Target Repository:** `arousku/voice-archive` at commit `6c01846` ([`README.md`](../../README.md), [`HANDOFF.md`](../../HANDOFF.md))  
**Active Milestone State:** `M5` real-use pilot active (`2026-12-06` to first review `2027-01-05`); repository untouched (read-only research run).

> [!IMPORTANT]
> **Epistemic Hygiene & Privacy Attestation**
> - **Zero private archive access:** This research inspected only tracked repository documentation, ADRs, logs, and Python modules in `arousku/voice-archive`. Zero real `Originals`, `Sidecars`, `Transcriptions`, `Corrections`, `Labels`, `Name lists`, or `Items` were read, and zero repository files were modified.
> - **Evidence provenance tags:** Every external claim is tagged `[Read: full paper]`, `[Read: source code]`, `[Read: project docs]`, `[Read: repo record]`, or `[Search summary]`.
> - **Domain transfer rule:** Every technique drawn from external papers or comparable projects is an **untested hypothesis** for `voice-archive`'s colloquial Finnish + Czech pocket-recorder audio until measured on `Tuning clips` and verified once on an unconsumed `Holdout` ([`GLOSSARY.md`](../../GLOSSARY.md)).

---

## Executive Synthesis

`voice-archive` is attempting a genuinely harder problem than almost every commercial or open-source "AI voice note" application on the market. Most voice-note tools assume **intentional, close-talk, single-speaker English dictation** uploaded immediately from a phone. By contrast, `voice-archive` ingests **spontaneous, pocket/tabletop Kodak VRC550 recordings** in **colloquial Finnish (`puhekieli`) and Czech**, mixing adult self-talk, adult-to-child play, household noise, and multi-topic walks, imported over USB after a **median 9.5-day delay**.

Across milestones `M0–M4`, `voice-archive` built unusually strong archival engineering: immutable SHA-256 `Originals`, append-only `Transcriptions` and `Corrections`, encrypted restic `Snapshots` with verified restore drills, strict `Tuning clips` vs. `Holdout` discipline, exact-`Span` grounding, and deterministic `Summary line` / `Event time` guards ([`items.py`](../../src/voice_archive/items.py), [`due.py`](../../src/voice_archive/due.py)). Those foundations avoid the silent data corruption that plagues comparable projects.

However, the empirical record in [ADR 0004](../adr/0004-local-finnish-transcription.md), [ADR 0005](../adr/0005-task-extraction-and-labelled-test.md), [ADR 0008](../adr/0008-separate-todo-pass-in-items.md), and [`LOG.md`](../LOG.md) shows that **swapping monolithic ASR models (10+ local and cloud engines tested) and tuning whole-`Record` extraction prompts have both hit structural ceilings**. Six interlocking failure modes explain why:

```mermaid
flowchart TD
    A["Kodak VRC550 Capture (Colloquial FI + CS, Adult + Child, Far-Field Noise)"] --> B["Offline Recorder Lag (Median 9.5d, Max 12.4d Before USB Import)"]
    B -->|"Near-term Todos expire on device"| C["faster-whisper large-v3 (language=auto, multilingual=false, cond_prev=true)"]
    C -->|"1. Locks mixed FI/CS clip to first 30s language"| D["Machine Transcription (27.8%-30.1% Short WER; 36%-42% Hard WER)"]
    C -->|"2. Autoregressive prior emits fluent FI hallucinations & n-gram loops"| D
    D --> E["Whole-Record Quality Gate (Segment avg_logprob / compression_ratio)"]
    E -->|"Refuses 4 long clips wholesale -> 14/16 missed Memory Labels (12/14 readable!)"| F["Unclear State (Listen line only)"]
    E -->|"Passes unflagged fluent hallucinations & merged speakers"| G["GLM-5.3-Flash notes2 + GLM-5.3 Todo pass (Zero Speaker/Addressee Role)"]
    G -->|"54.4% Todo precision; 100 new Todos across 15/27 archive Records"| H["Zero-Accept Todo list & Cross-Lingual Discovery Gap (No FTS5, Unscored Gist)"]
    I["Owner Corrections"] -.->|"Dead-ended: ignored by va items (ADR 0006 Q8) & untimed in Reading pages"| G
```

### Five High-Leverage Findings Beyond Earlier Repo Notes

Compared against the baseline synthesis in [`voice-archive-problems-2026-12-23.md`](voice-archive-problems-2026-12-23.md), full-text primary literature review and source-code audits surfaced five critical corrections and blind spots:

1. **The 9.5-Day Capture-to-Import Lag Is a First-Order Product Constraint:** Across the 19 `Round 2` `Records`, median `Recorded time` to `Imported time` lag is **9.5 days** (`821,746 s`; max **12.4 days**, [`LOG.md`](../LOG.md#L405), [`02_IMPLEMENTATION_PLAN.md`](../02_IMPLEMENTATION_PLAN.md#L85)). Even 100%-precision `Todo` extraction cannot rescue `"huomenna"` ("tomorrow") if audio sits on the VRC550 for 10 days — explaining why [`due.py`](../../src/voice_archive/due.py#L9-L10) already carries `(window passed before import)` and why low-friction capture/ingest cadence matters as much as LLM prompts.
2. **Mixed Finnish/Czech `Records` Are Architecturally Broken by `multilingual = false`:** To stop Whisper from hallucinating `fi -> cs` flips per 30-second window (`s2k`), [`AsrConfig`](../../src/voice_archive/asr_faster_whisper.py#L51-L53) locks each `Record` to a **single language detected from its first 30 seconds**. Any code-switched Finnish/Czech `Record` guarantees phonetic garbling on all turns in the second language. Pause-chunking + speaker-role-first language identification (`Xu et al. 2026`) was parked in [ADR 0004](../adr/0004-local-finnish-transcription.md#L56) and never tested.
3. **Why Whisper `small`-vs-`large` Is the Wrong Disagreement Pair for Finnish — and Aalto `wav2vec2` CTC Is Already Validated:** Whisper's built-in confidence metrics (`avg_logprob`, `compression_ratio`, `no_speech_prob`) achieve only **23.6% F1** on real-speech Whisper hallucinations, and reference-free LLM hallucination judges achieve only **32.8% F1** (`Jasiński et al. Jun 2026`). Furthermore, `Kocharov, Galama & Räsänen (Sep 2026 v2)` required **cross-architecture `wav2vec2` CTC forced-alignment scores + DTW word logprobs + `BabyHuBERT` (`VTC 2.1`) child-vocalization pre-filtering**, not Whisper `small`-vs-`large` alone. On Finnish, Whisper `small` has weak coverage and shares Whisper's decoder language prior, whereas Aalto's stateless CTC model (`GetmanY1/wav2vec2-xlarge-48l-fi-471k-finetuned`) already beat Whisper `large-v3` on `voice-archive`'s 9 corrected Finnish clips (**16.8% vs. 27.8% normalised `WER`**, [`2026-12-03-rover-arm-c.md`](../plans/2026-12-03-rover-arm-c.md)) and produces **0% fluent semantic fabrications** when acoustic grounding collapses (`Sayed et al. Sep 2026`, `Getman et al. Oct 2026`). `ROVER` failed because it tried to *merge words* across models rather than using CTC frame/alignment posteriors to *gate segment trust*.
4. **`Corrections` Are Currently Dead-Ended Across Both Extraction and Playback:** Human `Corrections` are ignored by `va items` ([ADR 0006](../adr/0006-items-from-machine-text-privatemode.md) `Q8` — locked in after `qwen3:14b` struggled on colloquial `Corrections`, never re-tested on `glm-5.3-flash`), and [`render_record_page`](../../src/voice_archive/reading.py#L217-L220) refuses to render `Corrections` with audio seeking because `Corrections` lack forced-aligned word/segment timestamps.
5. **Explicit vs. Vague `Todos` Should Not Share a Single Zero-Accept `Todo list`:** On `Round 2` `Holdout`, `Todo` precision is **54.4%** (`198/364`), and enabling `todo_pass = true` on `27` real pilot `Records` on `2026-12-13` injected **100 new `Todos` across 15 `Records`** ([`LOG.md`](../LOG.md#L407)). Both human-factors evidence (`Kocielnik et al. CHI 2019`) and open-source failure audits (`Chronicle` July 2026 audit) show that ~46% false alarms in an unreviewed `Todo list` trigger rapid abandonment unless explicit commitments are separated from tentative/vague ideas (`pitäisi`, `ehkä`).

---

## Part 1: Empirical & Architectural Taxonomy of Current `voice-archive` Problems

All figures below come directly from tracked repository records (`[Read: repo record]`).

### 1.1 The ASR Ceiling, Single-Language Clip Lock, and Fluent Autoregressive Fabrications

- **Measured baseline:** Local `faster-whisper` `large-v3` (`language = "auto"`, `languages = ("fi", "cs")`, `multilingual = False`, `beam_size = 5`, `vad_filter = True`, `condition_on_previous_text = True`, [`AsrConfig`](../../src/voice_archive/asr_faster_whisper.py#L45-L58)) achieves **27.8%–30.1% normalised `WER`** on the 17 short `Tuning clips` (`101/363` words on the 9 Finnish clips; `171/568` across 17 clips) and **36%–42% normalised `WER`** on harder multi-speaker / background-noise clips ([ADR 0004](../adr/0004-local-finnish-transcription.md), [ADR 0005](../adr/0005-task-extraction-and-labelled-test.md)).
- **Exhaustive engine sweep (`ADR 0005 (b)–(ae)`):** Ten alternative local, cloud, and ensemble setups failed adoption gates:
  - *Cloud speech APIs & multimodal LLMs:* Azure Speech (`~31%`), Speechmatics (`~31%`), Google Chirp 3 (`31.2%` on 16 clips, timeout on long clip; phrase-set adaptation `35.2%` + pathological token loop in `(ac)`), Gemini 3.5 Flash (`29.9%` vs. `30.1%`, plus `14 -> 53` word hallucination expansion), OpenAI `gpt-4o-transcribe` (`35.2%`), Soniox `stt-async-v6` (`28.0%`, breaking Czech clip `ef488116` at `12/20` and a noisy Finnish clip at `106% WER`, `(ae)`).
  - *Local alternatives & ensembles:* `large-v3-turbo` (`~40%`), Voxtral Mini 3B (`42.8%`), GAIK fine-tuned Whisper (`37.5%`; `Name list` prompt injected `"Arttu"` over common Finnish words in `(z)`), and 2-/3-system `ROVER` (`(q)`, missed strict `WER` gate by `0.3 pp`).
- **Three distinct root causes sit underneath this plateau:**
  1. **Single-language clip lock (`multilingual = False`):** In [`asr_faster_whisper.py`](../../src/voice_archive/asr_faster_whisper.py#L51-L53), `language = "auto"` inspects only the **first 30 seconds** when `multilingual = False`. Turning `multilingual = True` caused false per-window language flips on noisy Finnish (`s2k`, [ADR 0004](../adr/0004-local-finnish-transcription.md)), so it was disabled. As a side effect, genuinely bilingual Finnish/Czech family `Records` transcribe every second-language utterance using the first language's phonology and lexicon.
  2. **`condition_on_previous_text = True` error propagation and n-gram loops:** On the 30-minute dog-walk `Record` (`LOG 2026-11-17`) and noisy passages, conditioning each 30-second window on prior decoded tokens amplifies repetition loops and style drift, while [`scoring.py`](../../src/voice_archive/scoring.py#L31-L35) attaches repeated `Item` `Spans` to their *first* occurrence.
  3. **Autoregressive fluency masking acoustic failure:** When far-field noise, pocket rustle, or overlapping child vocalizations degrade encoder features, Whisper's decoder falls back on its language-model prior and emits **grammatical, plausible Finnish sentences** that were never spoken — defeating downstream text-only LLM judges (`ADR 0005 (al)`).

### 1.2 Whole-`Record` Binary Refusal (`Unclear`) vs. Passage Hallucination (`Memory` Loss)

- **The `Memory` recall cliff:** On `Round 1` (`20` test clips), baseline `notes2` `Memory` recall was **6/22 (27%)** ([`extraction-quality-2026-12-11.md`](extraction-quality-2026-12-11.md)). Fourteen of the 16 missed `Memory` `Labels` live inside **4 long `Records`** (`991` to `8,524` characters; median segment `avg_logprob` `-0.38` to `-0.54`) that the whole-`Record` `Quality gate` or model refused entirely as `Unclear`.
- **The paradox:** Manual inspection (`LOG 2026-12-12`) confirmed that **12 of those 14 missed `Memory` `Labels` are clearly readable inside the existing `Transcriptions`** — clear adult narration islands surrounded by noisy play or Pocket noise.
- **Why naive fixes failed:**
  - Running `notes2` across the full unrefused `Record` hit the `1,536`-token output ceiling on 2 of the 4 long clips (`finish_reason = length`).
  - Splitting the 4 long clips into 20 passage windows (`~1,200` chars, `200`-char overlap) on `qwen3:14b` recovered **10/12 readable `Memory` `Labels`**, but generated **12/49 unsupported `Memories`** and **14/42 unsupported `Summary lines`** (`LOG 2026-12-12`) because local windows lost global context, misclassified live present-tense play (`"katso"`, `"tule tänne"`) as past-tense `Memories`, and faithfully summarized fluent Whisper hallucinations.

### 1.3 `Todo` Precision (~54.4%), Vague-`Todo` Scope Inflation, and Speaker Blindness

- **Measured `Holdout` performance:** On the 19-clip `Round 2` `Holdout` ([ADR 0008](../adr/0008-separate-todo-pass-in-items.md)), `notes2` (`glm-5.3-flash`, reasoning `none`) + `Todo pass` (`glm-5.3`, reasoning `low`, `m4-todo-span-child`) achieved:
  - **Recall:** `78.6%` (`11.0/14` mean across 3 runs; clearing the `75%` gate, vs. `57.1%` without `Todo pass`).
  - **Pooled Precision:** **`54.4%`** (`198/364` predicted `Todos` across runs matched a `Label`; ~45.6% false positives).
  - **False additions per minute:** `0.098/min` (`12.5` false `Todos` over `127.73` audio minutes — passing the lenient `< 0.5/min` gate, yet still adding ~1 false `Todo` per 10 minutes of audio).
- **Real-pilot blast radius:** When `todo_pass = true` was run across `27` real pilot `Records` on `2026-12-13`, it added **100 new `Todos` across 15 `Records`** ([`LOG.md`](../LOG.md#L407)).
- **Two structural drivers of false positives:**
  1. **Vague-`Todo` definition inflation:** In `Round 1`, **22 of 31 `Todo` `Labels` were tagged `vague`** (conditional `"pitäisi"` / "should", `"ehkä"` / "maybe", open musings, bare noun lists) rather than explicit commitments (`9/31`). Training prompts and a dedicated second `Todo pass` to chase `75%` recall over *vague* musings forces the extractor to over-trigger on tentative self-talk, past-tense modal narratives (`LOG 2026-12-11` open guide question), and play dialogue.
  2. **Zero speaker/addressee diarization + subjectless `Summary lines`:** `Transcriptions` merge all voices into one unlabeled stream, and `Summary lines` omit grammatical subjects by design ([`GLOSSARY.md`](../../GLOSSARY.md#L92-L94)). Statements by another adult, playful instructions to a child, and third-party anecdotes collapse into owner `Todos` — acutely risky when the finished `Todo list` goal omits an owner `accept` gate ([`GLOSSARY.md`](../../GLOSSARY.md#L116-L118)).

### 1.4 The 9.5-Day Offline Recorder Lag and `Event time` Fragility

- **Capture-to-import latency (`Q8`):** Across the 19 `Round 2` `Records` (all `clock-checked`), the delay from `Recorded time` to `Imported time` had a **median of 9.5 days (`821,746 s`) and a maximum of 12.4 days (`1,073,177 s`)** ([`LOG.md`](../LOG.md#L405)).
- **Operational impact:** Batch USB transfers from a standalone pocket recorder fit archival durability, but severely degrade *short-horizon prospective memory*. Any spoken `Todo` due within 1–9 days arrives already stale (`(window passed before import)` in [`due.py`](../../src/voice_archive/due.py#L9-L10)).
- **`Event time` parser limits ([`due.py`](../../src/voice_archive/due.py), [`HANDOFF.md`](../../HANDOFF.md#L23)):**
  - Recognizes only a single fixed calendar/relative phrase matching `spoken_window(item["span"])`; multi-day ranges (`"tiistaina tai keskiviikkona"`, `"ensi viikolla maanantaista torstaihin"`) are missed or collapsed without an ambiguity note.
  - Lexical uncertainty veto (`unsure`) collides with Finnish homographs (`"saattaa"` = *"to escort [child to daycare]"* vs. *"might"*; `"varmaa"`).
  - Relies on manual `Clock check` offsets ([ADR 0001](../adr/0001-device-clock-offset-not-zone-rules.md)), leaving a 1-hour uncertainty window across summer/winter time transitions ([`due.py`](../../src/voice_archive/due.py#L46-L56)) and refusing computation (`Recorded time untrusted`) whenever a battery swap or DST change invalidates the last `Clock check`.

### 1.5 Evaluation Circularity, Small-Sample Concentration, and Dead-Ended `Corrections`

| Evaluation / Workflow Gap | Primary Repo Evidence | Consequence |
| :--- | :--- | :--- |
| **Machine-text `Label` circularity** | Since [ADR 0005](../adr/0005-task-extraction-and-labelled-test.md) `(u)`, `Labels` are written by one agent (`Opus 5.5`) from the newest `Transcription`, never from `Original` audio (`Q23` parked). | Measures *LLM agreement with Whisper's caption*, invisible to `Todos`/`Memories` destroyed by ASR errors or hallucinated into fluent Finnish. |
| **Extreme sample concentration** | `24/31` `Round 1` `Todo` `Labels` sit inside **2 clips**; `Round 2` has only **14 `Todo` `Labels` total** (`8` explicit, `6` vague) across 19 clips ([ADR 0008](../adr/0008-separate-todo-pass-in-items.md)). | `±1` matched `Label` swings `Holdout` recall by `7.1 pp`; statistical power is too low to distinguish `5%` improvements from sampling noise. |
| **`va score` 19-clip `Holdout` bug** | [`GATE_CLIPS = 20`](../../src/voice_archive/scoring.py#L19); on 19-clip `Round 2`, `va score` emits `pass: null` and exits `0` ([`M4_END_REVIEW.md`](../M4_END_REVIEW.md) `F5`). | Automated checks cannot gate regressions cleanly on `Round 2`. |
| **Dead-ended `Corrections`** | `va items` always reads `Transcription`, never `Correction` ([ADR 0006](../adr/0006-items-from-machine-text-privatemode.md) `Q8`, [ADR 0008](../adr/0008-separate-todo-pass-in-items.md) `H1`); [`render_record_page`](../../src/voice_archive/reading.py#L217-L220) shows only `Transcription`. | Owner effort spent writing a `Correction` neither improves `Items`/`Todos` nor yields clickable audio-synced playback on `Reading pages`. |

### 1.6 Cross-Lingual Discovery Gap & Audio Lifecycle Tension

- **Discovery gap (`M3` FTS5 unbuilt):** `voice-archive` stores Finnish and Czech `Spans` alongside English `Summary lines` and `Gists`. Without SQLite `FTS5` or morphological normalization/lemmatization, searching an agglutinative language like Finnish (`päiväkoti` vs. `päiväkodissa`, `päiväkotiin`, `päiväkodilta`) fails on surface substrings, shifting retrieval weight onto English `Gists` — which currently have **zero evaluation metric** (`Q8`, [`05_DECISIONS_AND_RISKS.md`](../05_DECISIONS_AND_RISKS.md)).
- **Audio deletion tension ([ADR 0002](../adr/0002-audio-removed-only-after-verified-transcript.md) vs. [`AGENTS.md`](../../AGENTS.md)):** [ADR 0002](../adr/0002-audio-removed-only-after-verified-transcript.md) plans deleting non-`Kept` `Originals` once a `Verified transcript` exists (including `skimmed` verification), directly colliding with [`AGENTS.md`](../../AGENTS.md) (*"Keep original audio authoritative"*) and permanently discarding prosody, laughter, tone, child vocal milestones, and future re-transcription improvements despite tiny storage cost (`~1–3 GB/year` for compressed voice audio).

---

## Part 2: What the Academic Literature Shows

Nine primary papers were read in full (`[Read: full paper]`) specifically targeting `voice-archive`'s empirical bottlenecks, complemented by targeted cross-checks (`[Search summary]` / `[Read: repo record]`).

### 2.1 Anatomy & Detection of Whisper Hallucinations (Why `avg_logprob` and LLM Cleanup Fail)

1. **Jasiński, Barański et al. (Jun 2026), *"From Text Metrics to Model Internals: A Study of Whisper ASR Hallucination Detection"*, [`arXiv:2606.23060v1`](https://arxiv.org/html/2606.23060v1) `[Read: full paper]`:**
   - *Setup:* Built **HALAS**, a human-verified dataset of **3,611 real-speech utterances** (`10.27 h`, Polish/English historical interviews and lectures with realistic background noise and dysfluencies) transcribed by `Whisper large-v3`, where **23.8% (`860/3,611`)** contained genuine hallucinations (repetitions, fabricated phrases, language errors), explicitly separated from benign phonetic misspellings.
   - *Quantitative findings:*
     - **Whisper's native heuristics fail on real speech:** A classifier trained on Whisper's three built-in `Quality gate` metrics (`avg_logprob`, `compression_ratio`, `no_speech_prob`) achieves only **F1 = 23.6%** (Precision `48.2%`, Recall `15.6%`). Because Whisper suppresses `<|nospeech|>` whenever *any* faint speech or babble exists (`no_speech_prob` mean `0.025`), and assigns high `avg_logprob` (`-0.31` vs. `-0.23`) to fluent language-prior hallucinations, whole-`Record` logprob thresholds either miss fabrications or discard entire multi-minute recordings.
     - **LLM text-only hallucination judges also fail:** Even `Gemini 3.0 Flash` given 10 few-shot examples and an explicit Whisper pathology taxonomy achieves only **F1 = 32.8%** (`Qwen3-8B` reaches `27.7%`). Fluent hallucinations look indistinguishable from real speech in text alone — directly explaining why `voice-archive`'s `ADR 0005 (al)` self-check trial failed.
     - **What works without reference text:** External acoustic-alignment and rate checks carry real signal: Characters Per Second (`CPS`, **AUC 68.2%** — catching fast repetition bursts and dropped-audio gaps), LM perplexity (**AUC 66.0%**), and `wav2vec` CTC forced alignment (**AUC 60.8%**). Probing Whisper intermediate decoder hidden states (layers 14–24 via a lightweight BLSTM) reaches **87.6% ROC AUC / 65.5% F1** (`75%` recall on clips `> 8 s`), though `CTranslate2` (`faster-whisper`) does not expose internal decoder activations without running PyTorch/HF Whisper.

2. **Sayed et al. (Sep 2026), *"The Anatomy of an ASR Hallucination"*, [`arXiv:2609.04404v1`](https://arxiv.org/html/2609.04404v1) `[Read: full paper]`:**
   - *Setup:* Evaluated 8 ASR models across 5 architectural families (`Whisper-base`, `Parakeet-TDT`, `Parakeet-CTC`, `HuBERT-CTC`, `canary-qwen-2.5b`, `Qwen2-Audio-7B`, etc.) across 6 controlled acoustic stressors (`WildASR`: far-field room impulse responses, babble/SNR sweeps, reverberation `RT60`, speed, low-pass, mid-utterance noise gaps; `72,000` inferences).
   - *Mechanism:* Under far-field and reverberant audio (the exact acoustic profile of a pocket/tabletop VRC550), **encoder effective rank collapses by 18%–44% in the final 1–2 encoder blocks** (acoustic grounding loss). Cross-model hypothesis disagreement jumps to **90.4% in far-field** and **95.3% across noise gaps**.
   - *Architectural divergence (crucial for `voice-archive`):* Once acoustic grounding fails, **stateless CTC decoders produce 0% fluent off-topic fabrications** (they emit blanks or localized phonetic fragments because frames are conditionally independent), whereas **autoregressive decoders (`Whisper`, Speech LLMs) shift weight onto previously generated tokens and fabricate fluent, grammatical sentences or n-gram loops**.

3. **Sailor et al. (Oct 2026), *"Measuring Local Acoustic Contribution in Speech LLMs via Word-Span Counterfactual Interventions"*, [`arXiv:2610.33077v1`](https://arxiv.org/html/2610.33077v1) `[Read: full paper]`:**
   - *Setup:* Replaced force-aligned 1–4 word audio spans with silence while keeping prefix tokens fixed (`Acoustic Evidence Factor`, $\text{AEF}(w_i) = P_{\text{orig}}(w_i) / P_{\text{masked}}(w_i)$) across 8 benchmarks including spontaneous `AMI` meetings.
   - *Finding:* On **`Whisper-v3`, 36.4% of correctly output words (`37.5%` on spontaneous `AMI` meetings; `30.7%` of multi-word spans)** have low local acoustic contribution (`AEF ≤ 2`), meaning the decoder guessed them largely from linguistic context rather than local audio! Moreover, standard benchmark `WER` has **zero rank correlation (`ρ = 0.03`) with acoustic grounding** — explaining why cloud Speech LLMs with competitive benchmark `WER` (`Gemini 3.5 Flash`, `gpt-4o-transcribe`) still hallucinated wildly on `voice-archive`'s degraded segments.
   - *Ethical risk cross-check:* **Koenecke et al. (ACM FAccT 2024, *Careless Whisper*, [`arXiv:2402.08021`](https://arxiv.org/abs/2402.08021)) `[Search summary]`** showed that ~1% of real-world Whisper outputs contain entire fabricated clauses, with **38% of fabrications introducing false actions, harms, or sensitive attributions** — reinforcing `AGENTS.md`'s rule that `Transcriptions` are machine captions, never verified quotes.

### 2.2 Utterance-Level Trust Selection in Noisy Family & Finnish Audio

4. **Kocharov, Galama & Räsänen (Sep 2026 v2, Tampere University), *"Enabling automatic transcription of child-centered audio recordings from real-world environments"*, [`arXiv:2506.11747v2`](https://arxiv.org/abs/2506.11747) `[Read: full paper — all 24 pages]`:**
   - *Why it directly matches `voice-archive`:* Evaluates natural home/daylong family audio (`Seedlings` + `Warp` child-wearable corpora; overlapping adult speech, child vocalizations, TV/toys, clothing rustle) where out-of-the-box `Whisper large-v2` fails with **51% mean `WER` (52% median `WER`)** on adult speech and **>80% `WER`** on young children.
   - *Full 4-pillar confidence architecture (correcting a common oversimplification):* Their classifier (`Random Forest` / `MLP` predicting whether an utterance has `WER <= 25%`) did **not** rely on `Whisper small` vs. `Whisper large` disagreement alone. Their §3.3 ablation proved that removing **any** of four feature groups degraded selection, while raw acoustic `SNR`/`C50` estimates (` Brouhaha`) added zero value:
     1. **Weak-vs-strong ASR normalized Levenshtein agreement** (`word` and `char` distance),
     2. **Word-level DTW token log-probabilities** (`mean`, `min`, `max` via `whisper-timestamped`),
     3. **Cross-architecture `wav2vec2` CTC forced-alignment word log-probabilities** (`mean`, `min`, `max` via `whisperX` alignment),
     4. **Duration & word-count rate features** (catching rate anomalies / hallucinations).
   - *Crucial pre-ASR step:* In their fully automatic pipeline (§2.2, Fig. 6), raw audio is **first segmented by `Voice Type Classifier` (`VTC 2.1` / `BabyHuBERT`, `LAAC-LSCP/VTC`)** into `FEM` (female adult), `MAL` (male adult), `KCHI` (key child), and `OCH` (other child), routing **only adult turns** to ASR + confidence gating!
   - *Quantitative outcome:* Selecting the top **30% reliable adult utterances** cut mean `WER` from **51% -> 16% (median `WER` `0%`!)** on manual segments, and achieved **18%–33% mean `WER` (3%–17% median `WER`, retaining 22%–32% of turns)** in the fully automatic `VTC 2.1` pipeline.

5. **Getman, Grósz, Lehtonen & Kurimo (Oct 2026, Aalto University & KAVI National Audiovisual Institute), *"From 2.1M Hours of Raw Broadcast Audio to Finnish Speech SSL: Confidence Filtering and Architectural Analysis at Scale"*, [`arXiv:2610.13102v1`](https://arxiv.org/html/2610.13102v1) `[Read: full paper]`:**
   - *Setup:* Processed **2.1 million hours** of raw Finnish TV/radio archive audio (music, jingles, noise, overlapping chatter, Swedish/English/other foreign speech) and evaluated across **5 Finnish ASR domains** including **colloquial spontaneous Finnish (`Lahjoita puhetta` / Donate Speech, `LP`)**.
   - *Key Finnish finding:* Using a fine-tuned Finnish `wav2vec 2.0` CTC model's **mean non-blank character log-probability** ($C_{\text{char}} = \frac{1}{|S|} \sum_{t \in S} \log P(y_t^* \mid x)$, threshold `C_char ≥ -0.1`) simultaneously rejects **noisy/unintelligible Finnish audio AND ~99% of non-Finnish segments**, outperforming a dedicated `SpeechBrain ECAPA-TDNN` + `fastText` language-ID pipeline by **3%–7% relative `WER`** across colloquial Finnish test sets!
   - *Direct synthesis for `voice-archive`:* Because `voice-archive` already tested Aalto's `GetmanY1/wav2vec2-xlarge-48l-fi-471k-finetuned` locally (`16.8%` vs. Whisper's `27.8%` `WER` on the 9 corrected Finnish clips, [`2026-12-03-rover-arm-c.md`](../plans/2026-12-03-rover-arm-c.md)), **pairing `faster-whisper large-v3` (punctuated text) with Aalto Finnish `wav2vec2` CTC (`C_char` + Levenshtein/forced-alignment agreement) gives `voice-archive` a natively Finnish, truly orthogonal cross-architecture segment `Quality gate`**, far superior to `Whisper small` (which has poor Finnish `WER` and shares Whisper's autoregressive biases).

### 2.3 Why Prompt `Name list` Biasing Hit a Ceiling (and Triggered Loops)

6. **Cochran, Dodson & Nore (Aug 2026), *"No Detectable Change in Side-Level WER from Prompt-Level Context: A Preregistered Ablation on a Production Oral-History Corpus"*, [`arXiv:2608.28875v1`](https://arxiv.org/html/2608.28875v1) `[Read: full paper]`:**
   - *Setup:* Preregistered paired ablation across **10.6 hours (`14` digitized analog cassette sides, ~100k words)** of noisy oral-history recordings (`gpt-4o-transcribe` primary, `gemini-2.5-flash` exploratory), comparing full prompt context (speaker names, historical summary, 34-term domain `Name list`) against empty prompts.
   - *Findings:*
     - **Null overall `WER` effect:** Mean `WER` was `11.6%` without context vs. `12.1%` with full context (`+0.6` pt, BCa 95% CI `[-1.1, +1.0]`, Wilcoxon `p = 0.67`). Even run-to-run temperature-0 decoding stochasticity (`|run2 - run1|`) exceeded the prompt effect.
     - **Mathematical upper-bound dilution (§5.4):** Listed `Name list` words accounted for `4.6%` of spoken tokens (`4,578/99,450`). Even when context improved aligned listed-word `WER` by `1.7 pp` (`13.8% -> 12.1%`), `0.046 * 1.7 pp = 0.08 pp` overall `WER` impact.
     - **Catastrophic unaligned injection on degraded audio:** On unstable acoustic segments (`gemini-2.5-flash`), prompt context injected **unaligned `Name list` terms into repetition loops (`46x` to `3,924x` repeats)** and degraded unlisted-word `WER` from `36.3%` to `41.0%`.
   - *Implication for `voice-archive`:* Explains `ADR 0005 (z)` (GAIK overwriting common Finnish words with `"Arttu"`) and `(ac)` (Chirp 3 phrase-set looping). A `Name list` belongs in **post-ASR extraction/review (`GLM-5.3-Flash`, already active)** or constrained span correction, **not** injected unconditionally into noisy acoustic decoding prompts.

### 2.4 Child–Adult Speaker-Role & Multilingual Diarization

7. **Xu, Feng, Narayanan et al. (Aug 2026, USC SAIL), *"Speaker Role and Language Diarization for Analyzing Multilingual Interviews for Language Proficiency of Older Adults"*, [`arXiv:2608.09032v1`](https://arxiv.org/html/2608.09032v1) `[Read: full paper]`:**
   - *Setup:* Joint frame-level (`20 ms`) speaker-role diarization and language diarization on **300 spontaneous multilingual/code-switched recordings** (`English/Spanish` and `English/Mandarin`) using frozen `Whisper` (`Small` / `Large-v3`) and `MMS` encoders with a lightweight 3-layer 1D-CNN head (`+ optional rank-8 LoRA`).
   - *Findings:*
     - Even a frozen `Whisper-Small` encoder achieves **20.4%–21.6% speaker-role DER (`4.3%–5.8%` role confusion)** without speaker enrollment, building on USC SAIL's finding that Whisper encoder representations outperform `pyannote` and `WavLM` on **child-vs-adult role separation** because Whisper encodes lexical-prosodic role cues alongside voice timbre.
     - **Cascaded role-first ordering beats language-first:** Running speaker-role segmentation *before* language identification reduces language confusion on short code-switched turns (`16.7%` language DER).
   - *Complement:* **Charlot et al. (Jun 2026, [`arXiv:2606.01134`](https://arxiv.org/abs/2606.01134)) `[Read: repo record]`** confirm on home family audio that standard `pyannote.audio 3.1` degrades from `~12%` clean DER to **`41.6%` DER** around children's high-pitch/short vocalizations unless fine-tuned (`26.9%` DER) or paired with `VTC 2.1 / BabyHuBERT` (`Kocharov et al. 2026`).

### 2.5 Spoken Commitment Pragmatics, False-Alarm Asymmetry, and Episodic Voice Retrieval

8. **Spoken Action Items & Asymmetric User Trust (`Morgan et al. 2006 / Purver et al. 2007`; `Kocielnik et al. CHI 2019`; `Dhuliawala et al. CoVe 2023`; `Han et al. 2023`) `[Read: repo record / Search summary]`:**
   - In multi-party spontaneous speech (`ICSI` meeting act studies, `Morgan et al. 2006`, `Purver et al. 2007`), reliable action items require separating **illocutionary commitment** (explicit first-person intent/obligation + owner acceptance) from open deliberation; flat single-label classifiers plateau around `F1 ~ 0.35–0.44` when tentative talk is lumped with explicit commitments.
   - **Kocielnik et al. (CHI 2019)** demonstrated experimentally on personal AI assistants that **at identical accuracy, a high-recall / false-positive-heavy assistant suffers significantly lower perceived accuracy and user acceptance than a high-precision / conservatively selective assistant**, unless uncertain items are visually segregated as tentative suggestions.
   - **Dhuliawala et al. (`arXiv:2309.11495`, CoVe)** show that verification questions only curb hallucinations when the verifier runs **factored / blind to the draft extraction** (answering from the source `Span` alone whether the speaker committed to a future action, rather than confirming a drafted `Todo`).

9. **Episodic Voice-Memory Retrieval & Long-Term Stewardship (`Li, Zhang & Ma 2024, OmniQuery`; `Rahman et al. Sep 2026, MeBo`; `Petrelli et al. CHI 2010`) `[Read: full paper]`:**
   - **Li, Zhang & Ma (Sep 2024 / CHI), *"OmniQuery: Contextually Augmenting Captured Multimodal Memory to Enable Personal Question Answering"*, [`arXiv:2409.08250v1`](https://arxiv.org/html/2409.08250v1) `[Read: full paper]`:** In a **1-month diary study collecting 299 authentic personal-memory queries**, only **25.1% (`75/299`)** were direct single-record content lookups! **35.5% (`106/299`)** were context-filtered queries (time window, people present, recurring activity) and **38.9% (`116/299`)** were hybrid multi-record queries requiring **7-day sliding-window composite episode linking** (`71.5%` QA accuracy, **`+27.6 pp`** over standard single-chunk RAG). Plain single-`Record` `Gists` fail on nearly three-quarters of real personal memory questions.
   - **Rahman, Nasri, Vaidya et al. (Sep 2026), *"MeBo Leaves a Piece of You Behind: Designing a Relational Voice-Based Memory Companion for Older Adults"*, [`arXiv:2609.24706v1`](https://arxiv.org/html/2609.24706v1) `[Read: full paper]`:** Across participatory evaluation (`n = 20`, **SUS = 87.75**), users valued voice archives primarily for **authentic vocal presence, emotional prosody, and relational storytelling anchored to concrete cues**, while demanding strict offline/owner governance (*"As long as it's not connected to an online AI"*). Conversely, transcription errors in cherished stories and unprompted resurfacing of sensitive memories eroded trust — reinforcing **Petrelli et al. (CHI 2010, *FM Radio*)**, where decades later families prized ambient/emotional audio texture (`Originals`) far above sterile text transcripts.

---

## Part 3: Existing Projects & Applications — Comparative Methodology Assessment

Ten comparable open-source systems, archival platforms, and commercial voice-memory products were audited at the architecture and source-code level (`[Read: source code]` / `[Read: project docs]`).

### 3.1 Comparative Methodology Matrix

| System | Target Use Case & Stack | Capture & Ingest Cadence | ASR & Pre/Post Audio Hygiene | Speaker / Child / Multilingual Handling | Extraction Grounding & Guards | Evaluation Methodology | Verdict for `voice-archive` |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`voice-archive`** *(baseline)* | Private family & self-talk archive (`FI`/`CS`), Python + SQLite/JSON `Sidecars` | Offline Kodak VRC550 -> USB batch (**9.5d median lag**) | Local `faster-whisper large-v3`, `multilingual=False`, whole-`Record` `Quality gate` | None yet; single-language 30s lock breaks mixed `FI`/`CS` | **Best-in-class:** exact `Span`, date/number/name guards ([`items.py`](../../src/voice_archive/items.py)), [`due.py`](../../src/voice_archive/due.py) | `Round 1` `Tuning clips` (`30`) + `Round 2` `Holdout` (`19`), but LLM-on-`Transcription` `Labels` | Leads on provenance & guards; blocked on segment gating, speaker roles, & capture lag. |
| **`fastrepl/anarlog`** *(ex-Hyprnote, 13.3k★, MIT)* `[Read: source code]` | Local-first meeting notepad, Rust/Tauri + SQLite + Markdown | Live desktop mic + system audio | **`crates/vad-masking` zeroes non-speech frames (`frame.fill(0.0)`)** before batch Whisper | **`crates/voiceprint` bidirectional unique cosine match** (`score >= 0.62`, `margin >= 0.08`) | Merges user's sparse typed notes + transcript; prompt-templated summaries | `crates/template-eval`: structural Markdown snapshot checks (`mdgen.rs`), not factual recall | **Adopt** `vad-masking` frame zeroing & bidirectional `MIN_UNIQUE_MARGIN` voiceprint rule. |
| **`screenpipe/screenpipe`** *(22.8k★)* `[Read: source code]` | 24/7 local screen + audio lifelog, Rust + SQLite `FTS5` + MCP | Continuous background 10–30s overlapping chunks | **`text_utils.rs` DP LCS chunk-seam dedup + `collapse_ngram_loops`** (`2..8`-grams >=5x) | `pyannote` segmentation + speaker embeddings | Unverified RAG / agent queries over raw FTS5 chunks | `screenpipe-audio-eval` & `meeting-eval` harnesses | **Adopt** deterministic `collapse_ngram_loops` + LCS seam dedup for passage/chunk decoding. |
| **`Hornbaek/faster-notes-app`** *(2026)* `[Read: source code]` | Windows local `faster-whisper` + Ollama + phone PWA | **Offline `IndexedDB` phone queue -> LAN same-origin HTTPS (`:8766`)** | `faster-whisper` (`lang_choice` forced vs. `language` detected stored separately) | None; single-speaker assumption | Raw Ollama JSON skills (`quick-note.md`); **deletes uploaded audio after job!** | 18 unit/smoke tests; **zero WER or extraction accuracy eval** | **Adopt** zero-cloud LAN PWA `IndexedDB` upload pattern (for `S24` in `M6+`); **reject** audio deletion & unguarded extraction. |
| **`nikoloside/voice-notes`** *(Dec 2026, MIT)* `[Read: project docs]` | Local voice-note knowledge graph, Python + `faster-whisper` + Ollama | Manual file / mic drop into per-note folder | Forced language flag (`VOICE_NOTES_LANGUAGE`); 60s chunks | None | 3-layer sequential Ollama map-reduce (`L1` clean -> `L2` compress -> `L3` JSON) | None | Portable per-note folder ethos aligns with `Sidecars`, but 3-layer LLM rewrite compounds ASR hallucinations. |
| **`BasedHardware/omi`** *(14.2k★, MIT)* `[Read: source code]` | Wearable continuous voice companion, Python + cloud/hybrid | BLE pendant streaming to phone -> server | Streaming STT (Deepgram / Whisper) | **Owner voiceprint gate required** before attributing owner memories; commitment check on tasks | Prompt rules + speaker attribution gate | **Strongest OSS eval:** `memory_accuracy` (`keep` + `must_not_keep` traps + paired `clean` vs `pipeline` perturbation) | **Adopt** `must_not_keep` trap taxonomy & paired `Correction`-vs-`Transcription` scoring. |
| **`Ushadow-io/chronicle`** *(AGPL-3.0)* `[Read: project docs]` | Self-hosted wearable -> Obsidian vault pipeline | BLE / phone continuous stream | Self-hosted Whisper / Parakeet + `pyannote` | Low `0.15` speaker similarity threshold (**failed badly in audit**) | LLM extraction into Markdown vault without deterministic verb/span guards | July 2026 audit (`169` convs): **261/396 tasks lacked source verb; 63% speaker matches < 0.5** | **Definitive cautionary tale:** validates `voice-archive`'s strict guards & high speaker-margin requirement. |
| **`murtaza-nasir/speakr`** *(4.3k★, AGPL-3.0)* `[Read: source code]` | Self-hosted audio transcriber & chat, Python/Flask | Web browser recording or file upload | Whisper / ASR API + segment indexing (`S1..Sn`) | Isolated per-sample voice profiles (`>=15s`, outlier rejection, removable samples) | **`citations.py` `[S12 "exact words"]` grammar** verified via normalized substring against segment `S12` | Unit tests; no empirical precision/recall benchmark | **Adopt** segment-ID citation `[S12 "..."]` to eliminate whole-text substring collisions on long `Records`. |
| **`OHMS` & `Oral-History.Digital`** *(Archival)* `[Search summary]` | Museum & university oral-history archives (`BASS` / `WebMAUS`) | Curated batch archive ingest | ASR draft + **`WebMAUS` forced alignment** of human-edited text to audio | Interviewer / interviewee track or role metadata | **Time-coded thematic index points** decoupled from full verbatim transcription | Archival QA & phonetic alignment tolerances | **Adopt** 2-tier indexing (thematic audio anchors vs. full `Verified transcript`) + forced alignment for `Corrections`. |
| **`Aikuma` / `Lig-Aikuma`** *(Doc. Linguistics)* `[Search summary]` | Low-resource & endangered-language field archiving | Mobile/field recording + linked **oral respeaking** | Links original noisy audio to clean **spoken commentary / careful respeaking** | Solo adult respeaker separates complex multi-party field audio | Human spoken metadata & time-aligned oral translation/summary | Field linguistics corpus verification (`Prud'hommeaux et al. 2021`) | **High-leverage workflow pattern:** 10s spoken "voice tag" after a noisy family moment bypasses `40% WER` & typing! |
| **`Remento` / `AudioPen` / `Voicenotes.com`** *(Commercial)* `[Search summary]` | Consumer storytelling (`Remento`) & cloud thought capture | Prompted QR/app capture or instant phone dictation | Cloud ASR + aggressive **LLM prose rewriting** / flat vector RAG | Single-speaker assumption (`Remento` prompts solo storyteller) | **Anti-grounded:** rewrites dysfluent speech into polished first-person prose | Closed commercial UX metrics | **Reject prose rewriting** (hides ASR fabrications); note `Remento`'s cue-prompted solo capture UX. |

---

### 3.2 Deep Critique of Key Methodologies

#### 1. Audio Pre-Masking & Deterministic Loop/Seam Hygiene (`Anarlog` & `Screenpipe`)
- **What we verified in code:**
  - In `fastrepl/anarlog` (`crates/vad-masking/src/masking.rs`, `[Read: source code]`), audio buffers are passed through `StreamingVad` *before* batch Whisper runs, and every non-speech frame is **zeroed in place (`frame.fill(0.0)`)** while preserving exact sample offsets and timestamps (`Originals` remain untouched on disk; only the transient PCM buffer fed to ASR is masked). Unlike `faster-whisper`'s built-in `vad_filter = True` (which slices and concatenates segments, altering 30-second window packing), zero-masking preserves timeline geometry while starving Whisper's decoder of pocket-rustle noise frames that trigger `<|nospeech|>` suppression hallucinations.
  - In `screenpipe/screenpipe` (`crates/screenpipe-audio/src/transcription/text_utils.rs`, `[Read: source code]`), two pure deterministic functions wrap ASR output: `longest_common_word_substring` (dynamic-programming seam deduplication across overlapping audio windows) and `collapse_ngram_loops` (collapsing `2..8`-gram phrase loops repeated `>= 5` times, unigrams `>= 6` times, and truncated trailing loop tails at chunk edges).
- **Assessment for `voice-archive`:** Both mechanisms are 100% local, zero-LLM, deterministic, and preserve `Originals` and raw segment provenance if stored as a derived hygiene flag before `va items`.

#### 2. High-Margin Voiceprint Gating vs. Low-Threshold Contamination (`Anarlog`, `Speakr`, `Omi` vs. `Chronicle`)
- **What we verified in code & audits:**
  - `Chronicle`'s July 2026 audit (`memory-rebuild-audit-2026-07-16.md`, `169` conversations, `[Read: project docs]`) exposes what happens when speaker attribution uses a permissive cosine similarity threshold (`0.15`, where `63%` of assigned segments scored `< 0.50`) and unguarded LLM task extraction (`261/396` generated tasks did not even contain their action verb in the transcript): **speaker misattribution cascaded into corrupted memory facts, misassigned tasks, and unusable Obsidian notes**.
  - Conversely, `fastrepl/anarlog` (`crates/voiceprint/src/matching.rs`, `[Read: source code]`) extracts embeddings only from **up to 3 non-overlapping clean speech spans (`1.5 s – 10.0 s`)** per diarized cluster and enforces a **bidirectional unique best match** (`MIN_UNIQUE_SCORE = 0.62` **and** `MIN_UNIQUE_MARGIN = 0.08` over both the second-best enrolled human and the second-best cluster in the recording). Anything below the margin stays `"unassigned"` rather than guessing!
- **Assessment for `voice-archive`:** For a family archive with one primary adult owner, occasionally another adult, and young children, **high-margin abstention (`owner` vs. `child` vs. `other/unknown`)** is vastly safer than forced diarization clustering. An enrolled 30-second clean owner voiceprint + `VTC 2.1 / BabyHuBERT` child-speech detector can abstain safely whenever overlap or distance degrades similarity.

#### 3. Offline-First Phone Queue -> Same-Origin LAN Ingest (`Faster Notes` vs. `voice-archive`'s 9.5-Day Lag)
- **What we verified in code:** `Hornbaek/faster-notes-app` (`PROJECT_REFERENCE.md`, `store.py`, `[Read: source code]`) runs a dual-port local server on the owner's PC: `127.0.0.1:8765` for desktop review and `0.0.0.0:8766` (self-signed TLS) serving **both** an installable mobile PWA and the `/api/upload` endpoint from the **exact same HTTPS origin**. On the phone (`S24`), voice notes record offline into browser `IndexedDB` and automatically flush over home Wi-Fi when the desktop server is reachable — **zero cloud relay, zero UpCloud server, zero CORS/Tailscale complexity**.
- **Where `Faster Notes` fails:** Once the job finishes, `Faster Notes` **deletes the uploaded audio file**, applies zero `Span` or entity verification to Ollama's JSON output, and has zero accuracy benchmarks.
- **Assessment for `voice-archive`:** When `voice-archive` evaluates secondary `S24` phone capture in `M6+` ([`01_PRODUCT_SCOPE.md`](../01_PRODUCT_SCOPE.md)) to eliminate the **9.5-day VRC550 import lag** for time-sensitive `Todos`, `Faster Notes`'s offline `IndexedDB` -> same-origin LAN HTTPS ingest (paired with `voice-archive`'s immutable SHA-256 `Original` retention instead of deletion) completely avoids running an internet-facing `UpCloud` relay.

#### 4. Segment-Indexed Citations (`Speakr`) & Trap-Based Paired Evaluation (`Omi`)
- **Segment-ID grounding (`murtaza-nasir/speakr`, `src/services/citations.py`, `[Read: source code]`):** Requiring the LLM to cite `[S12 "exact words"]` and verifying the normalized substring against segment `S12` specifically (rather than searching the entire `8,500`-char `Record` text as [`scoring.py`](../../src/voice_archive/scoring.py#L31-L35) currently does) eliminates first-occurrence timestamp collisions on repeated phrases and naturally supports passage-level extraction on long `Records`.
- **Adversarial trap evaluation (`BasedHardware/omi`, `backend/evals/memory_accuracy/README.md`, `[Read: source code]`):** `Omi` explicitly separates `keep` items from **`must_not_keep` traps** (*other speaker's 1st-person statement, child/play pretend, background media, jokes, hypotheticals, plans retracted later in the same clip*) and scores every extractor on **both `clean` text and `pipeline`-perturbed text** so ASR/diarization damage is measured separately from prompt reasoning damage. `voice-archive` already possesses `Corrections` on 17+ clips — running `va items` on paired `(Correction, Transcription)` costs pennies and immediately isolates ASR damage from LLM extraction error!

#### 5. Archival & Documentary-Linguistics Paradigms (`OHMS` / `WebMAUS` & `Aikuma` Oral Metadata)
- **Forced alignment of `Corrections` (`Oral-History.Digital` / `WebMAUS` / `wav2vec2` CTC alignment):** Oral-history platforms never discard audio synchronization when a human edits a transcript; they run forced alignment (e.g., `ctc-forced-aligner` or Aalto `wav2vec2` Viterbi alignment) to map corrected words back onto audio timestamps. Doing this locally in `voice-archive` would immediately unlock audio-synced `Corrections` in [`reading.py`](../../src/voice_archive/reading.py#L217-L220).
- **Spoken metadata / oral respeaking (`Aikuma`, `Bird et al.`):** Field linguists working in noisy, multi-speaker, low-resource settings discovered that typing full transcriptions of noisy group recordings is unsustainable (`Prud'hommeaux et al. 2021` measured `6–10x` real-time human effort even with ASR drafts). Instead, `Aikuma` lets the user record a **10-second clean solo-adult oral summary** linked to the noisy recording. On a Kodak VRC550, speaking a 10-second solo recap right after a noisy 15-minute family scene (*"Muisto: oltiin pulkkamäessä ja..."*) yields an ~85%+ intelligible solo segment without typing a single character.

---

## Part 4: Decision-Gated, Hypothesis-Driven Recommendations

> [!WARNING]
> **Respecting the Active `M5` Pilot & `Holdout` Discipline**
> `M5` real-use pilot is active until **`2027-01-05`** ([`HANDOFF.md`](../../HANDOFF.md#L3)). Under [ADR 0008](../adr/0008-separate-todo-pass-in-items.md) `H7` and [`GLOSSARY.md`](../../GLOSSARY.md#L50-L52), **no model, prompt, or `Quality gate` change should be deployed during the pilot**, and `Round 2` (`19` clips) has already been consumed once as a `Holdout` for `ADR 0008` — any post-pilot tuning must be developed on `Tuning clips` (`Round 1`) and verified once on a fresh `Round 3` `Holdout` (or audio-labelled `Holdout`).

### Phase 0: Now Through `2027-01-05` (`M5` Pilot Review Protocol)

At the `2027-01-05` pilot review, collect four concrete empirical measurements from real pilot usage before writing new pipeline code:
1. **Audit the 100 `Todo pass` additions (`2026-12-13` re-run across `27` `Records`):** Categorize owner `va decide` dismissals into four buckets: *(a) vague self-talk/musing (`pitäisi`/`ehkä`)*, *(b) adult-to-child play or other speaker*, *(c) ASR hallucination / mistranscription*, *(d) valid `Todo` that already expired during the ~9.5-day VRC550 import lag*.
2. **Resolve the `ADR 0002` vs. `AGENTS.md` audio-removal conflict on paper:** Amend [ADR 0002](../adr/0002-audio-removed-only-after-verified-transcript.md) so `Originals` are **kept by default indefinitely** (`~1–3 GB/yr` encrypted in restic `Snapshots`), restricting deletion to explicit manual owner purge (`trash` / unwanted accidental pocket recordings) rather than routine post-verification cleanup.
3. **Fix `va score` [`GATE_CLIPS`](../../src/voice_archive/scoring.py#L19) reporting ([`M4_END_REVIEW.md`](../M4_END_REVIEW.md) `F5`):** Never exit `0` with `pass: null` when clip count `< 20`; exit non-zero or require an explicit `--allow-partial-round` flag.

---

### Post-`2027-01-05` Ranked Experimental Hypotheses (Zero Cloud Audio)

Every hypothesis below runs **100% locally on audio** (sending zero `Originals` to cloud APIs) and uses only the existing attested Privatemode text endpoint (`GLM-5.3-Flash` / `GLM-5.3`) or local models where text is already approved.

#### H1 (Highest Leverage — Fixes Problem 2 & 1.3): Segment-Level Cross-Architecture Trust Gate (`Whisper large-v3` + Aalto Finnish `wav2vec2` CTC + `CPS`/Loop Hygiene)
- **Mechanism:** Replace whole-`Record` `Unclear` refusal on long `Records` (`> 60 s`) with **utterance/window-level trust scoring** grounded in `Kocharov et al. (2026)`, `Getman et al. (2026)`, `Sayed et al. (2026)`, and `Jasiński et al. (2026)`:
  1. Apply deterministic `Screenpipe`-style `collapse_ngram_loops` (`text_utils.rs`) and flag segments with anomalous `CPS` (`> 22 chars/s` or `< 2 chars/s` on speech-active spans).
  2. For Finnish segments, run the already-downloaded local Aalto CTC model (`GetmanY1/wav2vec2-xlarge-48l-fi-471k-finetuned`) to compute **mean non-blank CTC character log-probability** (`C_char`, `Getman et al. 2026`) and **normalized character Levenshtein agreement** against `faster-whisper large-v3` (`Kocharov et al. 2026`). (For Czech segments, use `wav2vec2` Czech CTC forced-alignment score + Whisper word-level DTW `min/mean` logprob.)
  3. Extract `Items` **only from trusted windows** using `Speakr`-style segment IDs (`[S14 "exact span"]`), rendering skipped noisy intervals explicitly as `[03:10–04:45 audio unclear — listen]` rather than refusing the entire 15-minute `Record` or feeding fluent Whisper hallucinations to the LLM.
- **Falsifiable Gate on `Tuning clips`:** Recovers `>= 9/12` readable `Memory` `Labels` across the 4 long `Round 1` `Records` while keeping unsupported `Memories` `<= 10%` (down from `12/49 = 24.5%` in the un-gated `qwen3:14b` passage trial).

#### H2 (High Leverage — Fixes Problem 3): Two-Tier Commitment Split (`Todo` vs. Tentative Idea/`Memo`) + Factored Span Verification
- **Mechanism:**
  1. Settle the labelling guide (`HANDOFF.md` line 26) and `Todo list` UX around **illocutionary commitment** (`Morgan et al. 2006`, `Kocielnik et al. CHI 2019`):
     - **Auto-surfaced `Todo list`:** Only **explicit future commitments** by the owner (clear action verb + intent/obligation).
     - **Review queue / `Memo` (`unsure = true`):** Vague conditionals (`pitäisi`, `voisi`, `ehkä`, bare noun lists) route to `va review` or a separate *"Possible ideas"* section rather than polluting the zero-accept `Todo list`.
  2. Add a cheap **factored verification prompt** (`CoVe`, `Dhuliawala et al. 2023`) on `Todo pass` additions: a stateless `GLM-5.3-Flash` call sees **only the candidate `Span`** (blind to the drafted `Summary line`) and answers three binary checks: *(i) Is a concrete future action stated? (ii) Is it live present-tense speech/play right now? (iii) Is it purely hypothetical/past regret?*
- **Falsifiable Gate on `Tuning clips`:** Raises `Todo` precision from `~54%` to `>= 75%` while holding explicit-`Todo` recall `>= 80%`.

#### H3 (High Leverage — Fixes Problem 1.1 & 3): Local Child/Adult Role Pre-Tagging (`VTC 2.1` / Whisper-Encoder Head) + Pause-Chunked `FI`/`CS` Language Routing + High-Margin Owner Voiceprint
- **Mechanism:**
  1. Run local **child/adult voice-type detection** (`VTC 2.1 / BabyHuBERT` from `Kocharov et al. 2026`, or a lightweight classifier over frozen `faster-whisper` encoder features per `Xu et al. 2026`) plus an optional **30-second enrolled owner voiceprint** using `Anarlog`'s strict bidirectional margin (`score >= 0.62`, `margin >= 0.08`, else `unknown`).
  2. Partition long/mixed `Records` at natural pauses (`>= 1.5 s` via `StreamingVad`, optionally zero-masking non-speech frames per `Anarlog` `vad-masking`) and run **`fi`/`cs` language detection per pause-bounded speaker turn** instead of locking the entire `Record` to the first 30 seconds (`multilingual = False` in [`AsrConfig`](../../src/voice_archive/asr_faster_whisper.py#L51-L53)).
  3. Pass `[speaker_role: owner | child_scene | unknown]` metadata into `va items`: auto-suppress `Todo pass` inside `child_scene` passages unless `owner` self-talk is detected, while tagging `child_scene` passages as candidate `Growth log` audio anchors (`Listen line` + timestamp).
- **Falsifiable Gate:** Eliminates whole-clip wrong-language lock on mixed `FI`/`CS` test clips without reintroducing `s2k` false `fi -> cs` flips on pure Finnish `Tuning clips`, and cuts child-play false `Todos` by `>= 50%`.

#### H4 (Medium-High Leverage — Fixes Problem 5): Paired `(Correction, Transcription)` Diagnostic & Forced-Aligned `Corrections`
- **Mechanism:**
  1. Run `notes2` (`glm-5.3-flash`) + `Todo pass` (`glm-5.3`) offline once on the existing `Corrections` vs. `Transcriptions` (`Omi` paired `clean`-vs-`pipeline` methodology) and unlock `va items` on `Corrections` ([ADR 0006](../adr/0006-items-from-machine-text-privatemode.md) `Q8` re-test on `GLM-5.3-Flash`).
  2. Run local CTC forced alignment (Aalto `wav2vec2` for `fi`, multilingual MMS/`wav2vec2` for `cs`) on `Corrections` to attach segment timestamps so [`render_record_page`](../../src/voice_archive/reading.py#L204-L230) plays audio-synced `Corrections`.
  3. Add **15–20 owner audio-labelled clips** (`Original`-first `Labels`, including an `Omi`-style `must_not_keep` trap list) before closing `M5`/`M6` so `voice-archive` measures true *audio-to-`Item` recall* rather than Whisper-caption circularity.

#### H5 (Medium-High Leverage — Fixes Problem 4): Two-Speed Capture / Same-Origin LAN Queue + `Aikuma` 10-Second Spoken Recap Habit
- **Mechanism:**
  1. **Zero-code habit testable immediately:** After a noisy 10-minute family scene on the VRC550, record a **10-second solo close-talk spoken tag** (*"Muisto: ..."* or *"Muista huomenna: ..."*). Close-talk solo adult speech drops `WER` dramatically without any model change.
  2. **For `M6+` time-sensitive `Todos` (solving the 9.5-day VRC550 lag without `UpCloud`):** Adopt `Faster Notes`'s **offline `IndexedDB` phone PWA -> same-origin home-LAN HTTPS ingest** from the `S24` directly into `<Archive root>` (retaining immutable `Originals`), reserving the Kodak VRC550 for deep archival / child / distraction-free capture where a weekly USB import is harmless.

#### H6 (Medium Leverage — Fixes Problem 6): Bilingual SQLite `FTS5` + Multi-`Record` Episode Context (`M3` Completion)
- **Mechanism:** Build `<State root>/index.sqlite` (`FTS5`, rebuildable derived state) indexing:
  - Raw `Transcription` + `Correction` tokens, **Voikko / UralicNLP Finnish lemmatized stems** (so querying `päiväkoti` matches `päiväkodissa` / `päiväkotiin`) and Czech normalized stems, plus English `Summary lines` and `Gists`.
  - Group `Records` captured within a configurable temporal window (e.g., same walk / same afternoon, inspired by `OmniQuery`'s temporal episode clustering) in `Reading pages` and search results.

---

### Explicit Dead Ends — What *Not* to Spend Engineering Time On

1. **Testing more general-purpose cloud ASR APIs or multimodal Speech LLMs on raw audio:** Ten trials (`ADR 0005 (b)–(ae)`) plus `Sailor et al. (Oct 2026)` prove benchmark `WER` does not correlate (`ρ = 0.03`) with local acoustic grounding on noisy home audio, while sending family audio to third-party clouds weakens privacy for zero net gain.
2. **Injecting `Name list` hotwords/prompts into acoustic ASR decoding:** `Cochran et al. (Aug 2026)` (`arXiv:2608.28875`) and `voice-archive`'s own `(z)` and `(ac)` trials prove prompt vocabulary biasing yields negligible overall `WER` change (`< 0.1 pp` upper bound) while causing unaligned `Name list` repetition loops on degraded audio. Keep `Name list` post-ASR in `va items`.
3. **LLM text-only "cleanup" or text-only hallucination filtering of Whisper `Transcriptions`:** `Jasiński et al. (Jun 2026)` (`F1 = 32.8%`), `nikoloside/voice-notes` / `AudioPen` prose-rewriting failure modes, and `voice-archive` `(al)` prove text-only LLMs cannot tell fluent Whisper fabrications apart from true speech and only launder machine errors into authoritative-sounding prose.
4. **Word-level `ROVER` voting to produce a merged transcript:** `ADR 0005 (q)` already closed `ROVER`; cross-architecture models (`Whisper` + `wav2vec2` CTC) pay off as an **orthogonal segment `Quality gate`**, not as a word-level text blender.

---

## Primary Sources & Verification Log

### Repository Primary Records (`arousku/voice-archive`, commit `6c01846`)
- [`README.md`](../../README.md), [`AGENTS.md`](../../AGENTS.md), [`GLOSSARY.md`](../../GLOSSARY.md), [`HANDOFF.md`](../../HANDOFF.md) `[Read: repo record]`
- [`docs/01_PRODUCT_SCOPE.md`](../01_PRODUCT_SCOPE.md), [`docs/02_IMPLEMENTATION_PLAN.md`](../02_IMPLEMENTATION_PLAN.md), [`docs/05_DECISIONS_AND_RISKS.md`](../05_DECISIONS_AND_RISKS.md), [`docs/M4_END_REVIEW.md`](../M4_END_REVIEW.md), [`docs/LOG.md`](../LOG.md) `[Read: repo record]`
- ADRs: [0002](../adr/0002-audio-removed-only-after-verified-transcript.md), [0004](../adr/0004-local-finnish-transcription.md), [0005](../adr/0005-task-extraction-and-labelled-test.md), [0006](../adr/0006-items-from-machine-text-privatemode.md), [0007](../adr/0007-item-review.md), [0008](../adr/0008-separate-todo-pass-in-items.md) `[Read: repo record]`
- Plans & Prior Research Notes: [`2026-12-03-rover-arm-c.md`](../plans/2026-12-03-rover-arm-c.md), [`2026-12-11-extraction-quality-round.md`](../plans/2026-12-11-extraction-quality-round.md), [`asr-search-2026-12-10-agy.md`](asr-search-2026-12-10-agy.md), [`extraction-quality-2026-12-11.md`](extraction-quality-2026-12-11.md), [`voice-archive-problems-2026-12-23.md`](voice-archive-problems-2026-12-23.md) `[Read: repo record]`
- Code Modules: [`asr_faster_whisper.py`](../../src/voice_archive/asr_faster_whisper.py), [`items.py`](../../src/voice_archive/items.py), [`due.py`](../../src/voice_archive/due.py), [`reading.py`](../../src/voice_archive/reading.py), [`scoring.py`](../../src/voice_archive/scoring.py) `[Read: source code]`

### Academic Papers
1. **Jasiński, M., Barański, M., et al. (Jun 2026).** *From Text Metrics to Model Internals: A Study of Whisper ASR Hallucination Detection.* [`arXiv:2606.23060v1`](https://arxiv.org/html/2606.23060v1) `[Read: full paper]`
2. **Sayed, M., et al. (Sep 2026).** *The Anatomy of an ASR Hallucination.* [`arXiv:2609.04404v1`](https://arxiv.org/html/2609.04404v1) `[Read: full paper]`
3. **Sailor, H. B., et al. (Oct 2026).** *Measuring Local Acoustic Contribution in Speech LLMs via Word-Span Counterfactual Interventions.* [`arXiv:2610.33077v1`](https://arxiv.org/html/2610.33077v1) `[Read: full paper]`
4. **Kocharov, D., Galama, Y., & Räsänen, O. (Sep 2026 v2).** *Enabling automatic transcription of child-centered audio recordings from real-world environments.* [`arXiv:2506.11747v2`](https://arxiv.org/pdf/2506.11747) `[Read: full paper — 24 pp. PDF]`
5. **Getman, Y., Grósz, T., Lehtonen, M., & Kurimo, M. (Oct 2026).** *From 2.1M Hours of Raw Broadcast Audio to Finnish Speech SSL: Confidence Filtering and Architectural Analysis at Scale.* [`arXiv:2610.13102v1`](https://arxiv.org/html/2610.13102v1) `[Read: full paper]`
6. **Cochran, D., Dodson, A., & Nore, E. (Aug 2026).** *No Detectable Change in Side-Level WER from Prompt-Level Context: A Preregistered Ablation on a Production Oral-History Corpus.* [`arXiv:2608.28875v1`](https://arxiv.org/html/2608.28875v1) `[Read: full paper]`
7. **Xu, A., Feng, T., Narayanan, S., et al. (Aug 2026).** *Speaker Role and Language Diarization for Analyzing Multilingual Interviews for Language Proficiency of Older Adults.* [`arXiv:2608.09032v1`](https://arxiv.org/html/2608.09032v1) `[Read: full paper]`
8. **Rahman, M., Nasri, M., Vaidya, S., et al. (Sep 2026).** *MeBo Leaves a Piece of You Behind: Designing a Relational Voice-Based Memory Companion for Older Adults.* [`arXiv:2609.24706v1`](https://arxiv.org/html/2609.24706v1) `[Read: full paper]`
9. **Li, Y. A., Zhang, J., & Ma, X. (Sep 2024 / CHI).** *OmniQuery: Contextually Augmenting Captured Multimodal Memory to Enable Personal Question Answering.* [`arXiv:2409.08250v1`](https://arxiv.org/html/2409.08250v1) `[Read: full paper]`
10. **Cross-checked literature:** Koenecke et al. (ACM FAccT 2024, *Careless Whisper*, [`arXiv:2402.08021`](https://arxiv.org/abs/2402.08021)) `[Search summary]`; Charlot et al. (Jun 2026, *Child-family diarization*, [`arXiv:2606.01134`](https://arxiv.org/abs/2606.01134)) `[Read: repo record]`; Dhuliawala et al. (2023, *Chain-of-Verification*, [`arXiv:2309.11495`](https://arxiv.org/abs/2309.11495)) `[Read: repo record]`; Kocielnik et al. (CHI 2019, *Will You Accept an Imperfect AI?*, [`doi:10.1145/3290605.3300641`](https://dl.acm.org/doi/10.1145/3290605.3300641)) `[Read: repo record]`; Petrelli et al. (CHI 2010, *FM Radio: Family Memories in the Digital Era*, [`doi:10.1145/1753326.1753583`](https://dl.acm.org/doi/10.1145/1753326.1753583)) `[Read: repo record]`; Prud'hommeaux et al. (2021, *ASR for endangered-language archival transcription*, LD&C) `[Search summary]`.

### Audited Comparable Open-Source & Archival Systems
- **Anarlog (formerly Hyprnote):** [`fastrepl/anarlog`](https://github.com/fastrepl/anarlog) (`crates/vad-masking/src/masking.rs`, `crates/voiceprint/src/matching.rs`, `crates/template-eval/src/mdgen.rs`) `[Read: source code]`
- **Screenpipe:** [`screenpipe/screenpipe`](https://github.com/screenpipe/screenpipe) (`crates/screenpipe-audio/src/transcription/text_utils.rs`, `crates/screenpipe-audio-eval`) `[Read: source code]`
- **Faster Notes App:** [`Hornbaek/faster-notes-app`](https://github.com/Hornbaek/faster-notes-app) (`PROJECT_REFERENCE.md`, `store.py`, `skills/quick-note.md`, `app research.md`) `[Read: source code]`
- **Voice Notes Graph:** [`nikoloside/voice-notes`](https://github.com/nikoloside/voice-notes) (`README.md`) `[Read: project docs]`
- **Omi:** [`BasedHardware/omi`](https://github.com/BasedHardware/omi) (`backend/evals/memory_accuracy/README.md`) `[Read: source code]`
- **Chronicle:** [`Ushadow-io/chronicle`](https://github.com/Ushadow-io/chronicle) (`docs/memory-rebuild-audit-2026-07-16.md`, `docs/codex-vault-evaluation-2026-07-17.md`) `[Read: project docs]`
- **Speakr:** [`murtaza-nasir/speakr`](https://github.com/murtaza-nasir/speakr) (`src/services/citations.py`) `[Read: source code]`
- **Archival & Commercial Comparators:** `OHMS` ([oralhistorymetadata.org](https://www.oralhistorymetadata.org/)), `Oral-History.Digital` / `BAS WebMAUS`, `Aikuma` ([aikuma.org](http://aikuma.org/)), `Remento`, `AudioPen`, `Voicenotes.com` `[Search summary]`
