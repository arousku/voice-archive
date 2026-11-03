# M1 end review (D-07)

Date: 2026-11-03. Fresh session, Opus 5.5, high effort. Scope: M1 code (`backup.py`, `backup_log.py`, `restore_test.py`, `store.clean_staging`, CLI), tests, `docs/RECOVERY.md`, against docs/02 M1, ADR 0002, ADR 0003 and AGENTS.md. No code changed in this review.

Tests: `PYTHONPATH=src python3 -m unittest discover -s tests -t .` → 128 tests OK.
Demos ran on synthetic WAV files with a local restic 0.16.4 repository and a scratch State root. The real State root was not changed.

## Findings (most severe first)

Status: F1 and F2 fixed in s1h.

### F1 — high, false OK: the backup log does not record which Archive root or repository it covers
`backup_log.record_good_backup` writes `at`, `snapshot_id` and `versions`. `status_line` takes the newest entry for every Archive.
A backup of any Archive root to any repository counts as "Last good backup" for all Archives.
Demo: archive `real` with 2 imported Records, never backed up. `backup --archive test --repo <local repo>`. Then `list --archive real` printed `Last good backup: …; 0 Records imported since`.
Fix proposal: log the resolved Archive root and the repository. `last_good_backup` counts only entries for the current root. Old entries without a root count as unknown ("No backup known" until the next `backup`). Show the repository in the status line.
Trade-off: after a move or on a new PC the status shows "No backup known". RECOVERY.md already calls that correct.

### F2 — high, false OK: restore-test validates the newest Snapshot of any path
`restic snapshots --json latest` gives the newest Snapshot in the repository, of any path. A path mismatch only prints a `note:`; the exit stays 0 with "restore-test ok".
Demo: back up `real`, then `test`, to one repository. `restore-test --archive real` restored the `test` Snapshot, printed "2 Records added" and "restore-test ok", exit 0.
Fix proposal: ask restic for the latest Snapshot of this Archive root (`--path <root>`). None found, or a different path = RESTORE TEST FAILED.
The fake runner could not catch this, because it encodes our belief about restic output. Add a real-restic test with two Archive roots in one repository.

### F3 — medium, key safety: the password file location is not checked
ADR 0003: the key is never in pCloud, the repository or the Archive root. `check_password_file` checks only the mode.
A password file in a pCloud sync folder puts the key in the same account as the encrypted repository. A password file in the Archive root goes into every Snapshot.
Fix proposal: refuse a password file in a sync folder, in a git repository or inside the Archive root (reuse `check_location` plus a root check).

### F4 — medium, documentation: RECOVERY.md assumes `latest` is good
restic exit 3 (incomplete) still saves a Snapshot. `backup` reports it as a failure, but it becomes `latest`.
`restore-test` then fails (safe). The "Restore one file" and "Restore everything" steps use `latest:$A` and do not say what to do when the file is missing or `verify` reports problems: list the Snapshots and restore an older id.
With several Archive root paths in the repository (for example after a move to a new PC), `latest:$A` needs the newest Snapshot of that path; the text should say so.
Also stale: step 6 says "`import` fails without .staging/". Since s1g, `import` makes it. `init` is still a harmless step.

### F5 — low: the status counts only first imports
`status_line` uses `sources[0].imported_at`. A new occurrence of a known file, `clock-check` and `migrate` change Records after a backup. The status still says "0 Records imported since".
RECOVERY.md tells the owner to back up after these commands, but the status line does not show the gap.
Fix proposal: use the newest `imported_at` of all sources, and add a note when `history/changes.jsonl` or the clock-check file is newer than the last good backup.

### F6 — low: status line crashes on a Record time without a UTC offset
`imported_at > at` raises TypeError when `imported_at` has no offset (only possible after a hand edit). It is not caught, so `list` and `import` end in a traceback. The code means to count such a Record as not protected.

### F7 — very low: `import` takes its time and clock checks before the lock
`import_folder` sets `imported_at` and loads clock checks before `writer_lock`. The gap is microseconds, so a backup cannot fit in it in practice. Move both inside the lock when F5 is fixed.

### F8 — low, carried from M0 (D-01): the sync-folder check is by name only
`SYNC_FOLDER_HINTS` matches path parts that contain "onedrive" or "pcloud". pCloud Drive on a Windows drive letter appears in WSL as `/mnt/<letter>/…` and passes. Other sync tools also pass. The M1 plan says "any auto-sync folder".
Owner question: which drive letter does pCloud Drive use? Then refuse that `/mnt/<letter>`.
Decision 2026-11-04: accepted, no code. Low relevance (Archive and password file live in the WSL home). The check stays name-based; keep the Archive root and password file out of `/mnt/<letter>` sync drives by hand.

## Checked, no finding
- A good backup is logged only after restic exit 0 with a summary snapshot id. Exit 3, missing tool, missing id and Ctrl-C give NOT REMOTELY PROTECTED and exit != 0.
- The log time is taken before restic starts, inside the lock. `import` cannot run during `backup`.
- The password reaches restic only through `RESTIC_PASSWORD_FILE`; other restic password and repository variables are dropped. Mode 600 is a hard stop.
- The restore folder is mode 700, outside sync folders and outside the Archive root, and deleted in `finally`. A failed delete prints the path and fails the command.
- `restore-test` checks every Original's hash against its name and runs `verify` on the restored copy. A missing Original or an orphan gives RESTORE TEST FAILED.
- Nothing in M1 deletes from the Archive root or runs `forget`/`prune`.

## Context
The M1 mutation run skips the real-restic tests. So assumptions about the restic CLI (the `latest` output, `<id>:<path>`) are not mutation-covered. F2 is an example.
