# Items, Summary lines and Gist from machine text: Privatemode default, local fallback

Status: **APPROVED** by the owner on 2026-12-02 ("approved"), after product grilling 2026-12-01 (Q1-Q15, owner said yes to all). The conditions are met: the `none` check (ADR 0005 (f)) passed on 2026-12-01 (17 of 20 lines true), and run (e) and (f) were re-marked against the Corrections of the 8 new clips (Q7; (e) 18 of 22 true). Later tests changed nothing: preprocessing, text clean-up (m), few-shot (n) and the other ASR engines all failed their pass rules (ADR 0005, LOG 2026-12-02). Product code may start; the first slice is planned in `docs/plans/`.

Evidence: ADR 0005 amendments 2026-12-01, (d) and (e); LOG 2026-12-01. Privatemode `glm-5.3-flash` with the Name list, reasoning `max`, on the Whisper text of 17 clips: 18 of 22 shown summary lines true (82%), no name or date change: pass. Without the Name list: 19 of 28 (68%) and a name change: fail. Local qwen3:14b: 14 of 21 (67%): no pass. Facts on Privatemode: `docs/research/private-cloud-llm-eu.md` (C1-C5).

## What this ADR replaces

- AGENTS.md "no remote LLM" and "no cloud text without the owner seeing the exact text": replaced for this path only. When the global switch is on (Q1), the Whisper text of a Record goes to Privatemode without a per-text review. AGENTS.md is updated after approval. Every other cloud use still needs its own written decision.
- ADR 0005 amendment 2026-12-01, "Items come from the newest text, machine text or a Correction": replaced. The model always gets the Whisper text (Q8). A Correction is for the owner and for judging only. Reason: colloquial Corrections broke the summaries (holdout, 1 of 9 true).

## Decisions

- **Q1. When the cloud is used.** One global switch in the config, off by default. When it is on, every Record goes to Privatemode. A per-Record `local` flag keeps a Record on qwen3:14b.
- **Q2. What leaves the machine per clip.** The Whisper text of the Record, the `notes` prompt (now `notes2`, ADR 0005 amendment (r)), and the Name list entries whose word occurs in that text. Never the audio, the Record id, a file name, the Recorded time, a Correction or other clips. The API key and the PC's IP address go as transport metadata. A test checks that the payload holds no Record id, date or time.
- **Q3. Key handling.** The key is in `<State root>/privatemode.key`, mode 600. A wrong mode (group or other bits) stops the run, as for the restic password file. The key is never logged, never in a Record and never in the backup. The owner sets a spending limit in the Privatemode Portal (for example €5 per month).
- **Q4. Failure and offline.** Offline, failed attestation, timeout or bad JSON: the Record falls back to qwen3:14b at once, and the Record notes the model used. A failed attestation is never retried silently; the run shows a warning.
- **Q5. Local record of sends.** Each send adds one line to `<State root>/cloud-sends.jsonl`: Record id, time, model, reasoning level, token counts, attestation result. Never text.
- **Q6. Reasoning level.** `none` is the default: the check (ADR 0005 amendment (f)) passed on 2026-12-01 (17 of 20 shown lines true, 85%, against the Corrections). `max` stays as a fallback setting.
- **Q7. The 8 new clips.** The owner corrects them with `va correct` (words as said). The agent re-marks run (e) and the `none` run against these Corrections. If run (e) with the Name list then fails the pass rule, this ADR stops.
- **Q8. Model input.** Always the Whisper text (see "What this ADR replaces").
- **Q9. The check.** Every Summary line shows its Span (a quote from the Whisper text) and an audio time link. The span check drops a line whose Span is not in the text. The guard drops a line with a name, number or date that is not in the source. Every line is marked machine-written with the model name. The same checks run for the cloud and the local model.
- **Q10. Gaps and re-checks.** The owner accepts three gaps: the DPA does not mention training; screening is not stated in the DPA; metadata (IP address, API key, token usage, times) is kept up to 90 days. Re-read 2026-12-02 (all pages opened; the owner accepted the gaps again): the Trust page, not the DPA, states "aren't used for training"; no page describes screening, and the Terms (section 5) allow suspension for misuse; the Terms (6.3) say authorized Edgeless staff can access metadata; token usage per API key is kept permanently for billing; the docs raise a temperature below 0.2 to 0.2 and mark chat output with a watermark (so the product sends 0.2). The agent re-reads the Trust page, the DPA and the prices before the owner first turns the switch on, and once a year after that. Attestation uses the Edgeless default reference values.
- **Q11. Fallback quality.** qwen3:14b lines carry a "local model" mark. The Record gets a "retry cloud" flag; the next run with the switch on replaces those lines. A `local` Record never gets the flag.
- **Q12. Cloud ASR.** Not in this ADR. More cloud ASR tests are a separate, parked track. Each test needs its own one-off amendment with a research step first, because it sends audio.
- **Q13. When the model runs.** A separate command (for example `va items`) that the owner starts. No automatic run after `va transcribe` yet.
- **Q14. Storage.** Items, Summary lines and the Gist are derived data in the Record, with the model, the reasoning level, the prompt name and the date. A rerun replaces them; the Transcription stays the source. They are in the restic backup with the Record.
- **Q15. Scope.** Items, Summary lines and the Gist only. The automatic Todo list and the Growth log come in a later ADR, after real use of `va items`.

## Cost

Run (e), Name-list arm: 17 requests, 15 261 input and 31 887 output tokens at reasoning `max`. At €0.20 / €0.65 per 1M tokens (C1) that is about €0.024, or about €0.0015 per clip. Prices change: they are re-checked with Q10.

## 2026-12-06 — Cloud reruns of local Items

The owner asked to keep existing local Items when a cloud attempt fails. For Q4, the normal batch keeps a local result from the current Transcription and uses fallback when it needs a current result. An unclear cloud answer leaves a good local result in place.

The owner can explicitly rerun one unreviewed local result with cloud enabled. A cloud-only rerun replaces it after a usable cloud response. The existing per-Record local flag, Item decisions and the test sample protect their Records. The rerun checks the Record again before the send and under the write lock before storing a result. A change after the send affects future requests and whether this result can be saved.

## 2026-12-11 — Trial models and the zero-retention bar (LLM trial round)

Status: **APPROVED** by the owner on 2026-12-11 ("approved"). For the trial of ADR 0005 (ah) only; the product default (`glm-5.3-flash` on Privatemode) and `va items` do not change. Source: owner, 2026-12-11 ("anything with zero retention is okay"); owner grilling Q2, Q13, Q14 (plan "After step 0d"); research `docs/research/zdr-llm-2026-12-11.md`.

- **Privatemode `glm-5.3`.** Allowed for the trial, under this ADR's terms (Q2-Q10 as for `glm-5.3-flash`).
- **The bar (strict zero retention).** The provider's own terms, or a setting switched on before the send, say prompts and outputs are not stored after the request and not used for training. Any abuse-monitoring storage, of any length, fails. Account metadata (key, token counts, IP address, times) may be kept. Anthropic, OpenAI, Gemini and Mistral direct fail it for a private account (research).
- **OpenRouter (OpenRouter, Inc., US).** Allowed only with: "ZDR only" switched on by the owner for both model groups; per request `provider.zdr` true, `data_collection` "deny", one pinned endpoint (`order`/`only`), `allow_fallbacks` false, `require_parameters` true; a check that the answer names the pinned provider. Endpoints: `google/gemma-4-31b-it` on `amazon-bedrock/us-east-2`, `anthropic/claude-opus-5.5` on `google-vertex/global`, `openai/gpt-6.1-sol` on `azure`; each listed with `safety_retention` false in OpenRouter's ZDR list (read 2026-12-11, re-read on the day of the run). Processing is outside the EU (US region, or a global region of the provider); the owner accepts this under the bar.
- **What leaves the machine per clip.** As Q2: the Whisper text, the prompt, the schema and the matching Name list entries. Never the audio, the Record id, a file name, a date or other clips. The OpenRouter key and the PC's IP address go as transport metadata.
- **Key and log.** `<State root>/openrouter.key`, mode 600, never logged. Each send adds a line to `cloud-sends.jsonl` as Q5, with attestation "none".
- **Gaps the owner accepts by approving.** No attestation on OpenRouter: the ZDR promise rests on OpenRouter's and the provider's terms. OpenRouter's docs and its live endpoint list disagree on some OpenAI/Azure toggles (research), so the pin and the served-by check are part of the condition.

## 2026-12-11 — `glm-5.3` in the product: the Todo pass (PROPOSED)

Status: **PROPOSED** (drafted 2026-12-11) with ADR 0008. Nothing is sent or switched. Source: LOG 2026-12-11, owner grilling "so what now" Q7 and Q14; ADR 0005 (ak) holdout PASS. It widens "Trial models and the zero-retention bar" from the trial to the product, for the Todo pass only.

- **Model.** Privatemode `glm-5.3`, reasoning `low`, temperature 0.2, attestation, for the Todo-pass chat of ADR 0008 only. `notes2` stays on `glm-5.3-flash` `none` (Q6).
- **Switch.** The Todo-pass switch in `items.toml`, off by default (ADR 0008 Q6). Q1 still holds: no send while `cloud` is off (ADR 0008 H6).
- **What leaves the machine per Record.** As Q2: the text, the Todo-pass prompt, the schema and the Name list entries whose word occurs in that text. Never the audio, the Record id, a file name, the Recorded time or other clips.
- **Correction text (ADR 0008 H1, open).** If the owner answers H1 "yes", the pass sends the newest Correction where one exists. This replaces "never a Correction" in Q2 and "always the Whisper text" in Q8 for the Todo pass only. `notes2` keeps Q2 and Q8 as written. This use is untested: the Holdout read Transcription text only. If H1 is "no", the pass sends the Whisper text, as tested, and Q2 and Q8 stand.
- **Failure.** Q4's local fallback does not apply to the pass. A failed pass chat keeps the `notes2` Items and sets the Todo-pass retry mark (ADR 0008 Q10). A failed attestation is never retried silently.
- **Key and log.** The same key file as Q3. Each send adds one line to `cloud-sends.jsonl` as Q5, with model `glm-5.3` and reasoning `low`.
- **Re-check (condition).** The Q10 re-read (Trust page, DPA, prices) covers `glm-5.3` before the owner first turns the Todo-pass switch on. A change goes to the owner before the switch.
- **Cost (estimate).** €1.55 / €5.74 per 1M tokens (as ADR 0005 (ah)): about €0.003 per Record plus reasoning.
- **After approval.** AGENTS.md "No remote LLM calls" names the Todo pass (and the Correction text, if H1 is "yes").
