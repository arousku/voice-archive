# LLM trial round for the M4 Todo pass (plan, 2026-12-11)

Status: **DRAFT**, for owner grilling. Step 0 done 2026-12-11 (text read locally, nothing sent); no run under this plan yet.

## Goal

Find an LLM set-up for the M4 separate Todo pass that meets the agreed tuning targets with less review work (HANDOFF; LOG 2026-12-05). Targets on the 20 former test clips, scored by `va score` (automatic, no hand marks).

**Label set (owner decision 2026-12-11, after step 0): the frozen redo Labels, `labels/test.jsonl` SHA-256 `832ac8f5…` (ADR 0005 (w), (x); LOG 2026-12-07).** They hold 9 explicit Todos, so (v) Q17 applies: the recall mark covers all 31 Todos. The separate pass on these Labels is the baseline (offline replay, step 0):

- Todo recall (all Todos, typed) **22/31 or more** (70%; baseline 18/31, 58%);
- precision over all types **50% or more** (baseline 39/76, 51.3%);
- **fewer than 18 false additions** (baseline: 18 of 32 added Todos hit no Label);
- date flags 0.

Replaced: the first targets on the Labels `648a…` (explicit 11/15, fewer than 16 false additions). Step 0 found 4 of the 5 misses there are dropped by the redo.

Summary-line truth is a secondary report only. The fresh holdout (Round 2) stays sealed until one set-up passes on tuning. Several arms give several chances to pass by luck: a pass means "go to holdout", nothing more.

## Fixed for every arm

The separate-pass pipeline of LOG 2026-12-05: prompt SHA-256 `a75c2813…`, schema, Name list, Items guards, literal-Span rule, dedup, span-match threshold, scorer. Only the model (and its reasoning setting) changes per arm. One run per arm, no prompt edit after the first send.

## Step 0: can a model change reach 11 at all? (owner approved 2026-12-11: the agent reads text for this task only)

Classify the 5 misses (4 with no qualifying Span match, 1 wrong type) and the 16 false additions of the separate pass as one of: span boundary, type, ASR mishearing, true model miss, label question. The agent reads the Whisper text, the Labels and the stored Items for this task only; nothing is sent.

- If most misses are span-boundary or ASR-limited, a bigger model will not fix them (as found for summary lines in (t) and the ASR round). Then the round changes to a span-matching or prompt question, under its own plan, and no model arm runs.
- If true model misses and model-made false additions dominate, go to step 1.

**Result (2026-12-11, LOG; table `<State root>/m4-todo-only-hmk5miv0/step0-classes.tsv`).** Counts reproduced (10/15, 41/76, 16 of 32). Misses: label question 3, type 1, model 1. False additions: model 10 (present actions or play said to the child, 4 in Czech), span boundary 3, label question 1, type 1, ASR 1. **Neither branch fires cleanly:** the recall gap is mostly label questions, and the review work is mostly model-made. The 11/15 target exists only on the Labels `648a…` that the pass used. The redo Labels `832a…` (unmerged branch `m4-gate-design`, aa1e96d) drop 4 of the 5 misses; on them the same Items give explicit 7/9, all Todos 18/31 (Q17 mark 22), precision 39/76 and 18 false additions (reported only). Owner decision: fix the targets first, on the redo Labels (Goal above).

## Step 1: arms, ordered by privacy cost

1. **Privatemode, no new provider (ADR 0006).** GLM-5.3 (full) and `gpt-oss-120b`, each with reasoning `none` and `low`; GLM-5.3-Flash `low` as the in-family control. Check first: ADR 0006 names these models or needs a one-line amendment; earlier use of either model in the LOG (none found for the Todo pass).
2. **Local, no data leaves the PC.** `Llama-Poro-2-8B-Long-Instruct`, `EuroLLM-9B-Instruct-2512`, `Ministral-3-14B-Instruct-2512` (research reports 2026-12-10). Before any local arm: fix the logged stall (no output-token limit; a timeout reported as a connection error; LOG 2026-12-05 clip 13).
3. **New EU hosts last.** Scaleway (`qwen3.5-397b-a17b`, `deepseek-v4.1-flash-1017`, `mistral-medium-3.5-128b`) and OVHcloud (`gemma-4-26b-a4b`). (ab) covers cloud ASR only; the LLM step stays under ADR 0006. A new host needs its own privacy amendment, after its open questions are closed (Scaleway Personal-account DPA and 2-week error capture; OVH Finnish consumer terms).

## Rule, to fix before step 1 (owner grilling)

- Pass on tuning (Labels `832ac8f5…`): all-Todo recall 22/31 or more, precision 50% or more, false additions 17 or fewer, date flags 0.
- Open: a margin over the baseline 18/31 (the mark 22 is already +4); whether fewer false additions alone (same recall) counts as progress; the order and stop rule (stop at the first passing arm, or run a tier in full).
- After a pass: a holdout run on the sealed Round 2 clips under its own amendment, then an adoption decision.
