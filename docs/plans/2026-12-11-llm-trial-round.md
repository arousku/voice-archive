# LLM trial round for the M4 Todo pass (plan, 2026-12-11)

Status: **CLOSED 2026-12-11, no pass** (all four model arms of ADR 0005 (ah) fail on false additions; see the end of this plan). Was **DRAFT**, grilled 2026-12-11 (owner accepted Q1-Q10, "yes"). Step 0 done 2026-12-11 (text read locally, nothing sent); step 0b done 2026-12-11 (ebd44c3); step 0c done 2026-12-11 (skip rule fires); step 0d run 2026-12-11 (ADR 0005 (af): FAIL, no win); no run under this plan yet. Each step below needs the owner's go; a send needs an approved amendment (Records).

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

The separate-pass pipeline of LOG 2026-12-05: prompt SHA-256 `a75c2813…`, schema, Name list, Items guards, literal-Span rule, dedup, span-match threshold, scorer. Only the model (and its reasoning setting) changes per model arm; the prompt is the one step 0d picks (Q8). One run per arm, no prompt edit after the first send.

## Step 0: can a model change reach 11 at all? (owner approved 2026-12-11: the agent reads text for this task only)

Classify the 5 misses (4 with no qualifying Span match, 1 wrong type) and the 16 false additions of the separate pass as one of: span boundary, type, ASR mishearing, true model miss, label question. The agent reads the Whisper text, the Labels and the stored Items for this task only; nothing is sent.

- If most misses are span-boundary or ASR-limited, a bigger model will not fix them (as found for summary lines in (t) and the ASR round). Then the round changes to a span-matching or prompt question, under its own plan, and no model arm runs.
- If true model misses and model-made false additions dominate, go to step 1.

**Result (2026-12-11, LOG; table `<State root>/m4-todo-only-hmk5miv0/step0-classes.tsv`).** Counts reproduced (10/15, 41/76, 16 of 32). Misses: label question 3, type 1, model 1. False additions: model 10 (present actions or play said to the child, 4 in Czech), span boundary 3, label question 1, type 1, ASR 1. **Neither branch fires cleanly:** the recall gap is mostly label questions, and the review work is mostly model-made. The 11/15 target exists only on the Labels `648a…` that the pass used. The redo Labels `832a…` (unmerged branch `m4-gate-design`, aa1e96d) drop 4 of the 5 misses; on them the same Items give explicit 7/9, all Todos 18/31 (Q17 mark 22), precision 39/76 and 18 false additions (reported only). Owner decision: fix the targets first, on the redo Labels (Goal above).

## Order (Q6)

Steps 0b, 0c, 0d, then 1. Each starts only after the one before is done and logged.

## Step 0b: rebuild the pipeline (Q1)

The separate-pass code is not in git and its `/tmp` copy is gone; only the prompt SHA-256 (manifest) and the Codex transcript of 2026-12-05 are left. A slice rebuilds the separate pass as committed, tested code from that transcript. Checks, with no send: the prompt SHA-256 is `a75c2813…`; a replay of the stored Items gives 10/15 and 41/76 on Labels `648a…` and 18/31, 39/76 and 18 false additions on `832a…`.

**Result (2026-12-11, LOG; ebd44c3): done.** `scripts/todo_pass_trial.py` (`run`, `replay`). Prompt SHA-256 matches. Replay with no send: `648a…` 10/15, 41/76, 16 of 32; `832a…` 18/31, 39/76, 18 of 32; date flags 0. All checks pass.

## Step 0c: classify the misses on the redo Labels (Q2, Q7)

Owner approved a local read under the step 0 rules (text read locally, nothing sent, ids and counts only in chat). Classify the 13 Todos the pass misses on `832a…` into the five step 0 classes; table to the State root (mode 600), counts to LOG.

- **Skip rule, fixed before the read (Q7).** If fewer than 4 of the 13 are class "model", recall cannot reach 22 by a model alone: no model arm runs, and the round goes back to the owner after step 0d.

**Result (2026-12-11, LOG; owner grilling Q1-Q3 of 2026-12-11): skip rule fires, no model arm runs.** No text read: the classes come from the Labels and the replay only, so the approved read was not used. New class **prompt scope**: a vague Todo, which the explicit-only prompt excludes; it does not count as "model". 13 misses: prompt scope 11 (all vague), type 1 (the step 0 model miss: the redo Span holds the 648a Span, and a non-Todo Item now covers it), unread 1 (explicit, new in the redo, no covering Item; counted as "model", worst case). Model at most 1 of 13. 18 false additions: 16 keep their step 0 class; 2 are label questions (they hit 648a Labels that the redo dropped). Table `<State root>/m4-todo-only-hmk5miv0/step0c-classes.tsv` (mode 600).

## Step 0d: one prompt arm for child talk (Q3, Q8)

One new rule in the separate-pass prompt: an action done now, with or for the child, is not a Todo. Written from made-up examples only, fixed before any run. Run on GLM-5.3-Flash, reasoning `none` (no new model), the rest as "Fixed for every arm". Scored like an arm (pass = the four marks). It sends the 20 former test clips only (`--test-only`, added in the step 0d slice; owner grilling Q5).

- **A pass is unlikely (recorded before the run, owner grilling Q4).** The prompt asks for explicit Todos only, and 11 of the 13 misses are vague; the expected recall is at most about 20/31. Step 0d mainly tests whether the child-talk rule cuts false additions. A scope rule ("also return vague Todos") goes back to the owner as its own decision after step 0d.

- **Win rule (Q8).** The new prompt wins when it gives fewer than 18 false additions and all-Todo recall 18/31 or more. The model arms then use the new prompt; otherwise the old prompt `a75c2813…`. The two prompts are never mixed across model arms.
- A pass here goes to the holdout amendment, as for any arm (Q9).

**Preparation (2026-12-11, LOG): done.** Prompt `m4-todo-only-child`, SHA-256 `c773f71d…` (`TODO_ONLY` plus the rule, one exact replace; `TODO_ONLY` unchanged). `run --test-only` sends and saves the 20 former test clips only. ADR 0005 (af) APPROVED 2026-12-11. Run command:

```
PYTHONPATH=src .venv/bin/python scripts/todo_pass_trial.py --archive /home/arttu/voice-archive-data run --name-list-sha256 e5d7332e139104e73108d9518bfd8fa7e71eb9de66f8182579f5a5c3c0e922eb --prompt m4-todo-only-child --test-only
```

**Result (2026-12-11, LOG; folder `<State root>/m4-todo-only-child-ixje1iu3/`): FAIL, no win.** All Todos 20/31 (mark 22), precision 42/84 = 50.0% (mark met), 23 of 40 added Todos with no Label (mark 17; baseline 18 of 32), date flags 0, `chat_failed_clips` empty. The rule did not cut false additions; the old prompt `a75c2813…` stays. Model arms stay closed (step 0c). The round goes back to the owner: the scope question (vague Todos) is its own decision.

## Step 1: arms, ordered by privacy cost

1. **Privatemode, no new provider (ADR 0006).** GLM-5.3 (full) and `gpt-oss-120b`, each with reasoning `none` and `low`; GLM-5.3-Flash `low` as the in-family control. ADR 0006 names only `glm-5.3-flash` (checked 2026-12-11): both models need a one-line ADR 0006 amendment (Q10).
2. **Local, no data leaves the PC.** `Llama-Poro-2-8B-Long-Instruct`, `EuroLLM-9B-Instruct-2512`, `Ministral-3-14B-Instruct-2512` (research reports 2026-12-10). Before any local arm: fix the logged stall (no output-token limit; a timeout reported as a connection error; LOG 2026-12-05 clip 13).
3. **New EU hosts last.** Scaleway (`qwen3.5-397b-a17b`, `deepseek-v4.1-flash-1017`, `mistral-medium-3.5-128b`) and OVHcloud (`gemma-4-26b-a4b`). (ab) covers cloud ASR only; the LLM step stays under ADR 0006. A new host needs its own privacy amendment, after its open questions are closed (Scaleway Personal-account DPA and 2-week error capture; OVH Finnish consumer terms).

## Rule (owner grilling 2026-12-11)

- **Pass on tuning** (Labels `832ac8f5…`): all-Todo recall 22/31 or more, precision 50% or more, false additions 17 or fewer, date flags 0. All four marks.
- **No margin (Q5).** The mark 22 is already +4 over the baseline 18/31; the sealed holdout catches a lucky pass.
- **Fewer false additions alone is not a pass (Q4).** It is reported only.
- **Stop rule (Q9).** Arms run in privacy-cost order (step 0d, then tier 1, 2, 3). Stop at the first arm that passes and go to the holdout amendment. Tier 3 (new EU hosts) needs its own owner approval before it starts.
- **After a pass:** a holdout run on the sealed Round 2 clips under its own amendment, then an adoption decision.

## Records (Q10)

Before any cloud send: ADR 0005 amendment (af) records the prompt arm, its rule text and the pass rule; a one-line ADR 0006 amendment adds GLM-5.3 (full) and `gpt-oss-120b` before tier 1. Each needs the owner's "approved".

## After step 0d: owner grilling Q1-Q15 (2026-12-11, all recommendations accepted)

Replaces the step 0c skip rule and the step 1 tiers above.

- **Privacy bar (Q2).** Strict zero retention for the LLM step: the provider's terms, or a setting switched on before the send, say prompts and outputs are not stored after the request and not used for training; any abuse-log storage fails. OpenRouter counts only with its ZDR route enforced. Account metadata is allowed. Text only, no Record id or date. Into an ADR 0006 amendment, trial only, no product change (Q14). Research: `docs/research/zdr-llm-2026-12-11.md`.
- **Order (Q1).** A scope prompt first, on GLM-5.3-Flash `none`; then the model arms on the winning prompt. Prompt and model never change in one step.
- **Marks (Q3).** The four marks stay (22/31, 50%, 17 or fewer, 0), same 20 clips, Labels `832ac8f5…`.
- **Control run (Q4).** The old prompt `a75c2813…` once more on GLM-5.3-Flash `none`, reported only, to see run-to-run noise.
- **Scope prompt (Q5).** `a75c2813…` plus vague Todos, by exact replaces; the child-talk rule is dropped. The owner sees the rule text before it is added.
- **Win rule (Q6).** The scope prompt wins when its all-Todo recall is at least the control run's + 2. Then the model arms use it; else the old prompt.
- **Records (Q7, Q15).** ADR 0005 (ag) covers the control and scope runs. After their result: ADR 0005 (ah) for the model arms and the ADR 0006 amendment, each with the owner's "approved".
- **Model arms (Q8-Q13, Q11c).** At most 4, reasoning `low` (a model with no setting runs at its default), stop at the first pass, in this order: Privatemode GLM-5.3; OpenRouter ZDR `google/gemma-4-31b-it` pinned to Amazon Bedrock; OpenRouter ZDR Claude Opus 5.5 pinned to Google Vertex; OpenRouter ZDR GPT-6.1 pinned to Azure. Local models and gpt-oss-120b are dropped (smaller or weaker; gpt-oss-120b was weakest in the 2026-12-01 test). Finnish evidence: EuroEval (research note); Gemma 4 31B ranks first in Finnish, the newest Claude and GPT are not listed, GLM is weak.
- **OpenRouter safeguards (Q13).** The owner switches on "ZDR only" for both model groups and confirms before the send; each request carries `provider.zdr: true`, a pinned `order`, `allow_fallbacks: false`, `require_parameters: true`; the script refuses a send without them (fake-client test); key in the State root, mode 600; payload check (no Record id, no date).
- **After a pass (Q9).** The sealed holdout under its own amendment, then an adoption decision.

**Scope prompt (2026-12-11):** `m4-todo-vague`, SHA-256 `4f1d8156…`, rule text in ADR 0005 (ag) (owner rule-text grilling Q1-Q5). (ag) PROPOSED. Run commands after "approved" (control first):

```
PYTHONPATH=src .venv/bin/python scripts/todo_pass_trial.py --archive /home/arttu/voice-archive-data run --name-list-sha256 e5d7332e139104e73108d9518bfd8fa7e71eb9de66f8182579f5a5c3c0e922eb --prompt m4-todo-only --test-only
PYTHONPATH=src .venv/bin/python scripts/todo_pass_trial.py --archive /home/arttu/voice-archive-data run --name-list-sha256 e5d7332e139104e73108d9518bfd8fa7e71eb9de66f8182579f5a5c3c0e922eb --prompt m4-todo-vague --test-only
```

**Result (2026-12-11, LOG): scope arm FAIL, but it wins.** Control `m4-todo-only-as_qe41t/`: all Todos 13/31, precision 35/77, 23 of 33 added with no Label. Scope `m4-todo-vague-x7fo69fp/`: 22/31 (mark met), precision 43/91 = 47.3% (mark 50%), 29 of 47 added with no Label (mark 17), date flags 0. Win: 22 >= 13 + 2, so the model arms use `m4-todo-vague`. Noise: the same old prompt gave 18/31 on 2026-12-05 and 13/31 now, so a gap of about 5 hits is within run-to-run noise. Next: ADR 0005 (ah) and the ADR 0006 amendment, then the OpenRouter route in the script.

**Model arms (2026-12-11):** OpenRouter ZDR route built (191393f). Owner "yes" to 3 runs per arm, judged on the mean (side-agent note on noise). GPT-6.1 is `openai/gpt-6.1-sol` on Azure. ADR 0005 (ah) and the ADR 0006 amendment "Trial models and the zero-retention bar" APPROVED 2026-12-11. Arm 1 command (3 runs, a new folder each):

```
PYTHONPATH=src .venv/bin/python scripts/todo_pass_trial.py --archive /home/arttu/voice-archive-data run --name-list-sha256 e5d7332e139104e73108d9518bfd8fa7e71eb9de66f8182579f5a5c3c0e922eb --prompt m4-todo-vague --model glm-5.3 --reasoning low --test-only
```

Arms 2-4: `--model google/gemma-4-31b-it` / `anthropic/claude-opus-5.5` / `openai/gpt-6.1-sol`, plus `--owner-confirmed-zdr-only` after the owner's ZDR-only confirmation and the same-day ZDR list re-check.

**Arm 1 result (2026-12-11, LOG): FAIL.** Privatemode GLM-5.3 `low`, 3 runs (`m4-todo-vague-lzwvouja`, `-hfy8lwky`, `-_j2rkqiw`): mean all-Todo recall 23.0/31 (met), pooled precision 135/246 = 54.9% (met), mean false additions 18.0 (16, 22, 16; mark 17 or fewer), date flags 0, no failed chat. Next: arm 2, after the owner's ZDR-only confirmation and the same-day ZDR list re-check.

**Arms 2-3 result (2026-12-11, LOG): FAIL.** Arm 2 Gemma 4 31B (2 runs; run 3 skipped by the owner, it could not change the verdict): mean recall 23.0, pooled precision 92/192 = 47.9%, mean false additions 31.0. Arm 3 Claude Opus 5.5 (3 runs): mean recall 24.0, pooled precision 142/266 = 53.4%, mean false additions 22.3. Every arm so far fails on false additions only (arm 2 also on precision). Next: arm 4 (GPT-6.1 Sol, Azure) after the owner's go.

**Arm 4 result and round end (2026-12-11, LOG): FAIL, no pass.** GPT-6.1 Sol, 1 run (runs 2-3 skipped by the owner, they could not change the verdict): recall 27/31, precision 50/154 = 32.5%, 85 false additions. No arm passes, so the round ends and goes to the owner ((ah) "After"). Pattern (reading, not tested): every model meets the recall mark with `m4-todo-vague`, and none gets the false additions to 17; the stronger the recall, the more additions. The limit looks like the scope prompt or the Labels, not the model.

Correction (LOG): arm 1 has a 4th, earlier run `m4-todo-vague-cr9rdc11` (22 false additions), unlogged at the time; any 3 of the 4 runs give a mean of 18.0 or more, so the verdict holds.
