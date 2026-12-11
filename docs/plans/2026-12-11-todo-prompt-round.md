# Todo prompt round: Span length and child-scene talk (plan, 2026-12-11)

Status: **RUN 2026-12-11: PASS on the four marks, WIDTH FLAG SET** (ADR 0005 (aj); LOG; "Result" at the end). Owner "approved" option (a): ADR 0005 (ak) holdout amendment DRAFT (open H1, H2). GRILLED 2026-12-11 (owner "yes" to Q1-Q8 and to the summary; answers below). No text was read for the run, no Label change, no Archive write. Follows the closed extraction quality round (`docs/plans/2026-12-11-extraction-quality-round.md`; ADR 0005 (ai) FAIL on recall). Grilling Q7 of that round names this round: a prompt plan for Span length and child-scene talk, before any new host. Tuning clips only (20 former test clips, Labels `832ac8f5…`). The fresh holdout (Round 2) stays sealed.

## Goal

One prompt change to the M4 separate Todo pass that meets all four (ah) marks on the 20 tuning clips with GLM-5.3 `low`. Two targets (owner, 2026-12-11):

1. **Span length.** Model Todo Spans are shorter than the Labels. Span boundary was the largest class in the Q6 read (7 of 16 places).
2. **Child-scene talk.** A present action or play with a child comes back as a Todo (4 of 11 stable clusters in the Q6 read).

A pass opens the holdout amendment only. It switches nothing.

## Inputs (computed 2026-12-11, offline, no text; counts only)

Method: new scratch scripts reuse `scripts/todo_pass_trial.py` (`_load_trial`, `_score`, `_range`) and `scoring._position` / `_count_clip`. Check first: on the 4 older GLM-5.3 runs they give the recorded numbers exactly (relaxed 26.5 / 202 of 330 / 15.0; Todos shown 44.5 / 20.0; voted 21 and 22; tuning minutes 131.6; `notes2` alone 6 / 1). The gate lines of the 4 (ai) runs equal the LOG.

### (ai) secondary lines (grilling Q2, Q4, Q5, Q9)

| Set | Gate R / P / FA | Relaxed R / P / FA | Duplicates | FA per min | Todos shown / no Todo Label | Fragments | Memory, Memo typed |
|---|---|---|---|---|---|---|---|
| run `i4y0joq9` | 20 / 41 of 84 / 24 | 25 / 49 of 84 / 18 | 3 | 0.182 | 46 / 25 | 5 | 6/22, 1/3 |
| run `4p2suy9o` | 24 / 46 of 84 / 19 | 29 / 53 of 84 / 14 | 4 | 0.144 | 46 / 20 | 5 | 6/22, 1/3 |
| run `9b2mr117` | 22 / 43 of 81 / 19 | 28 / 52 of 81 / 12 | 3 (relaxed 4) | 0.144 | 43 / 20 | 7 | 6/22, 1/3 |
| run `c52zi7yy` | 24 / 46 of 86 / 21 | 28 / 52 of 86 / 17 | 4 | 0.160 | 48 / 22 | 4 | 6/22, 1/3 |
| voted pair 1 | 20 / 41 of 73 / 13 | 25 / 48 of 73 / 8 | 3 | 0.099 | 35 / 14 | 5 | 6/22, 1/3 |
| voted pair 2 | 22 / 43 of 77 / 15 | 28 / 52 of 77 / 8 | 3 (relaxed 4) | 0.114 | 39 / 16 | 7 | 6/22, 1/3 |

- Relaxed rule: overlap at least 50% of the shorter Span. Duplicates: Todo Labels that two or more Todos cover (each has 1 extra). Fragments: false additions that overlap a Todo Label by under 50% (all but 1 sit on a Label that no Todo covers).
- FA per min: false additions / 131.6 tuning minutes. The holdout mark is 0.129. Single runs: 0.144-0.182. Voted sets: 0.099-0.114.
- Review load: `notes2` alone shows 6 Todos, 1 with no Todo Label. The separate pass shows 43-48, 20-25 with no Todo Label.
- Memory and Memo typed hits do not change: the pass adds Todos only.

### The control: 8 saved GLM-5.3 `low` runs

The 4 older runs (3 of (ah) arm 1, plus `cr9rdc11`, an unlogged arm 1 run found at the round close) and the 4 (ai) runs share one manifest (prompt `m4-todo-vague` `4f1d8156…`, Name list, model, reasoning). Together: mean recall 22.6 (20-24), pooled precision 354/665 (53.2%), mean false additions 19.9 (16-24), date flags 0.

| Measure (8 runs) | Per run | Mean |
|---|---|---|
| Missed Todo Labels, by class (slice 1: plus 1 per run covered but lost in the one-to-one match; all misses 7-11, mean 8.4) | 6-10 | 7.4 |
| of them: a Todo overlaps under 50% (span class) | 3-6 | 4.4 |
| of them: a non-Todo Item covers it (type) | 0-2 | 0.6 |
| of them: no Item near | 1-3 | 2.4 |
| Todo Labels missed in all 8 runs | - | 4 (11 missed in some run) |
| Relaxed minus gate recall | 3-6 | 4.4 |
| Gate minus strict recall (strict: overlap at least 50% of the longer Span) | 2 | 2.0 |
| False additions | 16-24 | 19.9 |
| of them: fragments (span class) | 3-7 | 4.6 |
| of them: at a step 0 child place (proxy) | 0-4 | 2.4 |
| of them: isolated (no Label, no notes2 Item, no step 0 place) | 7-12 | 9.25 (slice 1) |
| Added Span median / p90 (characters) | 39-47 / 66-78 | - |
| False-addition Span median | 33-45 | - |
| Added Todos that cover 2 or more Todo Labels | 1 | 1 |
| `todo_questions` drops (question Todos removed by the A4 check) | 6-13 | - |
| `non_todo_or_inexact` drops (literal-Span rule) | 0-3 | - |

- **The premise, corrected.** "Model Spans median 31 against 49" is the false-addition median over all 11 runs of all 5 arms. For GLM-5.3 `low` the added Span median is 39-47 and the false-addition median 33-45. Label median 49, p10 19, p90 118. The Span gap is smaller for this model than the round's framing says. Span is still the largest miss class (4.4 of 7.4).
- **Child places proxy.** The 10 step 0 places that the owner classed "model" (mostly a present action or play to the child; `<State root>/m4-todo-only-hmk5miv0/step0-classes.tsv`). A false addition counts when it overlaps one and touches no Label (the step 1 priority). It is a lower bound: child talk in the isolated class is not counted without text. The Q6 read suggests up to about 4 per run.
- **Prior for a child rule (weak).** The (af) rule (`m4-todo-only-child`, GLM-5.3-Flash `none`) gave 5 false additions at the child places against 7 in the (ag) control `as_qe41t` (one run each). Its total false additions did not fall (23 against 23): the isolated class rose.
- **Prior for a Span rule.** Step 2 of the last round: sentence widening as post-processing moved GLM-5.3 from 22.8 / 53.9% / 19.0 to 23.2 / 55.8% / 17.5. Sentence widening plus the 2-of-2 vote fell to recall 21.4.
- **Question Todos.** Only 1 Todo Label has a question mark, and no run covers it. The A4 drop costs at most 1 hit. Not a rule in this round.

### Ceilings (hypothesis)

With the 8-run means, a perfect Span rule turns at most 4.4 span misses into hits and removes at most 4.6 fragment false additions. A perfect child rule removes about 2.4 false additions (up to about 4). The 4 Labels missed in all 8 runs and the "no Item near" class (2.4) stay out of reach. Single runs need about 3 fewer false additions with recall held. The child rule alone cannot reach that.

## The risk: the gate rule rewards long Spans

`_covers` measures the overlap against 50% of the **Label** Span. A longer Item never loses a Label it covers. The only cost is the one-to-one match, when one Item covers two Labels. So "write longer Spans" can raise hits and precision, and cut false additions, only by being wide. This is the same trap as the "widen to an overlapping baseline Item" row of the last round (a re-type in disguise).

- 3 of the 31 Todo Labels are under 20 characters (6 under 30). A wide Span covers them easily.
- 6 of the 24 neighbour Todo Label gaps in a clip are 20 characters or less. A two-sentence Span can merge them.
- Today 1 added Todo per run covers two or more Todo Labels.

Guard (proposed, Q4): a **width flag**, tested on the mechanism itself. A strict line counts a hit only when the overlap is at least 50% of the **longer** Span. A wide Item that covers a short Label passes the gate rule and fails the strict rule. Control: gate minus strict recall is 2 in each of the 8 runs (strict mean 20.6; strict-hit Items 266 of 665). The flag is set when the arm's mean gate-minus-strict recall gap is above 3. Two more lines go with it, not as triggers: the added Span median and p90 (control 39-47 / 66-78; Label median 49) and added Todos that cover two or more Todo Labels (control 1 per run). A pass with the flag goes to the owner before any holdout amendment. The flag is not a fifth mark. The limit 3 was chosen after the control data existed: it is fixed in the amendment before the send.

## Prompt rules (text accepted in grilling Q5; made-up examples only)

Base: `m4-todo-vague` (SHA-256 `4f1d815647c939400a99e819dcb7ab60be4b06513ed5e122adc4dfcca4468964`), unchanged. The new prompt is two exact replaces in code, each with an anchor-count guard, as (af) and (ag) did. Name to fix in the grilling (for example `m4-todo-span-child`). No Transcription text was read to write the rules.

**Rule S (Span length).** Replace "that identifies the individual action or list entry." with:

> that holds the whole Todo: the action, what or whom it is about, and any soft word. This is usually one full sentence, sometimes two. Do not stop in the middle of a sentence. A list entry is the exception: its span is the entry alone. Never join two different Todos in one span.

The next prompt lines stay: "Use separate spans for separate entries. Shared words in a list may be outside a later entry's span." The list exception sits inside rule S too, so the two orders do not conflict: a list keeps one short Span per entry. The text mirrors the labelling guide: "The shortest piece that holds the whole item, usually one or two sentences."

**Rule C (child-scene talk).** Insert after the vague-Todo block (after "keep the soft word (for example "maybe").") the (af) rule, worded for the vague scope:

> An action done now, with or for a child, is not a Todo, also when it is said with a soft word. This includes play, pretend play and an instruction to the child for this moment, such as "now we put your shoes on", "let's build a tower", "maybe we build a tower now" or "give me the red block". A later plan with or for the child stays a Todo, also when its verb is in the present tense, such as "tomorrow I take the child to the pool".

The (af) examples stay. The soft-word clause and "maybe we build a tower now" are new: the vague rule now invites soft words, so play said with a soft word needs its own example. No question example (Q5b): the same prompt makes a question form a vague Todo ((w): "pitäiskö …?"), and the diagnostic lines could not see that loss (only 1 Todo Label has a question mark). The last sentence keeps the (w) Q10 rule: a later plan for the child is a Todo.

Nothing else changes: schema, Name list `e5d7332e…`, literal-Span rule, Items checks (A4 question drop too), merge, scorer.

## How it is tested

- **Arm.** One combined arm: base + S + C (Q1). Privatemode `glm-5.3`, reasoning `low`, temperature 0.2, attestation, as (ah) arm 1 and (ai).
- **Runs.** 4 fresh runs, each in its own trial folder (`run --test-only`, 20 clips, 20 chats per run). At most 100 chat requests with re-sends. Round 2 untouched.
- **Control.** The 8 saved GLM-5.3 `low` runs above (Q3). No new control send.
- **Scoring.** `replay` of each run on `labels/test.jsonl`, SHA-256 `832ac8f58d2c6d84f32af9b0d9a1f756022e9df40b01b69377ebca8c9252fb06`. Counts and ids only.
- **Pass rule (all four, over the 4 runs; route Q2).** Single runs, no vote: mean all-Todo recall (typed) 22/31 or more; precision 50% or more, pooled; mean false additions 17 or fewer; date flags 0 in every run. The marks of (ah), unchanged.
- **Chat failures.** As (ai): a kept baseline is re-sent once; a verdict needs `chat_failed_clips` empty in all 4 runs; an attestation stop resumes on the same folder; a run stops when one clip fails twice or after 8 tries.
- **One set-up.** No prompt, setting or rule change after the first send. No fifth run.
- **Secondary lines (no effect on the verdict).** All (ai) lines for each run and for the 2 voted pairs (runs 1+2, 3+4; the (ai) vote rule). Plus the diagnostic lines, one per rule:
  - Rule S: the span miss class (control 4.4), fragments (4.6), relaxed minus gate recall (4.4), gate minus strict recall (2.0), added Span median and p90, added Todos that cover 2 or more Todo Labels (1), literal-Span drops (`non_todo_or_inexact`, 0-3).
  - Rule C: false additions at the step 0 child places (2.4); isolated false additions (about 9).
  - Each rule is judged only by its own diagnostic line. A 4-run mean moves by about 1.5 false additions by chance (single runs range 16-24).
- **Expected result (recorded before the run, hypothesis).** If rule S turns half the span misses into hits and half the fragments into hits, and rule C removes half the child places: recall about 24.8, false additions about 16.4. The sentence-widening proxy gives much less (recall about 23.0, false additions about 18.4: a fail). A pass is possible, not likely.

## Before any send (slices)

1. **Secondary lines in code.** DONE 2026-12-11 (`lines` command; LOG). Move the scratch counts into `scripts/todo_pass_trial.py` (a `lines` command on one or more folders): relaxed and strict rules, duplicates, false additions per minute, Todos shown, fragments, Memory and Memo, Span median and p90, multi-Label covers, child-place proxy. Tests on synthetic data that can disagree. The scratch scripts sit in a job folder that is deleted with the job.
2. **The prompt.** DONE 2026-12-11: `m4-todo-span-child`, SHA-256 `70aaae55…` (owner "ok" to the text). A new `PROMPTS` entry by two exact replaces with anchor-count guards; tests that the other prompts' SHA-256 values do not change. The owner checks the exact rule text before the SHA is fixed (Q5).
3. **ADR 0005 amendment (aj)** (APPROVED 2026-12-11) with the fixed prompt SHA, pass rule, width flag and cost; the owner's "approved"; then the send.

## Cost

- Sends: 80 chats plus at most 20 re-sends; about 114 000 input and 12 800 output tokens plus reasoning (the prompt grows by about 150 tokens per chat): under EUR 0.20.
- Agent work: slices 1 and 2 (code and tests), one ADR amendment, the run and the report.
- Owner time: this grilling, a rule-text check, one approval.

## Open questions for the owner grilling

One question at a time, each with a recommendation.

- **Q1 Arms.** One combined arm (S + C), or two single-rule arms, or three (S, C, S + C)? More arms cost 4 runs each and give more chances to pass by luck.
- **Q2 Route.** Single runs (gap: about 3 false additions too many; the rules target that), or 2-of-2 voted pairs (gap: about 1 recall too few; widening plus the vote lost recall offline)? Fixed before the send.
- **Q3 Control.** Reuse the 8 saved runs, or add fresh control runs on the same day (model drift on the host)?
- **Q4 Width flag.** Accept the flag (mean gate-minus-strict recall gap above 3; control 2), or make it a fifth mark, or drop it?
- **Q5 Rule text.** Rule S wording (mirror the labelling guide, with the list exception), rule C wording (the soft-word clause; the question example "shall we feed the teddy?" or the non-question "maybe we build a tower now"). The owner checks the final text before the SHA is fixed.
- **Q6 Runs.** 4 runs, or 3 as (ah)?
- **Q7 After a fail.** Candidates: a second look at the 4 Labels missed in all runs (a bounded read with approval), a "maybe" lane ADR (grilling Q3 of the last round), or a verify pass of another model family. Or stop the M4 Todo pass work until the pilot review on 2027-01-05.
- **Q8 After a pass.** The holdout amendment, with the same set-up and the false-addition mark as a rate (0.129 per recorded minute), as (ai) "After".

## Grilling answers (owner, 2026-12-11)

The owner said "yes" to each recommendation and to the final summary. One question at a time, Q2 first.

- **Q2 Route.** Single runs, no vote: mean over the runs, the (ah) marks. The 2-of-2 vote of runs (1, 2) and (3, 4) is a secondary line. Reason: the single-run gap (about 3 false additions) is what the rules target; the vote costs recall, and widening plus the vote lost recall offline. Production needs one send per clip.
- **Q1 Arms.** One combined arm, rule S + rule C. Each rule is judged only by its own diagnostic line.
- **Q3 Control.** The 8 saved GLM-5.3 `low` runs. If the send is after 2026-12-18, the amendment adds 2 fresh control runs. The control feeds the diagnostic lines only; the verdict uses the fixed marks.
- **Q4 Width flag.** Set when the arm's mean gate-minus-strict recall gap is above 3 (control: 2 in each run). A flagged pass goes to the owner before any holdout amendment. Not a fifth mark.
- **Q5a Rule S.** As written above, with the list exception.
- **Q5b Rule C.** The new example is "maybe we build a tower now" (not a question).
- **Q6 Runs.** 4 runs. No fifth run.
- **Q7 After a fail.** The M4 Todo pass work stops until the pilot review on 2027-01-05. Option then: a bounded read of the 4 Todo Labels missed in all runs (owner approval; ids and classes only). A "maybe" lane or a verify pass needs its own plan.
- **Q8 After a pass.** A holdout amendment for the sealed Round 2 clips: the same set-up (prompt, model, single runs, 4 runs judged on the mean), recall 70% of the Todo Labels, precision 50%, false additions 0.129 per recorded minute, date flags 0, and the width flag. One holdout trial only; it needs the owner's "approved". A change after it makes the holdout a tuning set (AGENTS.md).

Next: slice 1 (secondary lines in `scripts/todo_pass_trial.py`), slice 2 (the prompt entry and its SHA), then ADR 0005 (aj) with the owner's "approved", then the send. Each starts with the owner.

## Result (run 2026-12-11; counts only, no text read)

ADR 0005 (aj) send: 4 runs `m4-todo-span-child-5w76rqpy`, `-b3m0p3xd`, `-pj_ysljz`, `-5he12r2o` (time order). 82 chat requests (cap 100); one kept baseline re-sent once; `chat_failed_clips` empty in all 4.

**Verdict: PASS on all four marks, WIDTH FLAG SET.** Mean all-Todo recall (typed) 24.0/31 (25, 23, 24, 24; mark 22); pooled precision 176/293 = 60.1% (mark 50%); mean false additions 10.25 (9, 13, 8, 11; mark 17); date flags 0 in every run. Gate-minus-strict recall gap 4, 3, 2, 4: mean 3.25 (limit 3). Per (aj), the flagged pass goes to the owner before any holdout amendment.

| Line (mean of 4 runs; range) | (aj) | Control (8 runs) |
|---|---|---|
| Gate recall / strict recall | 24.0 / 20.75 (20-22) | 22.6 / 20.6 |
| Gate minus strict recall | 3.25 (2-4) | 2.0 |
| Relaxed minus gate recall | 4.0 (3-5) | 4.4 |
| Precision gate / strict (pooled) | 60.1% / 127 of 293 (43.3%) | 53.2% / 266 of 665 (40.0%) |
| False additions | 10.25 (8-13) | 19.9 |
| False additions, strict rule | 12.5 (9-15) | 20.9 (17-25) |
| Added Todos | 29.25 (27-31) | about 39 |
| Rule S: span miss class | 4.0 (3-5) | 4.4 |
| Rule S: fragments | 4.0 (3-5) | 4.6 |
| Rule S: added Span median / p90 | 48-54 / 75-116 | 39-47 / 66-78 |
| Rule S: added Todos covering 2+ Todo Labels | 0-1 | 1 |
| Rule S: literal-Span drops | 0-1 | 0-3 |
| Rule C: false additions at the child places | 0 in every run | 2.4 |
| Rule C: isolated false additions | 4.0 (3-5) | 9.25 |
| Question drops (`todo_questions`) | 0-4 | 6-13 |
| False additions per minute | 0.061-0.099 | 0.144-0.182 ((ai) runs) |
| Todos shown / with no Todo Label | 33-37 / 9-14 | 43-48 / 20-25 ((ai) runs) |

- Voted pairs (secondary): (1, 2) 23/31, 43 of 70, 8 false additions; (3, 4) 23/31, 43 of 69, 7. Memory 6/22 and Memo 1/3 typed in every set (unchanged). Duplicates 2, 2, 0, 2.
- Reading (hypothesis; one combined arm, so the rules cannot be separated):
  - Rule S. Spans grew (median +7 to +15 characters, p90 up). The span miss class and fragments hardly moved. The gate recall gain over the control (+1.4) about equals the rise of the gate-minus-strict gap (+1.25); strict recall is the same as the control. So the recall gain is mostly width, which the flag was set to catch.
  - Rule C. No false addition at the child places in any run, and the isolated class fell by about half. The false-addition cut is not width: under the strict rule false additions fall from 20.9 (control, computed after the run with `lines` on the 8 control folders) to 12.5, and strict precision rose (40.0% to 43.3%).
- Against the expected result (hypothesis before the send: recall about 24.8, false additions about 16.4): recall lower, false additions much lower.
