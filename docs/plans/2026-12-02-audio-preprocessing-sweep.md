# Plan: audio preprocessing sweep (trial, local only)

Status: **RUN 2026-12-02, no variant passed (LOG).** Build model: Sonnet 5.5, medium effort. No product code: a trial script like `scripts/canary_asr_trial.py`. The audio never leaves the machine.

## Question

Does an ffmpeg filter before Whisper large-v3 lower the WER on the 17 clips of runs (e) to (l)? Whisper large-v3 stays the engine.

## Variants (one ffmpeg pass each, 16 kHz mono wav in `$TMPDIR`, deleted after the run)

| Name | ffmpeg filter |
|---|---|
| `base` | none (control; same code path, so the comparison is fair) |
| `loud` | `loudnorm=I=-16:TP=-1.5:LRA=11` |
| `hp` | `highpass=f=80,loudnorm` |
| `dn` | `afftdn=nr=12,loudnorm` |
| `hp-dn` | `highpass=f=80,afftdn=nr=12,loudnorm` |
| `speech` | `highpass=f=100,lowpass=f=7000,loudnorm` |

Whisper settings: the production ones from `asr.toml` (large-v3, language fi, beam 5, `condition_on_previous_text` true, VAD as in production), the Name list as in the stored Transcriptions. The script prints the settings it used.

## Script

`scripts/preprocess_sweep.py <rec-ids> [--variants a,b] [--archive P]`: per clip and variant, filter, transcribe, score with `wer.py` against the newest Correction. Terminal: ids, counts and normalised and strict WER per variant, and totals; never text. Text goes to a mode-600 JSON in `<State root>/summary-trials/sweep-*/`, one file per variant, for `summary_trial.py --machine-text --text-file`. Ollama must hold no model (check `ollama ps`). Tests: the ffmpeg argument list per variant, a fake transcriber, the report format. No network.

## Pass rule (fixed before the run)

A variant passes if its total normalised WER is at least 10 words below `base` (about 2 points of 498) and strict WER is not higher than `base`. Not more than 3 clips may get worse by 3 words or more. A pass is not adopted at once. The best variant then goes through the (f) chain (GLM-5.3-Flash, `none`, Name list): at least 75% of shown summary lines true, at least 8 shown. The owner decides on adoption in an ADR.

## Cost and time

Zero cash cost. About 6 variants x 17 clips of local Whisper: the 17 clips are about 6 audio minutes, so under 15 minutes on the RTX 3060.

## Steps

1. Build the script and tests (Sonnet 5.5, medium).
2. Run `base` first. It must match about 30% normalised WER (150/498 on stored text; a difference is reported, not hidden).
3. Run the other variants. Agent reports the table, the owner decides.
4. LOG entry. Commit on `machine-text`. Push only with the owner's approval.
