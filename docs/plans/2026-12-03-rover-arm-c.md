# Plan: ROVER arm C, three different local models (trial)

Status: **APPROVED 2026-12-03** (owner wrote "approved"). **RUN 2026-12-03:** voted normalised 132/498, strict 151/498: **PASS** (Whisper 150/162). Not adopted (LOG). Follows docs/plans/2026-12-03-rover-trial.md (arm A failed, arm B passed). Agreed in owner grilling on 2026-12-03 (Q1-Q5, all "yes").

## Question

Does a vote of Whisper large-v3 with two other local models lower the WER on the same clips?

## Fixed before the run

- Order: sweep `base` (pivot), Finnish-NLP `whisper-large-finnish-v3-ct2`, Aalto `wav2vec2-xlarge-48l-fi-471k-finetuned`. Finnish-NLP is second so that a word that both outvote with takes its case and punctuation (Aalto has none).
- Each model keeps the settings of its test of 2026-12-01 (`scripts/whisper_ft_trial.py`, `scripts/aalto_asr_trial.py`).
- The same 17 clips as arms A and B. Method, script and scoring of `scripts/rover_trial.py` unchanged.
- Pass rule: normalised edits at most 140 of 498 **and** strict edits at most 162. The pivot must give 150/162, else no verdict.
- One transcription run per model and one vote run. No change after the vote.
- A pass is not adopted. It needs a test on new clips (these 17 are tuning clips), then a new decision.

## Privacy and who runs

The two models are downloaded again (several GB). Transcription runs on this PC; nothing is uploaded. The agent runs the downloads, both transcriptions and the vote, sees ids and counts only, and opens no text file.

## Known before the run

On 9 of the clips (2026-12-01): Aalto 61/363 normalised edits, Finnish-NLP and large-v3 101/363.
