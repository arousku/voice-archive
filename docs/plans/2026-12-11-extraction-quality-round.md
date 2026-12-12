# Extraction quality round: topics, Summary lines and Items (plan, 2026-12-11)

Status: **GRILLED 2026-12-11** (owner "yes" to Q1-Q10 and to the summary; answers at the end). ADR 0005 (ai) APPROVED and RUN 2026-12-11: **FAIL** on recall (21.0/31, mark 22; precision 56.0%, false additions 14.0, dates 0). Round CLOSED. Docs only so far: no send, no prompt change, no Label change, no Archive write. One owner-approved bounded text read (Q6). The owner grilling comes before any ADR amendment. Follows the closed LLM trial round (`docs/plans/2026-12-11-llm-trial-round.md`, ADR 0005 (ah)). The fresh holdout (Round 2) stays sealed. Tuning clips only.

## Goal and scope

Better output from Whisper text in three places (owner, 2026-12-11). Reading of the terms (GLOSSARY), to confirm in the grilling (Q1):

| Output | GLOSSARY term | Where the owner sees it |
|---|---|---|
| Topics | **Gist**: the topics of one Record | library, search in the Summary lines tab (`topics`) |
| Summaries | **Summary line**: one line per Item | Summary lines tab |
| Items | **Item**: Todo, Memory or Memo, with a Span | Summary lines tab; the Todo list (Actions Inbox, M4) |

Product goal: less review work. The Todo list should be automatic (GLOSSARY "Todo list").

## What "better" means and how it is measured now

| Output | Measure now | Last result | Gap |
|---|---|---|---|
| Todo (M4) | `va score` / `replay` on Labels `832ac8f5…`, 20 tuning clips: all-Todo recall 22/31, precision 50%, false additions 17 or fewer, date flags 0 | no arm passes ((ah)); best GLM-5.3 `low`: 22.8, 53.9%, 19.0 (4 runs) | false additions |
| Memory, Memo | same scorer, counts only ((u) Q6) | baseline `notes2`: Memory 6/22, Memo 1/3 typed hits; precision over all baseline Items 25/44 | no mark; Memory recall is low |
| Summary line | shown lines true against the Corrections, a minimum shown count, no name or date change (ADR 0005 (f), (aa), (z)) | Whisper text: 17 of 20 (85%, (f)); 16 of 20 (80%, (aa)); 9 of 14 on the (q) clips ((z), (ad)) | ASR limits it ((t), ASR search closed) |
| Gist | **none** | not measured | Q8 |

## Step 1: diagnosis (done 2026-12-11, offline, no text read)

Method. A scratch script replays the 11 saved `m4-todo-vague` folders and the old baseline folder with the scorer's own match code (`scoring._count_clip`, `_position`). All 12 folders reproduce the LOG counts exactly. Classes come from character positions, the Labels' type and explicit fields, the stored baseline Items and the step 0 table, never from text. Tables (ids, classes, positions; mode 600): `<State root>/m4-quality-round-20261211/`.

**False additions, 11 runs, 319 in all** (an added Todo whose Span covers no Label by 50%):

| Proxy class | Count | Maps to the owner's class |
|---|---|---|
| Part of a missed Todo Label (overlap, under 50% of the Label; the model Span is shorter) | 62 | span boundary |
| Fragment of a Todo Label that another Todo already hits | 11 | span boundary (duplicate) |
| Part of a Memory or Memo Label, under 50% | 3 | span boundary or type |
| Same place as a step 0 item | 65 | step 0 class: model 49 (present action or play to the child), span 10, label question 6 |
| Same place as a baseline Memo or Memory, no Label | 35 | type, or label question |
| Same place as a baseline Todo with no Label | 6 | model or label question |
| No Label, no baseline Item, no step 0 item ("isolated") | 137 | **unknown without text**: model, ASR or label question |

- Concentration: 2 long clips hold 147 of the 319 (46%). The 8 clips with no Todo Label add about 12 false additions per run.
- Stability: clusters by overlap across the 11 runs. 56 false additions (18%) occur in 1 run only. 161 (50%) occur in 6-11 runs. Voting cannot remove the stable half.
- 11 clusters occur in 8 or more runs; 10 of them also in 4 or more of the 5 model arms (C65: 3 arms; corrected in the grilling). They were taken as the strongest label-question signal; the Q6 read found only 1 Label question among them (answers below).
- `unsure`: 88 of 319 false additions, 31 of 261 added hits.

**Misses (Todo Labels not hit by a Todo), 11 runs x 31 Labels = 341.** About 262 hits (the simple count; the scorer's one-to-one match gives 258). Misses: type 50 (a baseline Memo or Memory covers the Label, no Todo does), none 17, Todo overlaps under 50%: 12. 16 Labels are hit in all 11 runs; 2 are never hit.

- Label make-up: 31 Todo (9 explicit, 22 vague), 22 Memory, 3 Memo; 7 clips with no Label. One clip holds 17 of the 31 Todo Labels and another holds 7: 24 of 31 sit in 2 clips.
- Todo Label Span median 49 characters; false-addition Span median 31.

**Reading (not tested):** the limit is mostly the Labels and the match rule, then the prompt scope. Model noise is a smaller part, and only for GLM-5.3. The type boundary (vague Todo against Memo) and short model Spans explain more misses than the model does.

## Step 2: cheap offline ideas (done, no send; all are hypotheses)

Scored with the existing scorer on the saved runs. Means per arm (GLM-5.3 = 4 runs, Opus 5.5 = 3, Gemma = 2, GPT-6.1 Sol = 1). The rules and thresholds were chosen after the runs existed, so every PASS below is a hypothesis until a fixed-rule run confirms it.

| Idea (label-free rule) | GLM-5.3 R / P / FA | Opus 5.5 R / P / FA | Verdict |
|---|---|---|---|
| As run | 22.8 / 53.9% / 19.0 | 24.0 / 53.4% / 22.3 | baseline |
| Self-consistency, GLM 2-of-2 (12 run pairs) | 22.2 [21-23] / 58.2% / 12.4 [8-17]; 9 of 12 pairs pass | 23.0 / 53.9% / 20.5 | **promising for GLM**; recall at the mark |
| GLM 2-of-3, 3-of-3 | 22.2 / 56.5% / 14.8; 22.2 / 60.0% / 10.0; 9 of 12 pass each | - | same recall, fewer FA |
| Cross-model 2-of-3 (GLM + Opus + Gemma) | 22.8 [22-23] / 57.8% / 13.5 [9-18]; 22 of 24 pass | - | works; 3 sends, two outside hosts |
| Widen Span to the sentence | 23.2 / 55.8% / 17.5 | 26.0 / 58.3% / 18.0 | small gain |
| Widen to the sentence + overlap dedup | 22.0 / 54.5% / 17.5 | 25.3 / 56.6% / 17.0 (PASS) | small gain |
| Widen to an overlapping baseline Item | 25.2 / 59.7% / 14.2 (PASS) | 28.0 / 62.8% / 14.0 (PASS) | **a re-type in disguise**: about 24 added Todos per GLM run copy a baseline Memo or Memory Span; both Items stay |
| Re-type, exact (drop the added Todo, re-type the overlapping baseline Memo; grilling Q7) | 21.2 [20-22] / 47.4% / 15.2; 1 of 4 runs pass | 24.0 / 51.0% / 15.3; 3 of 3 pass | **rejected for GLM**: one long re-typed Memo hits only one Todo Label. Memo+Memory: GLM 21.2 / 48.8% / 13.2 |
| Sentence widening + GLM 2-of-2 | 21.4 [20-22] / 58.9% / 11.0; 7 of 12 pass | - | recall falls |
| Drop `unsure` added Todos | 21.2 / 55.4% / 15.2 | 19.7 / 60.4% / 9.0 | recall falls |
| Per-clip cap (2, 3, 4, 6, or 1 per 500 characters + 1) | 10-15 / ~52% / 8-16 | 11-17 / ~52% / 12-17 | **rejected**: the dense clip loses its Todos |
| Drop added Todos on a baseline non-Todo | 9.0 / 48.8% / 13.2 | 12.3 / 52.7% / 13.0 | rejected |
| Drop a soft word in the summary | 17.5 / 53.0% / 15.8 | 19.0 / 53.7% / 16.3 | rejected |

Agreement rule used for votes: two added Todos agree when their Spans share at least one character in the same clip. A confirming run fixes this rule, k and n before the send.

Other facts:
- GLM-5.3 runs differ: 10-13 of 20 clips give the same added Spans in a pair of runs. Opus 5.5 runs are almost the same (15-17 of 20). So votes remove GLM noise, but Opus false additions are stable.
- Overlap dedup alone changes nothing: no two added Todos overlap in any run.

## Step 4: the measures (questions for the owner, not findings)

These come from the same saved runs. Any change is fixed before the next run, and the holdout confirms it.

- **Match rule.** With "overlap at least 50% of the shorter Span" (not "of the Label Span"), GLM-5.3 gives 26.5 / 61.2% / 15.0 and Opus 5.5 29.0 / 63.9% / 15.0 as run: both pass. The old prompt gives 22 / 46/76 / 13. Several fragments on one Label then all count as hits, so duplicates need their own count.
- **Vague Todos.** 22 of 31 Todo Labels are vague. The recall mark puts them in the automatic Todo list. A vague Todo and a Memo overlap in meaning (GLOSSARY). A separate "maybe" lane, or explicit Todos only in the automatic list, may fit the product goal better.
- **False additions as a count.** 17 or fewer over 20 clips is an absolute count. 2 long clips give 46% of it. A rate per clip or per recorded minute, or the number of Todos shown with no Todo Label, may track review work better. Review load now (Todos shown / with no Todo Label, per run): GLM-5.3 44.5 / 20.0, Opus 5.5 50.7 / 23.3, baseline `notes2` alone 6 / 1.
- **Fragments.** A short Todo inside a real Todo Label counts as a false addition and as a miss. It may cost little review work: the line names a real Todo.
- **Sample.** 24 of the 31 Todo Labels are in 2 clips. One clip decides most of the recall mark. The effective sample is small.
- **Labels.** One labeller, no agreement check ((v) Q23). The 11 stable clusters and the 50 type misses are where a second look would show whether the Labels or the models are wrong.

## Step 3: research

Note `docs/research/extraction-quality-2026-12-11.md` (36 primary sources; public terms only; nothing sent). Implications, all hypotheses:

- **Scoring.** Published IE work reports strict and relaxed (overlap or partial) matches side by side; a relaxed match raised LLM IE scores by up to 16.5 F1. Supports Q2 as a report-both rule.
- **Label misses.** In one study 12-48% of LLM "errors" were unannotated true spans; action-item labels show low agreement between people. Supports the bounded read (Q6).
- **Verify pass.** The best precision evidence is a separate verify-and-prune pass, at a recall cost (one study: precision 0.17 to 0.36, correct items 0.59 to 0.38). Use a verifier of another model family: judges prefer their own output. Cost +1 send per clip.
- **Voting.** Weak evidence for k-of-n on extraction (3-of-5 changed NER F1 by -0.1 to +1.0). Our offline GLM result is the stronger local evidence, and it is post hoc.
- **Prompt.** Made-up near-miss negative examples in balanced, rotated order are cheap; no source shows their effect on extraction. The literal-Span check in code is already in place.
- **Finnish.** Only Gemma 4 31B has strong primary Finnish evidence (EuroEval rank 1.33). No Finnish, Czech or code-switched IE result exists for any allowed model.
- **Summary lines and Gist.** Check lines as atomic claims against the Span; score a Gist for faithfulness and coverage, not exact match. A cross-family judge costs +1 send per clip.
- **Local.** 12B-class models (EuroEval Finnish rank 1.90) could verify or vote; the fit in 12 GB VRAM and 7 GB RAM is not confirmed.

## Ranked next experiments (expected effect, cost)

All effects are hypotheses from the offline replay. Order: no send first, Privatemode before outside hosts.

1. **Owner decisions on the measures (Step 4).** No send, no cost. It may change what "pass" means. Any new rule is fixed before the next run.
2. **Bounded local read** of the 11 stable clusters and the 5 Labels with most type misses (owner approval in chat; ids and classes only out). No send. Splits "isolated" into model, ASR and label question. Decides between a prompt change and a Label review.
3. **GLM-5.3 self-consistency 2-of-2, fixed rule** (Privatemode, no new host). Expected R about 22, P about 58%, FA about 12; 9 of 12 offline pairs pass. Cost: 2 fresh runs, 40 chats, under EUR 0.10. Risk: recall sits at the mark.
4. **Memo-to-Todo re-type rule** (post-processing): when an added Todo overlaps a baseline Memo, re-type that Memo instead of adding a Todo. ~~Offline proxy: GLM-5.3 25.2 / 59.7% / 14.2~~ (that number was the widen rule, which keeps both Items). The exact rule gives GLM-5.3 21.2 / 47.4% / 15.2 (grilling Q7): **dropped for GLM**.
5. **Sentence widening of added Spans** (post-processing). Small gain (GLM FA 19.0 to 17.5). No send. Cheap to combine with 3 or 4.
6. **Cross-model 2-of-3 vote** (GLM-5.3 + Opus 5.5 + Gemma 4 31B). 22 of 24 offline combinations pass. Cost: 3 sends per clip, two on OpenRouter ZDR (ADR 0006 amendment). Below 3 on privacy cost.
7. **Verify pass with a verifier of another family** (for example GLM-5.3 extracts, Gemma 4 31B keeps or drops each added Todo). Research: best precision evidence, with a recall cost. Cost: +1 send per clip, an outside host unless the verifier is on Privatemode.
8. **Memory recall** (6/22): diagnose first. The Growth log depends on it. Needs a read approval.
9. **Gist measure**: none exists. Q8.

Dropped: per-clip caps, drop `unsure`, soft-word filters, dropping added Todos on baseline non-Todos.

## Rules for the next round

- Tuning clips only (20 former test clips, Labels `832ac8f5…`). Round 2 stays sealed until one set-up passes on tuning.
- The pass rule, the agreement rule, k, n and any post-processing are fixed in an ADR 0005 amendment before the first send.
- Several ideas give several chances to pass by luck. A pass means "go to the holdout", nothing more.
- No prompt or Label change in this plan. A Label review needs its own owner approval and LOG lines ((u) Q11).

## Open questions for the grilling

Q1 the output mapping; Q2 the match rule; Q3 vague Todos in the automatic list; Q4 false additions as a rate or as Todos shown; Q5 fragments; Q6 the bounded read; Q7 the first send experiment; Q8 a Gist measure; Q9 Memory recall work. One question at a time, each with a recommendation.

## Grilling answers (owner, 2026-12-11)

The owner said "yes" to each recommendation and to the final summary. One question at a time.

- **Q1 Mapping.** Topics = Gist, summaries = Summary line, Items = Item. Priority: Todo, then Memory, then Summary line, then Gist. A prose summary of a whole Record is out of scope (a new feature, its own ADR).
- **Q2 Match rule.** The gate keeps the (u) Q4 rule (50% of the Label Span). `va score` adds secondary lines: the relaxed rule (50% of the shorter Span) and a duplicate count (several Items on one Label). Reason: with the current marks the relaxed rule passes every set-up, also the old prompt; a gate change after this data would follow the result.
- **Q3 Vague Todos.** They stay in the gate and in the automatic Todo list. An explicit-only gate has 9 Labels, under the Q17 floor of 10, so it could not pass on tuning. A "maybe" lane comes only after the round, with its own ADR, if vague Todos turn out to be the main review work.
- **Q4 False additions.** The gate keeps "17 or fewer" on the 20 tuning clips. Secondary lines: false additions per recorded minute, Todos shown, and Todos shown with no Todo Label. The holdout amendment states the mark as a rate: 17 / 131.6 min = 0.129 per minute (tuning minutes from the last Whisper segment end per clip; `audio.duration_seconds` is empty).
- **Q5 Fragments.** A secondary line counts added Todos that overlap a Todo Label by less than 50%. No gate change. Sentence widening stays a later post-processing idea.
- **Q6 Bounded read.** Done in the session (Opus 5.5), tuning clips only; text not stored. The 11 stable clusters: span boundary (inside a Todo Label, model Span shorter) 4; model (present action or play with a child) 4; ASR (garbled code-switched text) 2; Label question 1 (two Label Spans of 6 and 18 characters miss the intention). The 5 type-miss Labels: span boundary 3 (the Label holds a context sentence or a garbled lead-in, or the model splits two sentences); vague Todo against Memo 2. Reading: a Label review is not the main lever; Span length and child-scene talk are.
- **Q7 First send.** One pass route: GLM-5.3 `low` on Privatemode, a 2-of-2 vote, the four (ah) marks. Run count changed by Q10. Everything else is a secondary line. The exact re-type rule failed offline for GLM (Step 2 table). On a fail, the next round is a prompt plan for Span length and child-scene talk, before any new host.
- **Q8 Gist.** No measure in this round. The gap is recorded.
- **Q9 Memory.** Offline, no text. Of the 16 missed Memory Labels, 15 have no Item near them and 1 is covered by a Memo. 14 of the 15 sit in 4 long clips (991-8 524 characters) that the baseline `notes2` model marked `unclear` as a whole (no Items). These 4 have the lowest Whisper confidence of the long clips: median segment logprob -0.38 to -0.54, against -0.13 to -0.31 for long clips marked good. The cause is ASR quality plus a whole-clip refusal, not type or Span length. In the GLM-5.3 runs, an added Todo sits on a baseline Memory 1-3 times per run, and no Memory typed hit is lost. Memory work goes to a later round (hypothesis to test then: a long text is never `unclear` as a whole).
- **Q10 Pairs (asked after the summary).** 2 of the 4 saved single GLM-5.3 runs already meet all four marks, so one voted pair is one noisy draw. 4 runs, 2 disjoint voted pairs, verdict on the mean (as (ah)). Offline: 10 of 12 combinations pass; recall 21.5-23.0, false additions 11.5-13.5.

## Memory follow-up — proposed offline replay

The owner agreed to this design on 2026-12-12. The replay needs separate approval for one bounded local text review.

The local passage trial kept 51 Items, including 49 Memories, and matched 10 of 12 readable Memory Labels. The review found at least 12 unsupported Memories and 14 unsupported Summary lines among 42 shown. On the two Records with usable replies from both arms, passages matched 6 of 7 readable Labels and whole-Record extraction matched 1 of 7. Two whole-Record replies hit the output limit. See [the trial log](../LOG.md).

Use the saved passage Items and their existing merge from the same four Round 1 Tuning clips. The replay is manual and offline. Use the matching Transcriptions to check Span provenance. Judge support from each Item's own Span before opening the frozen Labels for scoring.

1. Keep a Memory if its Span supports at least one readable, specific account of something that already happened. Present tense can belong to a past account if the Span establishes the time. A question, plan, or live play needs evidence in the Span that it describes a past occurrence. Keep a readable account even if other parts of its Span are garbled.
2. Keep the original Span. Show the Summary line only if the Span supports every claim in it. If the line has an unsupported claim, hide the line and show the Span.
3. Apply the existing one-to-one match rule at 50% of the Label Span. Compare the same ten readable Labels individually. Record any supported account lost, including accounts with no Label.

Count unsupported Memory Items and unsupported Summary lines before and after the replay. Count lines removed with an Item and lines hidden on a kept Memory separately. Count duplicate Items separately. Report the cases involving questionable Transcription, present talk treated as past, and claims the Span does not support. A readable Transcription can still contain an ASR error. This review checks support in text.

Advance only if both unsupported counts fall, the same ten readable Labels still match, and every distinct supported account survives. Every fully supported Summary line on a kept Memory must also survive. Four of the ten matched Memories already rely on their Spans for display. Check for losses where a brief or code-switched Span makes the past context difficult to read. A pass establishes feasibility on these four clips and can justify a separate test.

Scope is limited to the Memory Items and their Summary lines. Use the recorded Whisper large-v3 baseline and keep `notes2` as the product default. The frozen Labels and Todo-pass checks still apply. The four T3 findings remain open. The real Holdout lag measurement and phone autosync are parked.
