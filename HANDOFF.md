# HANDOFF (max 40 lines; history goes to docs/LOG.md)

Milestone: M2 Local Finnish transcription (owner-approved 2026-11-04). M1 closed (ADR 0003).
Branch: main (M0-M1 were on ccr-151f37d3-rpa3fl). Commit per slice. Push only on owner approval.

## Slices
- s1a-s1f done: ADRs, backup log, `backup`, `restore-test`, README, real-restic tests, mutation run, RECOVERY.md pass.
- Gate: owner ran rclone config, restic init, backup, restore-test and a one-file restore on real pCloud; confirmed working 2026-11-03.
- s1g done: import works on a restored Archive (clean_staging makes .staging/; cmd_import catches OSError).
- D-07 M1 end review done: docs/M1_END_REVIEW.md (F1-F8).
- s1h done: F1 + F2 fixed (log names root + repo; restore-test uses `--path <root> latest`). Owner reran both on the real remote 2026-11-04: ok.
- s1i-F4 done (RECOVERY.md: `--path "$A"`, older Snapshot id, stale init note; tested on synthetic repo).
- s1i-F3 done (check_password_file refuses archive root, sync folder, git repo; 2 mutants).
- s1j done: F5 (newest source time + "Records changed since" note from changes.jsonl/devices mtime), F6 (naive time = not protected), F7 (time and Clock checks taken inside the lock).
- **M1 closed 2026-11-04** (F1-F7 fixed, F8 accepted, mutation rerun, real-remote backup + restore-test ok, RECOVERY.md in Bitwarden).
- **M2 started 2026-11-04** (owner approved). Grilling Q1-Q26 done, all recommendations accepted. s2a done (ADR 0004, docs/02, GLOSSARY, LOG). s2b in progress: `[asr]` extra installed (faster-whisper 1.2.1 + cuBLAS/cuDNN wheels), CUDA libs load via ctypes preload, espeak-ng 1.51 installed. **Blocked:** owner downloads the model (command in docs/LOG.md 2026-11-04 s2b), then run `scripts/asr_spike.py` (Opus 5.5, medium) and log timings.
- s2c done: Record schema 3 + `migrate` (1->2->3; 2->3 drops processing.preservation, time unchanged, logs `removed`). clock-check now refuses old-schema Records. **Owner step on the real archive** (32 schema 2 Records; import, timeline and clock-check refuse until done): `backup`, `migrate --dry-run`, `migrate`, `verify`, `backup`. Next: s2d (Opus 5.5, medium).

## Decisions (owner-confirmed, copy literally)
- M0/M0.6 decisions: see docs/LOG.md, GLOSSARY.md, docs/adr/0001.
- 2026-11-03 M1 grilling: see docs/adr/0002, docs/adr/0003, docs/02 M1 section.
  - restic + rclone from apt; remote rclone:pcloud:voice-archive-restic (EU, paid Basic).
  - Snapshot = Archive root without .staging/ and .lock. No forget/prune in M1.
  - backup is manual, takes the lock, stops if import runs; failure = NOT REMOTELY PROTECTED, exit != 0.
  - Log only after exit 0, with snapshot id from --json; restic exit 3 (incomplete) = failure.
  - Status from ~/.local/state/voice-archive/backup.jsonl; lost log = "No backup known".
  - Recovery kit in owner's Bitwarden (+ optional paper); never in pCloud.
  - processing.preservation stays unused; remove at next schema change.
  - s1c: password file not mode 600 (group/other bits) = hard stop. Owner confirmed 2026-11-03: keep the hard stop.

## Open gaps
- restic 0.16.4, rclone v1.60.1. Snapshot paths are absolute; restore with `<id>:<root path>`. Excludes must be absolute. Exit 3 = incomplete. Details: docs/LOG.md.
- Removal slice must align AGENTS.md "Keep original audio authoritative" with ADR 0002.
- 160 tests pass. M1 close mutation run (after s1j): 115 mutants, 0 unexpected survivors (only store-skip-fsync; real-restic tests skipped).
- restore-test logs nothing; no record of the last good restore-test. `restic check` does not read all data; the full restore does.
- `backup` shows no live progress. Ctrl-C can leave a stale restic lock (RECOVERY.md covers `restic unlock`).
- Kit: RECOVERY.md goes in a Bitwarden note. The limit is 10 000 characters of the ENCRYPTED value (about 7 400 bytes of text); tests/test_docs_size.py checks it (7 185 bytes now). Setup, backup and restore-test moved to docs/BACKUP.md. Owner pasted the 7 185-byte version into Bitwarden 2026-11-04.
- Kit: GitHub login listed (private repo). Bitwarden 2FA recovery code outside Bitwarden is advice in RECOVERY.md, not a decision: owner to confirm.
- Windows lock (msvcrt) and Windows paths untested.
