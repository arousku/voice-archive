# HANDOFF (max 40 lines; history goes to docs/LOG.md)

Milestone: M1 Preservation, slim restic (owner-approved 2026-11-03; ADR 0003). M0.6 done.
Branch: ccr-151f37d3-rpa3fl. Commit per slice. Push only on owner approval.

## Slices
- s1a docs: ADR 0002 (audio removal rule), ADR 0003 (slim restic), GLOSSARY, D-07, plan: done
- s1b State root + backup log; "Last good backup" line in list/import: done (backup_log.py, VOICE_ARCHIVE_STATE)
- s1c runner seam + `backup` (backup.py; fake runner tests; local restic demo ok): done
- s1d `restore-test` (restore_test.py; fake runner tests; local restic demo ok): done
- s1e README, real-restic tests, mutation run: done
- s1f RECOVERY.md read-through; all restic/voice-archive steps run in a clean shell on a local repo: done
- Next: owner decides on s1g (import without .staging/, see gaps), then owner gate steps (rclone config, init, backup, restore-test, one file)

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
  - s1c: password file not mode 600 (group/other bits) = hard stop. Owner confirmed 2026-11-03: keep the hard stop.

## Open gaps
- Installed 2026-11-03: restic 0.16.4, rclone v1.60.1 (pcloud backend present). No rclone remote yet.
- restic 0.16.4 backup exit codes (man page): 0 ok, 1 fatal (no snapshot), 3 incomplete snapshot.
- restic 0.16.4 (synthetic data): snapshot paths are absolute; `restore latest` recreates the full path under --target. `restore <id>:<root path>` restores the root's contents directly (used by restore-test, RECOVERY.md). Excludes must be absolute (`--exclude $ROOT/.staging --exclude $ROOT/.lock`); `--exclude /.lock` with source `.` did NOT exclude. Unreadable file: exit 3, snapshot still made.
- Removal slice must align AGENTS.md "Keep original audio authoritative" with ADR 0002.
- 125 tests pass. Mutation check at M1 end: 107 mutants, 0 unexpected survivors (real-restic tests skipped in that run).
- restore-test logs nothing; the owner keeps no record of the last good restore-test. `restic check` does not read all data; the full restore does.
- `backup` captures restic output: no live progress during a long first backup to pCloud.
- Ctrl-C during backup can leave a stale restic lock in the repository; RECOVERY.md draft covers `restic unlock`.
- `import` into a restored Archive crashes (traceback, nothing written): the Snapshot has no .staging/ and clean_staging needs it. cmd_import does not catch OSError. RECOVERY.md runs `init` after restore as the workaround.
- Kit: GitHub repo is private, so the GitHub login is in the kit list. Bitwarden 2FA recovery code outside Bitwarden is advice in RECOVERY.md, not a decision.
- Windows lock (msvcrt) and Windows paths untested.
- Expected mutation survivor: removing fsync in store.py.
