# HANDOFF (max 40 lines, 4 000 bytes; history in docs/LOG.md)

Milestone: M2 Local Finnish transcription (owner-approved 2026-11-04). M3 is approved for the labelling tools only. M1 closed (ADR 0003).
Branch: m3-labels (not pushed). main = origin/main = d092701. Commit per slice. Push only on owner approval.
Status: summary trial slices A to A6 done (`scripts/summary_trial.py`). Default prompt a2b, English only. `--think` and `--prompt grouped` are test options.
Tests: an empty `/tmp/.git` exists (owner may `rmdir /tmp/.git`), so run `mkdir -p /dev/shm/va-test && TMPDIR=/dev/shm/va-test PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -t .`

## Next
1. OWNER picks and corrects holdout clip 5, a 30-60 s account (LOG 2026-11-28); clips 1-4 are corrected.
2. Slice B: WER in `benchmark` against the newest Correction (no Name list), `large-v3` against `large-v3-turbo`. Optional: owner corrects S2-4. Sonnet 5.5, medium, advisor before the commit.
3. Names slice (LOG 2026-11-28 Q1-Q9): Name list in the Archive root, `hotwords` on/off by WER; then the prompt use, tuning clips only.
4. Holdout run, once, with the best variant (AGENTS.md holdout rule).
5. A written decision on a remote ceiling test. Then slice C: ADR 0005 amendment (item types and Stale, English only, decisions below, a question is not a todo).
6. Later: a test that checks CLI flags in the docs against the parser.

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
- 2026-11-22 (goes into ADR 0005 in slice C): machine text gets the gist (a pointer, labelled machine-written) and the listen line; items only from a Correction; one account is one Memory (GLOSSARY); every Item is a proposal until accepted, no auto todo list yet (reopen after todo precision on machine text is measured; a future auto list shows the span, not the English summary); no remote LLM and no cloud ASR (AGENTS.md privacy defaults) until a written decision.
- 2026-11-28: a Correction keeps the words as said (colloquial, not standard Finnish). Slice B reports strict WER and WER without case and punctuation.

## Open gaps
- Removal slice must align AGENTS.md "Keep original audio authoritative" with ADR 0002.
- `restore-test` logs nothing; no record of the last good restore-test.
- Windows lock (msvcrt) and Windows paths untested. `backup` shows no live progress.
- The entry records the faster-whisper version, not ctranslate2.
- Bitwarden note: owner pasted the 7 185-byte RECOVERY.md on 2026-11-04; the file is 7 210 bytes since s2e. OWNER: update the note.
- OWNER to confirm (agent choices): Bitwarden 2FA recovery code outside Bitwarden (advice in RECOVERY.md); `--again` failing on a `done` Record writes nothing (ADR 0004 gap, s2d); empty text adds no Correction (s2e).
- `sample` not yet run on the real archive: owner runs `va sample --dry-run` first. OWNER to confirm the agent choices in docs/LOG.md 2026-11-21 (M3 slice 2): split, no-item candidates, 2 h cap, length source, sample.jsonl keys.
- M3 slices 3-5 (label format, `label` page, scoring tool) are parked since the 2026-11-21 grilling.
