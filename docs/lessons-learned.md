# Lessons learned (M0 and M1)

Running note. Add a line when a session shows something new. Keep each item short.
Items marked (shared) fit other projects. The rest are specific to this project or to audio and backup work.
The ai-context index expects a copy of this file in `ai-context/lessons/` (not copied yet).

## Process

- (shared) Grill the design before a milestone. The M0.6 grilling (Q1-Q20) settled Timeline and recorder time (ADR 0001). The M1 grilling replaced age + pCloud Drive by restic (ADR 0003) and closed U-09 as D-07. Both cut work before code existed.
- (shared) Scope grows quietly. M0 became M0.6 after real data showed that a sorted folder was not enough. The owner noted it and kept `clock-check` by choice. Record such a choice in the log when it happens.
- (shared) Run a fresh-session end review at each milestone, with a larger model. The M1 review found two high false-OK bugs (F1, F2) in code that already had 128 tests and 107 mutants.
- (shared) Do the end review before the owner gate on the real system. The M1 gate `restore-test` ran with the F2 bug, so the owner had to rerun it after s1h.
- (shared) A review finding becomes a slice with its own commit, tests that fail without the fix, and mutants for safety rules. s1h and s1i-F3 followed this and it worked.
- (shared) Read the recovery document as a new user, in a clean shell, before the gate. The s1f read-through found missing steps: no `RESTIC_PASSWORD_FILE` export, no `A=` line, and `import` failing on a restored Archive (fixed in s1g).
- (shared) Test every command in a document on synthetic data. A stale claim ("restore is relative to the Archive root") survived from s1b to s1d until a real restore test showed it was wrong.
- (shared) A status line in a document says what was tested and what was not ("`git clone` is untested").
- The mutation rule changed on 2026-11-03: one full run per milestone, new mutants only for safety rules (data loss or false OK), unit tests per slice. This kept slices fast. The full M1 run ended with 115 mutants and 0 unexpected survivors.
- Three gaps in M0 came from mutants, not tests: a corrupt stored original and two CLI exit codes. Mutants found what review missed.

## Test design

- (shared) A fake of an external tool encodes our belief about that tool. F2 passed every test because the fake runner returned what we expected. Add a few tests against the real tool, with data that can disagree (two Archive roots in one repository).
- (shared) Mutation runs that skip the real-tool tests (12 s each) leave tool assumptions uncovered. State this in the handoff.
- (shared) Test data must disagree with the code under test: compute expected hashes independently, and use files with a wrong mtime.
- A test that passes with the fix removed is worthless. Check each new test against the old code (`git stash` the source). All new tests in s1g to s1j did this.

## Design

- (shared) Any record of "this was done" must name what it covers. The backup log lacked the Archive root and repository, so a backup of a test Archive made the real one look protected (F1). Bind log lines and status to root and repository.
- (shared) A check that compares "latest" must filter by what it checks. `restic snapshots latest` returned the newest Snapshot of any path (F2).
- (shared) Reuse an existing safety check for a new input. `check_location` already refused sync folders and git repositories. It took a few lines to apply it to the password file (F3).
- (shared) Fail closed on strange input. A Record time without a UTC offset crashed the status line (F6). It now counts as not protected.
- A backup that restic marks incomplete (exit 3) still saves a Snapshot, and it can be `latest`. Documents must say how to restore an older Snapshot (F4).
- A name-based sync-folder check misses other places (F8: a pCloud Drive letter under `/mnt`). The owner accepted this. Document known holes in the review file.

## restic and rclone (0.16.4 and 1.60.1)

- Excludes must be absolute paths. An anchored relative exclude is ignored.
- `--json` errors go to stderr. Exit 3 still prints a summary with a `snapshot_id`, so log a backup only after exit 0.
- Snapshot paths are absolute. Restore with `<id>:<root path>`, and filter with `--path` when the repository holds several paths.
- `snapshots --json --path X latest` with no match gives `[]` and exit 0, not an error.
- `restic check` does not read all data. A full restore does.
- Ctrl-C can leave a stale repository lock (`restic unlock`).

## Tooling and environment

- (shared) A wait loop with `pgrep -f name` matches its own command line and never ends. This is already in the bagbadger lessons, and it cost 40 minutes again here. The rule was not in `AGENTS.md`, so it was not read. Put recurring tool traps into the project rules file, not only into a lessons copy.
- (shared) A background-task notice can describe only the wrapper command. Check that the real process ended before you report a result.
- (shared) An external limit applies to its own measure. Bitwarden's 10 000 limit counts the encrypted value (about 4/3 of the text plus 70 characters), so a 9 935-character file failed. Ask how a limit is measured before trimming, and write the size test with the same measure.
- (shared) Do not make a second copy of a document to fit a limit. A generated kit file was built and dropped. Split the source by audience instead: recovery steps in `RECOVERY.md`, owner tasks in `BACKUP.md`.
- A hard stop the owner confirmed (password file must be mode 600) is a decision. Keep it in `HANDOFF.md` so no later slice softens it.
