# Log

- 2026-11-01: Grilling session settled lessons and domain terms. GLOSSARY.md, AGENTS.md rules and record example updated (commit e78d74b). M0 started.
- 2026-11-01: M0 implemented in slices s0-s5 (commits on ccr-151f37d3-rpa3fl). 38 unittest tests, mutation script scripts/mutation_check.py (28 mutants). Three gaps found by mutants and closed: corrupt stored original, CLI exit codes for verify and import.
- 2026-11-03: Owner tested M0 on 32 real Kodak MP3 files (verify ok). Grilling Q1-Q20 settled Timeline and recorder time (ADR 0001). M0.6 slices s6a-s6c committed. 75 tests, 67 mutants. Owner noted the scope grew past a sorted folder; clock-check kept by owner choice.
- 2026-11-03: Owner verified M0.6 gate (verify ok, Timeline order checked by script; playback trusted). Clock check kodak-vrc550 +02:00 recorded.
- 2026-11-03: M1 grilling. Owner chose slim restic over age + pCloud Drive (ADR 0003) and a rule that audio is removed only after a Verified transcript (ADR 0002; built after M2). U-09 closed as D-07. M1 slice s1a (docs) committed.
- 2026-11-03: M1 slice s1b committed: State root (VOICE_ARCHIVE_STATE, default ~/.local/state/voice-archive), backup.jsonl reader/writer, status line in list and import. 82 tests.
- 2026-11-03: restic 0.16.4 local check (synthetic data): absolute excludes work, anchored relative excludes do not; restore is relative to the Archive root; unreadable file gives exit 3.
- 2026-11-03: M1 slice s1c committed: `backup` command (backup.py) with runner seam. Log only on restic exit 0 + summary snapshot_id; all else NOT REMOTELY PROTECTED. Password only via RESTIC_PASSWORD_FILE, mode 600 enforced. restic 0.16.4 writes --json errors to stderr; exit 3 still prints a summary with a snapshot_id. 102 tests, 84 mutants.
- 2026-11-03: M1 slice s1d committed: `restore-test` (restore_test.py). restic check, snapshots --json latest, restore `<id>:<path>` into a mode-700 temp folder, name-hash check, verify on the copy, Records added/changed/missing report, folder deleted in finally. Found: the s1b-era note "restore is relative to the Archive root" was wrong; RECOVERY.md restore steps fixed. 121 tests, 105 mutants.
