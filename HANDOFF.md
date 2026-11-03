# HANDOFF (max 40 lines; history goes to docs/LOG.md)

Milestone: M1 Preservation, slim restic (owner-approved 2026-11-03; ADR 0003). M0.6 done.
Branch: ccr-151f37d3-rpa3fl. Commit per slice. Push only on owner approval.

## Slices
- s1a docs: ADR 0002 (audio removal rule), ADR 0003 (slim restic), GLOSSARY, D-07, plan: done
- s1b State root + backup log; "Last good backup" line in list/import: done (backup_log.py, VOICE_ARCHIVE_STATE)
- s1c runner seam + `backup` (backup.py; fake runner tests; local restic demo ok): done
- s1d `restore-test` (restore_test.py; fake runner tests; local restic demo ok): done
- s1e README done; next: final RECOVERY.md read-through (larger model), one mutation run (real-restic tests done: tests/test_restic_real.py, skip without restic), then owner gate. Mutation run: done. RECOVERY.md (DRAFT written; restore steps fixed in s1d, docs/RECOVERY.md; finish after s1c/s1d), README, real-restic tests, mutation check (needs restic installed)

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
  - Owner runs rclone config, restic init, first backup, restore-test (or approves each).
  - s1c: password file not mode 600 (group/other bits) = hard stop. Owner said "go" to this plan; reversible.

## Open gaps
- Installed 2026-11-03: restic 0.16.4, rclone v1.60.1 (pcloud backend present). No rclone remote yet.
- restic 0.16.4 backup exit codes (man page): 0 ok, 1 fatal (no snapshot), 3 incomplete snapshot.
- restic 0.16.4 (synthetic data): snapshot paths are absolute; `restore latest` recreates the full path under --target. `restore <id>:<root path>` restores the root's contents directly (used by restore-test, RECOVERY.md). Excludes must be absolute (`--exclude $ROOT/.staging --exclude $ROOT/.lock`); `--exclude /.lock` with source `.` did NOT exclude. Unreadable file: exit 3, snapshot still made.
- Removal slice must align AGENTS.md "Keep original audio authoritative" with ADR 0002.
- 125 tests pass. Mutation check at M1 end: 107 mutants, 0 unexpected survivors (real-restic tests skipped in that run).
- restore-test logs nothing; the owner keeps no record of the last good restore-test. `restic check` does not read all data; the full restore does.
- `backup` captures restic output: no live progress during a long first backup to pCloud.
- Ctrl-C during backup can leave a stale restic lock in the repository; RECOVERY.md draft covers `restic unlock`.
- Windows lock (msvcrt) and Windows paths untested.
- Expected mutation survivor: removing fsync in store.py.
