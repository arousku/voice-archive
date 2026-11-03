# HANDOFF (max 40 lines; history goes to docs/LOG.md)

Milestone: M1 Preservation, slim restic (owner-approved 2026-11-03; ADR 0003). M0.6 done.
Branch: ccr-151f37d3-rpa3fl. Commit per slice. Push only on owner approval.

## Slices
- s1a-s1f done: ADRs, backup log, `backup`, `restore-test`, README, real-restic tests, mutation run, RECOVERY.md pass.
- Gate: owner ran rclone config, restic init, backup, restore-test and a one-file restore on real pCloud; confirmed working 2026-11-03.
- **Next: s1g** (Sonnet 5.5, medium effort; new session). Then D-07 M1 end review (fresh session, larger model). Do not start M2.

## s1g: import works on a restored Archive
- Bug: the Snapshot excludes .staging/. `import` then fails: store.clean_staging (importer.py:127, under writer_lock) calls iterdir on a missing folder. cmd_import does not catch OSError, so the owner sees a traceback. Nothing is written.
- Fix 1: clean_staging makes .staging/ (mkdir exist_ok) before iterdir. .staging/ is derived and never trusted. Do not add it to open_archive: verify and list must write nothing.
- Fix 2: cmd_import catches OSError: print "error: ...", exit 1. Same pattern as the s1d-fix in cmd_backup.
- Tests: (a) unit: delete .staging/, then import: exit 0, Original stored, .staging/ exists. (b) test_restic_real.py: backup, restore `latest:$A` into a new folder, import into it with no init: exit 0. (c) cmd_import with an OSError: exit 1, no traceback.
- RECOVERY.md step 6 keeps `init` (harmless). Run unit tests only; no new mutant (not a safety rule).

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
- 125 tests pass. M1 mutation run: 107 mutants, 0 unexpected survivors (only store-skip-fsync; real-restic tests skipped).
- restore-test logs nothing; no record of the last good restore-test. `restic check` does not read all data; the full restore does.
- `backup` shows no live progress. Ctrl-C can leave a stale restic lock (RECOVERY.md covers `restic unlock`).
- Kit: owner stored RECOVERY.md in Bitwarden 2026-11-03 (older version); owner updates it to the 3144be2 version at the PC. restic password stored in Bitwarden (owner, 2026-11-03). pCloud and GitHub logins with 2FA codes: owner checks.
- Kit: GitHub login listed (private repo). Bitwarden 2FA recovery code outside Bitwarden is advice in RECOVERY.md, not a decision: owner to confirm.
- Windows lock (msvcrt) and Windows paths untested.
