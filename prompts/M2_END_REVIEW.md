# M2 end review prompt (D-07)

Start a fresh session with Opus 5.5, high effort. Then give it this text: "Read AGENTS.md and prompts/M2_END_REVIEW.md, then do the review."

## Role
You review M2 (local Finnish transcription) before the owner's gate. You find faults. You do not fix them. Write findings to `docs/M2_END_REVIEW.md`, most severe first, in the format of `docs/M1_END_REVIEW.md` (F1, F2, ... with severity, demo, fix proposal, trade-off).

## Hard limits
- The real archive and the real State root are out of reach. Do not read, list or open `~/.local/state/voice-archive` (it holds benchmark reports and models with real transcripts), recordings, or any transcript.
- Start every Bash command with `unset VOICE_ARCHIVE_ROOT; export VOICE_ARCHIVE_STATE=<scratch folder>`. Demos use fabricated audio (`espeak-ng` clips, generated WAV) in a scratch archive.
- No network. No commit, no push. You may add scratch scripts only under the scratchpad folder.

## Scope
Part 1, branch `main` at HEAD: `asr.py`, `asr_faster_whisper.py`, `transcribe.py`, `correct.py`, `benchmark.py`, `migrate.py` (schema 3), `records.py` validation, the `transcribe`, `correct`, `show`, `benchmark`, `path` commands in `cli.py`, and their tests. Compare with `docs/adr/0004-local-finnish-transcription.md` (with both amendments), `docs/02_IMPLEMENTATION_PLAN.md` M2, `docs/ASR.md`, `GLOSSARY.md`, and `AGENTS.md`.
Part 2, merged into `main` on 2026-11-17 (merge commit `e72eb63`; `git diff e72eb63^1 e72eb63`): s2j and s2k (language `auto`, `multilingual`, the `languages` limit, the detection proxy, benchmark setup lists and trace), s2m (`condition_on_previous_text` key and `benchmark --no-condition-on-previous-text`) and s2l (entry field `language`, from the engine's `last_language`). The owner merged before this review, so the review covers the merged code. No `transcribe --pending` has run on the real archive yet.

## Questions to answer
1. Does any path lose or overwrite data? Check: a Transcription is never replaced; a Correction is never replaced; `--again` and `--retry-failed`; a `done` Record that fails again; the lock window (ASR runs without the lock, writes take it and read again); atomic writes; `migrate` 2 to 3 (dry run writes nothing; checks every Record before any write).
2. Does any path show a false OK? Check: hash check before ASR; entry `audio_sha256`; failure states; `show` when a newer Transcription follows a Correction; the "Records changed since... run backup" note; NOT REMOTELY PROTECTED.
3. Does any path leak transcript text? Check stdout, stderr, notices, `changes.jsonl`, exception messages, the editor temp file (mode, folder, deletion on every exit path), benchmark report (mode 600, folder 700, never overwritten) and the `path` command.
4. Is the engine offline? Check `local_files_only`, `HF_HUB_OFFLINE`, no download code, and the proxy in s2k.
5. Do the tests prove what they claim? Look for expected values derived from the code under test, fakes that encode a belief about faster-whisper or ctranslate2, and tests skipped by default. Run the full suite with real restic and the real ASR model (the model exists in the State root; running the real-engine tests there is allowed).
6. Is the mutation record complete? `docs/LOG.md` has the M2 run (127 mutants). s2j and s2k changed `asr_faster_whisper.py`, `benchmark.py` and `cli.py` after it. Say which new rules need mutants (a rule where a bug loses data or shows a false OK) and which do not. Do not add mutants yourself.
7. Do the docs match the code (ASR.md flags, ADR 0004, GLOSSARY terms, RECOVERY.md backup line and its size test)?

## Known open gaps (confirm or close each; do not rediscover)
See "Open gaps" in `HANDOFF.md`: `--again` failing on a `done` Record writes nothing; `correct` does not wait for the lock and cannot correct to empty text; the 30-minute lock wait drops the result; MP3 through faster-whisper is first tested at the owner's gate; the entry records the faster-whisper version, not ctranslate2.
Already decided (ADR 0004 amendment 2026-11-16, built in s2l): the entry stores `language` without a schema change. Check that old entries without `language` still validate and that `show` and `migrate` handle both.

## Test commands
```bash
PYTHONPATH=src python3 -m unittest discover -s tests -t .
```
Report the exact counts. The full run takes about 90 seconds.

## Output
`docs/M2_END_REVIEW.md`: date, model and effort, test result, findings with status "open", a short list of what you checked and found sound, and what you could not check.
