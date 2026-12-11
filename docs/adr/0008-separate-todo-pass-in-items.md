# Separate Todo pass in `va items`

Status: **PROPOSED** (drafted 2026-12-11). Docs only: nothing is built, sent or switched. Approval needs the owner's answers to H1-H9 below, and the ADR 0006 amendment of 2026-12-11 ("`glm-5.3` in the product") APPROVED too. Each build slice then needs its own approval. Source: LOG 2026-12-11, owner grilling "so what now" after the (ak) holdout PASS (Q1-Q17, all recommendations accepted with "yes"). Written from that entry, ADR 0005 (ah), (aj), (ak), ADR 0006 and ADR 0007, without Transcription, Correction, Label, Item or prompt text.

## Why

`notes2` alone misses most Todos. On the Round 2 Holdout it found 5 of the 14 Todo Labels (gate rule). A second chat that looks only for Todos passed on the Tuning clips ((aj), with the width flag) and then on the Holdout ((ak), no width flag).

Goal: more Todos in the Items of new Records, at the rates the Holdout measured, with no review of Items by the owner (ADR 0005 (u) Q9).

## Evidence (ADR 0005 (ak), LOG 2026-12-11)

4 single runs on the 19 Round 2 Holdout clips, Labels `99de1096…`, judged on the mean:

| Mark | Result | Mark set before the run |
|---|---|---|
| All-Todo recall (typed) | 11.0 of 14 (78.6%) | 70% |
| Explicit Todo recall | 6.5 of 8 (81%) | (counts only) |
| Precision, pooled | 198/364 (54.4%) | 50% |
| False additions | 12.5 per 127.73 recorded minutes = 0.098 per minute | 0.129 |
| Date flags | 0 in every run | 0 |
| Width flag (gate-minus-strict gap) | 1.25 | not above 1.4 |

`chat_failed_clips` was empty in all 4 runs. Round 2 is now used: a change to the set-up makes it a Tuning set (AGENTS.md).

## What this ADR replaces (after approval)

- **ADR 0005 (u) Q12 (extractor).** The gate judged `notes2` on GLM-5.3-Flash alone. With this ADR the extractor is `notes2` and then the Todo pass on `glm-5.3`.
- **ADR 0005 (u) Q5-Q6 (clip set).** The (u) gate counts 20 frozen test clips. The Holdout evidence is 19 clips (ADR 0005 (ak) H1). See H2 for the explicit-Todo floor.
- **ADR 0006 Q2 and Q8**, for the Todo pass only, if H1 is answered "yes": the pass may send a Correction. The ADR 0006 amendment names this.

## Decisions (from the grilling)

- **Q6. Where the pass runs.** The Todo pass is a second chat in `va items`, after `notes2`, on the same Record. Each added Todo is an Item with the Todo-pass prompt name in its provenance. A switch in `items.toml`, off by default, turns it on. The switch covers new Records only.
- **Q7. Set-up, exactly as tested.** Prompt `m4-todo-span-child`, SHA-256 `70aaae555e79e62f5091bc84cbb1a2576e2a0e261ea7bbeb0ea8d3ea1542c8eb`. Privatemode `glm-5.3`, reasoning `low`, temperature 0.2, attestation. The same Name list handling, literal-Span rule, Items checks and merge as the trial. The tested merge: the pass keeps only Todos whose Span is in the text. An added Todo is skipped when its Span equals the Span of an existing **Todo** of the Record, after whitespace squash and case fold. Memory and Memo Items are not compared. See H3.
- **Q9. Freeze rule.** The set-up is frozen: prompt, model, reasoning, temperature, checks and merge. A change needs a new Holdout from unread, unprocessed pilot Records, under its own ADR 0005 amendment. See H8.
- **Q10. Failure handling.** A failed Todo-pass chat keeps the `notes2` Items. It sets a Todo-pass retry mark on the Record. A Record is never half-written. The pass has no local fallback: ADR 0006 Q4 (fall back to qwen3:14b) does not apply to it.
- **Q11. Scope.** This ADR stops at Items. The Todo list (`tasks.md`) is a separate M4 decision.
- **Q12, Q15, Q16. Re-run of Records that already have Items.** One explicit command, run once after the owner's approval. On `notes2` Records it adds the Todo pass only. Every existing Item and decision stays. A Todo that matches an existing Item is skipped (the tested rule: Q7, H3). See H4 and H5.
- **Q17. Records on older prompts.** The 6 Records on older prompts (3 cloud `notes`, 3 local `qwen3:14b` `notes`) get a full re-run: `notes2`, then the pass. A Record with a decided Item is skipped (ADR 0007 Q5).
- **Q13. Labelled clips out.** The labelled clips of Round 1 and Round 2 (40 of the 49 have Items) stay out of the switch and the re-run until the M4 trial work is closed. See H7.
- **Q14. Text the pass reads.** The newest text: a Correction where one exists (31 Records today), else the newest Transcription. **Correction text is untested.** The trial read the newest Transcription only, so the Holdout says nothing about recall, precision or dates on a Correction. `notes2` keeps the Whisper text (ADR 0006 Q8). See H1.
- **Q8. M4 gate split.** The Holdout is the evidence for recall, precision and dates on real text. The synthetic date fixtures with planted faults and the two import lags (ADR 0005 (u) Q7-Q8) become M4 build slices. The owner answers review friction (Todos per week, false-addition share) at the pilot review on 2027-01-05. See H2 and H6.

## Build slices (each needs its own approval, in this order)

1. **T1 Todo pass in `va items`.** The `items.toml` switch (off by default); the second chat; the tested checks and merge; the prompt SHA-256 guard; provenance on each added Todo; the retry mark (Q10); one `cloud-sends.jsonl` line per send. Tests on synthetic data: payload holds no Record id, date or time; a failed pass keeps the `notes2` Items; the merge skips an equal Todo Span.
2. **T2 Re-run command.** Add-only on `notes2` Records; a full re-run on the 6 older Records; labelled clips and decided Records left out as the H answers say. `--dry-run` prints counts and ids only. The exact counts come from this dry run, not from the LOG.
3. **T3 Synthetic date fixtures** with planted faults for each M4 due-date rule (ADR 0005 (u) Q7).
4. **T4 Import lags**: the two lags of ADR 0005 (u) Q8, counts only.
5. **Owner steps on the Archive (approval each).** The ADR 0006 Q10 re-read for `glm-5.3`; a backup; the switch on; the T2 dry run, then the run; a backup after; LOG lines.

At the end of M4: the hand-listed mutants for the safety rules, and an end review in a fresh session with a larger model (AGENTS.md).

## Cost (estimate)

About 1 140 input and 130 output tokens per chat plus reasoning (from the (aj) estimate). At €1.55 / €5.74 per 1M tokens: about €0.003 per Record. The one re-run covers at most 117 Records: under €0.50.

## Open questions for the owner (not settled by the grilling)

Each H has a recommendation "as asked" by the agent and other choices. The ADR text above adopts none of them.

- **H1. Correction text leaves the machine.** Q14 sends a Correction for 31 Records. ADR 0006 Q2 says a Correction never leaves the machine; Q8 says the model always gets the Whisper text; AGENTS.md "No remote LLM calls" says Whisper text only. Side effects: a pass Span from a Correction may not equal a `notes2` Span from the Transcription, so duplicates are possible where the owner changed the words. The audio time link of a Correction Span (ADR 0006 Q9) is unclear: `items_run` names one `transcription_id`, and `va items` has no Correction path today (`src/voice_archive/items.py` reads the newest Transcription only); settle it in T1. Recommendation as asked: confirm Q14 by name in the ADR 0006 amendment, and settle the Span time link in T1. Other choice: the pass reads the Whisper text, as tested; Q14 is then replaced.
- **H2. Explicit-Todo floor.** ADR 0005 (u) Q6: with fewer than 10 explicit Todos the gate shows counts with no pass or fail, and the owner decides. The Holdout has 8 explicit Todo Labels. (ak) counted all 14 Todo Labels, a different measure. Recommendation as asked: the owner decides now that the (ak) all-Todo result is the recall evidence for the gate. Other choice: recall stays counts only until more explicit Todos exist.
- **H3. Merge wording.** Q12 says "a Todo that matches an existing Item is skipped". The tested merge compares equal Spans with existing Todos only. A wider rule (Span overlap, any type) changes the set-up (Q9). Recommendation as asked: keep the tested rule. Other choice: a wider rule under a new Holdout.
- **H4. Add-only on Records with a decided Item.** Q12 keeps every Item and decision. ADR 0007 Q5 says a later `va items` run skips a whole Record that has a decided Item (4 Records today). Recommendation as asked: skip them, as ADR 0007 Q5 says. Other choice: add the pass Todos to them; that needs an ADR 0007 amendment.
- **H5. Records with an `items_run` but no Items.** Q12 says "Records that already have Items". 23 Records have a run and no Items (117 runs, 94 with Items; labelled clips not taken out). Recommendation as asked: the add-only pass covers every `notes2` Record with a run, Items or not. Other choice: Records with Items only.
- **H6. Local Records and failed cloud runs.** Does the pass run on a Record whose `notes2` answer fell back to local (`retry_cloud`), or on an `items_local` Record? Does `--again` or a cloud retry run the pass again, and does it replace the old pass Todos? (ADR 0006 Q1 already stops every send while `cloud` is off.) Recommendation as asked: the pass runs only after a cloud `notes2` answer; never on `items_local`; a cloud retry or `--again` runs both chats and replaces both. Other choices: per case, in T1.
- **H7. End of the M4 trial work.** Q13 keeps the labelled clips out until the trial work is closed. Who closes it, and when? Recommendation as asked: the owner closes it with a LOG line, at the latest at the pilot review on 2027-01-05. Other choice: they stay out for good.
- **H8. A future Holdout pool.** With the switch on, every new Record gets Items, so no pilot Record stays unprocessed (Q9). Recommendation as asked: keep the GUI hold (`--keep-unread-before`) or an equal hold for a share of new Records, decided before the switch goes on. Other choice: no pool; a later change needs a new recording period.
- **H9. Review friction count.** ADR 0005 (u) Q9 counts the Todos per week that reach `tasks.md`. Q11 puts `tasks.md` out of scope. Recommendation as asked: on 2027-01-05 count the Todo Items per week from the pass and `notes2`, with the (ak) false-addition rate. Other choice: wait for the Todo list decision.

## After approval

Update AGENTS.md ("No remote LLM calls", if H1 is yes), docs/02 M4 status and gate, README (`va items`), docs/03 (`items.toml`, the retry mark, the provenance key) and GLOSSARY (a "Todo pass" term) in the build slices.
