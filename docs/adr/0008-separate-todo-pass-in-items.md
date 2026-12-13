# Separate Todo pass in `va items`

Status: **APPROVED** by the owner on 2026-12-11 ("approved"). Docs only: nothing is built, sent or switched yet. The owner answered H1-H10 on 2026-12-11 ("yes" to all recommendations, H1 revised to (b) after a side-agent note on Correction text); the answers are in the decisions below. The ADR 0006 amendment of 2026-12-11 ("`glm-5.3` in the product") was APPROVED with it. Each build slice then needs its own approval. Source: LOG 2026-12-11, owner grilling "so what now" after the (ak) holdout PASS (Q1-Q17, all recommendations accepted with "yes"). Written from that entry, ADR 0005 (ah), (aj), (ak), ADR 0006 and ADR 0007, without Transcription, Correction, Label, Item or prompt text.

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
- **ADR 0005 (u) Q5-Q6 (clip set and explicit-Todo floor).** The (u) gate counts explicit Todos on 20 frozen test clips, with a floor of 10. The Holdout evidence is 19 clips with 8 explicit Todo Labels. By H2 the owner takes the (ak) all-Todo result (14 Todo Labels) as the recall evidence for the gate.
- **Grilling Q14** (the pass reads a Correction where one exists): replaced by H1. ADR 0006 Q2 and Q8 stand.

## Decisions (grilling Q6-Q17 and owner answers H1-H10)

- **Q6. Where the pass runs.** The Todo pass is a second chat in `va items`, after `notes2`, on the same Record. Each added Todo is an Item with the Todo-pass prompt name in its provenance. A switch in `items.toml`, off by default, turns it on. The switch covers new Records only (H10): a Record whose first `va items` run starts after the switch is on, also a pilot Record that waited unprocessed. Records with a run get the pass only from the re-run command.
- **Q7. Set-up, exactly as tested.** Prompt `m4-todo-span-child`, SHA-256 `70aaae555e79e62f5091bc84cbb1a2576e2a0e261ea7bbeb0ea8d3ea1542c8eb`. Privatemode `glm-5.3`, reasoning `low`, temperature 0.2, attestation. The same Name list handling, literal-Span rule, Items checks and merge as the trial. The tested merge: the pass keeps only Todos whose Span is in the text. An added Todo is skipped when its Span equals the Span of an existing **Todo** of the Record, after whitespace squash and case fold. Memory and Memo Items are not compared. H3: the tested rule stays; a wider rule needs a new Holdout.
- **Q9. Freeze rule.** The set-up is frozen: prompt, model, reasoning, temperature, checks and merge. A change needs a new Holdout from unread, unprocessed pilot Records, under its own ADR 0005 amendment. H8: how to keep such a pool (for example a hold on a share of new Records) is decided before the switch first goes on.
- **Q10. Failure handling.** A failed Todo-pass chat keeps the `notes2` Items. It sets a Todo-pass retry mark on the Record. A Record is never half-written. The pass has no local fallback: ADR 0006 Q4 (fall back to qwen3:14b) does not apply to it.
- **H6. Local and retry Records.** The pass runs only after a cloud `notes2` answer. It never runs on an `items_local` Record or after a local `notes2` answer (`retry_cloud`). A cloud retry or `--again` runs both chats and replaces the Items of both. ADR 0006 Q1 already stops every send while `cloud` is off.
- **Q11. Scope.** This ADR stops at Items. The Todo list (`tasks.md`) is a separate M4 decision.
- **Q12, Q15, Q16. Re-run of Records that already have Items.** One explicit command, run once after the owner's approval. On `notes2` Records it adds the Todo pass only. Every existing Item stays. An added Todo is skipped by the tested merge rule (Q7, H3). H5: it covers every `notes2` Record with an `items_run`, with Items or not (23 Records have a run and no Items, labelled clips not taken out). H4: a Record with a decided Item is skipped, as ADR 0007 Q5 says (4 Records today).
- **Q17. Records on older prompts.** The 6 Records on older prompts (3 cloud `notes`, 3 local `qwen3:14b` `notes`) get a full re-run: `notes2`, then the pass. A Record with a decided Item is skipped (ADR 0007 Q5).
- **Q13. Labelled clips out.** The labelled clips of Round 1 and Round 2 (40 of the 49 have Items) stay out of the switch and the re-run until the M4 trial work is closed. H7: the owner closes it with a LOG line, at the latest at the pilot review on 2027-01-05.
- **H1 (replaces grilling Q14). Text the pass reads.** The newest Transcription (the Whisper text), as tested and as `notes2` (ADR 0006 Q2 and Q8). A Correction never leaves the PC. Correction text is untested; a later use needs its own amendment and its own test.
- **Q8. M4 gate split.** The Holdout is the evidence for recall, precision and dates on real text. The synthetic date fixtures with planted faults and the two import lags (ADR 0005 (u) Q7-Q8) become M4 build slices. The owner answers review friction (Todos per week, false-addition share) at the pilot review on 2027-01-05. H9: the count is the Todo Items per week from `notes2` and the pass, with the (ak) false-addition rate, and the owner's yes or no on that amount. H2: the (ak) all-Todo recall is the recall evidence.

## Build slices (each needs its own approval, in this order)

1. **T1 Todo pass in `va items`.** The `items.toml` switch (off by default); the second chat; the tested checks and merge; the prompt SHA-256 guard; provenance on each added Todo; the retry mark (Q10); one `cloud-sends.jsonl` line per send. Tests on synthetic data: payload holds no Record id, date or time; a failed pass keeps the `notes2` Items; the merge skips an equal Todo Span.
2. **T2 Re-run command.** Add-only on `notes2` Records; a full re-run on the 6 older Records; labelled clips (Q13) and Records with a decided Item (H4) left out. `--dry-run` prints counts and ids only. The exact counts come from this dry run, not from the LOG.
3. **T3 Synthetic date fixtures** with planted faults for each M4 due-date rule (ADR 0005 (u) Q7).
4. **T4 Import lags**: the two lags of ADR 0005 (u) Q8, counts only.
5. **Owner steps on the Archive (approval each).** The ADR 0006 Q10 re-read for `glm-5.3`; the Holdout-pool decision (H8); a backup; the switch on; the T2 dry run, then the run; a backup after; LOG lines.

At the end of M4: the hand-listed mutants for the safety rules, and an end review in a fresh session with a larger model (AGENTS.md).

## Cost (estimate)

About 1 140 input and 130 output tokens per chat plus reasoning (from the (aj) estimate). At €1.55 / €5.74 per 1M tokens: about €0.003 per Record. The one re-run covers at most 117 Records: under €0.50.

## After approval

Update docs/02 M4 status and gate, README (`va items`), docs/03 (`items.toml`, the retry mark, the provenance key) and AGENTS.md ("No remote LLM calls" names the Todo pass) in the build slices. GLOSSARY has the term Todo pass (2026-12-11).

## Amendment 2026-12-13 (owner)

Source: issue #26 and its closed tickets.

**Q9, for two fixes only.** The soft-word rule for Event times and the noon and midnight fraction rule (docs/02, Q7 findings 1 and 2) change the frozen checks. They need no new Holdout, provided a later re-score of the saved (ak) runs still shows 0 date flags. The re-score reads real data and needs its own approval. Done 2026-12-13 on `ceeeb6f`: the four saved (ak) runs show 0 date flags in each, and the other counts equal those of 2026-12-11. The re-score covers the date fields (the noon and midnight rule), not the Event time lines (the soft-word rule). Every other change to the set-up still needs a new Holdout.

**H8.** There is no Holdout pool code and no standing hold on new Records. When a change to the frozen set-up is planned, the owner stops "Suggest Items" until enough new Records are unread. The GUI hold `--keep-unread-before 2026-12-06` stays unchanged.

