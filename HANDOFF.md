# HANDOFF (max 40 lines, 4 000 bytes; history in docs/LOG.md)

Milestone: M2 Local Finnish transcription (approved 2026-11-04); M3 approved for labelling tools only; M1 closed (ADR 0003).
Branch: m3-labels (not pushed; voice-1 fast-forwarded 2026-11-30). main = origin/main = d092701. Commit per slice; push only on owner approval.
Status: summary trial slices A to A6 done (`scripts/summary_trial.py`). Slice B (WER) done; baseline norm 27.8% (101/363). `hotwords` closed (R2, LOG). Slice C done: a default run (no `--prompt`) sends `notes` on a Correction and shows type and span only; a Transcription gets the Listen line, no model. `--think`, any explicit `--prompt` (also `notes`), `--name-list`: test options. Name list in the prompt closed (2 fewer name errors, 3 needed; ADR 0005 2026-11-29).
Tests (TMPDIR outside /tmp, which holds an empty .git; owner may `rmdir /tmp/.git`): `mkdir -p /dev/shm/va-test && TMPDIR=/dev/shm/va-test PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -t .`

## Next
0. ADR 0005 amendment 2026-12-01 (items + Summary line + Gist from machine text; local shortlist before cloud). Gemma 4 12B failed (6/11 vs qwen3 14/21; LOG). Also failed (LOG): Aalto ASR, Aalto + name capitals, Qwen3.5-35B (RAM too small), Sonnet (6/9; ASR names left), name fix, Azure ASR, Finnish Whisper fine-tunes (3), Speechmatics ASR (best WER 26.2% and names, still 9/18). Next: owner picks.
1. OWNER: try a default run on one Record with a Correction and one without (a coding agent never runs it). Then choose the next work: M3 slices 3-5 (parked) or reopen the remote ceiling test (deferred, ADR 0005).
2. Later: test the docs' CLI flags against the parser.

## Decisions (owner-confirmed, copy literally)
- M0/M0.6: docs/LOG.md, GLOSSARY.md, docs/adr/0001. 2026-11-03 M1 grilling: docs/adr/0002, 0003, docs/02 M1 section.
- 2026-11-16 M2 language grilling: docs/adr/0004 amendment 2026-11-16 (Q1-Q9).
  - restic + rclone from apt; remote rclone:pcloud:voice-archive-restic (EU, paid Basic).
  - Snapshot = Archive root without .staging/ and .lock. No forget/prune in M1.
  - backup is manual, takes the lock, stops if import runs; failure = NOT REMOTELY PROTECTED, exit != 0.
  - Log only after exit 0, with snapshot id from --json; restic exit 3 (incomplete) = failure.
  - Status from ~/.local/state/voice-archive/backup.jsonl; lost log = "No backup known".
  - Recovery kit in owner's Bitwarden (+ optional paper); never in pCloud.
  - processing.preservation stays unused; remove at next schema change.
  - s1c: password file not mode 600 (group/other bits) = hard stop. Owner confirmed 2026-11-03: keep the hard stop.
- 2026-11-22: in ADR 0005 amendment 2026-11-30 (word for word; gist clause replaced).
- 2026-11-28: a Correction keeps the words as said (colloquial, not standard Finnish). Slice B reports strict WER and WER without case and punctuation. WER method: LOG slice B. Names slice: ADR 0004 amendment 2026-11-28.

## Open gaps
- Removal slice: align AGENTS.md "Keep original audio authoritative" with ADR 0002.
- `restore-test` logs nothing: no record of the last good one.
- Windows lock (msvcrt) and Windows paths untested. `backup` shows no live progress.
- The entry records the faster-whisper version, not ctranslate2.
- OWNER: update the Bitwarden note (RECOVERY.md is 7 210 bytes since s2e; the note has the 7 185-byte copy).
- OWNER to confirm (agent choices): Bitwarden 2FA recovery code outside Bitwarden (advice in RECOVERY.md); `--again` failing on a `done` Record writes nothing (ADR 0004 gap, s2d); empty text adds no Correction (s2e).
- `sample` not yet run on the real archive: owner runs `va sample --dry-run` first. OWNER to confirm the agent choices in LOG 2026-11-21 (M3 slice 2).
- Speakers merge (no speaker info): decide on a local diarization test (ADR 0004). Name spelling in lines (owner ideas, LOG 2026-11-30).
- M3 slices 3-5 (label format, `label` page, scoring tool): parked since 2026-11-21. Slice 3 updates labelling-guide and pass-mark words to memory/todo/memo (ADR 0005 2026-11-30).
