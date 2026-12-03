# Plan: ROVER word vote over existing ASR texts (trial, local only)

Status: **APPROVED 2026-12-03** (the owner replied "Ok" to the agent's request to reply "approved"; recorded as given), without the third sweep condition. Script built. **RUN 2026-12-03** (by the agent on the owner's "You do it"): arm A normalised 148/498, strict 162/498: **FAIL**; arm B normalised 124/498, strict 151/498: **PASS** (ceiling only). See LOG. One-off reopening of the ASR search closed on 2026-12-02; the owner approved that in chat. Trial script only, no product code. No new transcription, no upload, no LLM.

## Question

Does a word-level vote over three existing ASR texts give a lower WER than Whisper large-v3 alone on the 17 corrected clips of runs (e) to (l)?

## Inputs

Three mode-600 `{rec-id: text}` JSON files in `<State root>/summary-trials/`, in this order (the first is the pivot):

| Arm | Pivot | Second | Third |
|---|---|---|---|
| A (local, could become a product option) | `sweep-20261202-005705/base.json` | `sweep-20261202-005705/hp.json` | `sweep-20261202-005705/loud.json` |
| B (ceiling only, cloud texts already on the PC) | `sweep-20261202-005705/base.json` | `speechmatics-20261201-234808.json` (k) | `chirp3-20261202-000312.json` (g) |

A pass of arm B does not approve cloud ASR.

## Method

Agent choices (not in the owner's request) are marked (c).

- Tokens: `wer.words(text)` gives the surface words. The key of a word is `wer.words(word, True)`. (c) A word with no key (punctuation only) is dropped from every input, so it is not in the output.
- Ids: (c) the ids are the pivot file's keys. If the key sets differ, the script prints the differing ids and stops.
- Alignment: each other text is aligned to the pivot by word edit distance on keys (cost 1 for substitution, deletion, insertion). (c) Backtrace from the end, first choice that keeps the smallest cost: diagonal, then deletion of a pivot word, then insertion. Example: pivot `a b`, other `c`: `a` is deleted and `b` is substituted by `c`.
- Per pivot word, three votes: the pivot key and, for each other text, its aligned key or "deleted". Two or three equal votes win; three different votes: the pivot wins. So a pivot word that both others delete is dropped, and one that one deletes and one replaces stays.
- Insertions: per gap (before the first pivot word, between two, after the last), each other text has a list of inserted words. A word is kept only if both lists have it. (c) With more than one word, the kept words are the longest common subsequence of the two key lists; a tie in the backtrace takes the same order as above.
- Surface form: the pivot's when the pivot's key wins; else that of the first agreeing source (file order). Output words are joined by one space.
- An empty text votes "deleted" for every pivot word. An empty pivot can only gain insertions.

## Scoring

- `wer.score` (normalised and strict) per clip against the newest Correction; totals with `wer.total`. A Record with no Correction is voted and written, but not scored.
- (c) The script scores each input file the same way. The pivot must give normalised 150/498 and strict 162/498. If it does not, the script says so, and the run gives no verdict.
- (c, added before the run) The terminal also shows `identity`: the pivot voted with itself. It shows what tokenising alone changes. It is not part of the verdict.
- Terminal: ids, counts and totals only, never text. Voted text goes to a new mode-600 JSON in a new mode-700 folder `<State root>/summary-trials/rover-<time>/`.
- (c) Records are read as in `scripts/text_score.py`; no audio file is opened.

## Pass rule (fixed before the run)

Per arm: normalised edits at most 140 of 498 (at least 10 fewer than 150), **and** strict edits not higher than 162 of 498. One run per arm. No method change after the run.

Open for the owner at "approved": the sweep also failed a variant with more than 3 clips worse by 3 words or more. The request names only the two conditions above, so that third one is **not** part of the rule unless the owner adds it.

## Known limits (written before the run)

- The 17 clips are tuning clips. `hp` and `loud` were the two best sweep variants on these clips, so arm A starts with a small advantage. No holdout run is planned.
- The three arm A texts come from one model, so they can share errors.
- The Corrections are edits of Whisper text, so strict WER favours Whisper's case and punctuation. Words that arm B takes from the cloud texts keep their form and can raise strict edits.

## Not in this plan

Stage 2 (summary lines). A pass only leads to a decision on whether to test lines.

## Steps

1. This plan; the owner writes "approved".
2. `scripts/rover_trial.py --arm-files F1,F2,F3 [--archive P]` and unit tests on fictional text with expected outputs worked out by hand: one substitution outvoted; a pivot word deleted by both others; an insertion by both (kept); an insertion by one (dropped); a three-way tie (pivot wins); one empty input; mixed case and punctuation. Only the unit tests run.
3. The owner runs both arms and pastes the counts. The agent never runs the script on the real archive and never reads the text files. Input totals from LOG, normalised/strict: base 150/162, hp 146/172, loud 150/169, Speechmatics 139/197, Chirp 3 120/170.
4. Result in `docs/LOG.md` and here; HANDOFF update (40 lines, 4 000 bytes max). Commit; no push without the owner's word.

## Commands (step 3)

```bash
cd /home/arttu/code/voice-archive/.claude/worktrees/machine-text
# arm A
PYTHONPATH=src /home/arttu/code/voice-archive/.venv/bin/python scripts/rover_trial.py --archive /home/arttu/voice-archive-data --arm-files /home/arttu/.local/state/voice-archive/summary-trials/sweep-20261202-005705/base.json,/home/arttu/.local/state/voice-archive/summary-trials/sweep-20261202-005705/hp.json,/home/arttu/.local/state/voice-archive/summary-trials/sweep-20261202-005705/loud.json
# arm B
PYTHONPATH=src /home/arttu/code/voice-archive/.venv/bin/python scripts/rover_trial.py --archive /home/arttu/voice-archive-data --arm-files /home/arttu/.local/state/voice-archive/summary-trials/sweep-20261202-005705/base.json,/home/arttu/.local/state/voice-archive/summary-trials/speechmatics-20261201-234808.json,/home/arttu/.local/state/voice-archive/summary-trials/chirp3-20261202-000312.json
```
