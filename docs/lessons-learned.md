# Lessons learned (voice-archive)

Running note. Add a line when a session shows something new. Keep each item short.
Items marked (shared) fit other projects. The rest are specific to this project or to audio, backup and local LLM work.
Every item ends with the date of its last edit. `[enforced: PATH]` means a test or script enforces it; no tag means a manual habit.
At session end, copy this file to `ai-context/lessons/voice-archive.md` and update its line in the `README.md` there.

## Process

- (shared) Grill the design before a milestone. The M0.6 grilling (Q1-Q20) settled Timeline and recorder time (ADR 0001). The M1 grilling replaced age + pCloud Drive by restic (ADR 0003) and closed U-09 as D-07. Both cut work before code existed. (2026-11-04)
- (shared) Scope grows quietly. M0 became M0.6 after real data showed that a sorted folder was not enough. The owner noted it and kept `clock-check` by choice. Record such a choice in the log when it happens. (2026-11-04)
- (shared) Run a fresh-session end review at each milestone, with a larger model. The M1 review found two high false-OK bugs (F1, F2) in code that already had 128 tests and 107 mutants. (2026-11-04)
- (shared) Do the end review before the owner gate on the real system. The M1 gate `restore-test` ran with the F2 bug, so the owner had to rerun it after s1h. (2026-11-04)
- (shared) A review finding becomes a slice with its own commit, tests that fail without the fix, and mutants for safety rules. s1h and s1i-F3 followed this and it worked. (2026-11-04)
- (shared) Read the recovery document as a new user, in a clean shell, before the gate. The s1f read-through found missing steps: no `RESTIC_PASSWORD_FILE` export, no `A=` line, and `import` failing on a restored Archive (fixed in s1g). (2026-11-04)
- (shared) Test every command in a document on synthetic data. A stale claim ("restore is relative to the Archive root") survived from s1b to s1d until a real restore test showed it was wrong. (2026-11-04)
- (shared) A command in a note can depend on the current directory. `.venv/bin/hf` worked only from the repo root. Write commands that work from any directory, or say where to run them. (2026-11-28)
- (shared) A status line in a document says what was tested and what was not ("`git clone` is untested"). (2026-11-04)
- (shared) Keep the handoff short with a line limit and a byte limit; long lines pass a line limit alone. Delete an item when it is done; the log holds the history. The handoff grew to 9 624 bytes in 40 lines. [enforced: tests/test_docs_size.py] (2026-11-28)
- (shared) After a local merge, never `git pull --rebase`: it drops the merge and replays its parents' commits. Use `--ff-only` or `--no-rebase`. (From bagbadger.) (2026-11-28)
- (shared) Chain a check and a commit with `&&`, never `;`, and read the diffstat before you commit a trim. In bagbadger, a "remove the trailing blank line" edit emptied a 3 486-line log. (2026-11-28)
- The mutation rule changed on 2026-11-03: one full run per milestone, new mutants only for safety rules (data loss or false OK), unit tests per slice. This kept slices fast. The full M1 run ended with 115 mutants and 0 unexpected survivors. (2026-11-04)
- Three gaps in M0 came from mutants, not tests: a corrupt stored original and two CLI exit codes. Mutants found what review missed. (2026-11-04)

## Test design

- (shared) A fake of an external tool encodes our belief about that tool. F2 passed every test because the fake runner returned what we expected. Add a few tests against the real tool, with data that can disagree (two Archive roots in one repository). (2026-11-04)
- (shared) Mutation runs that skip the real-tool tests (12 s each) leave tool assumptions uncovered. State this in the handoff. (2026-11-04)
- (shared) Test data must disagree with the code under test: compute expected hashes independently, and use files with a wrong mtime. (2026-11-04)
- (shared) A mutant runner checks every pattern before it runs anything. In the M2 run one stale pattern (`migrate-dry-run-writes`) had never run in a pass, and the runner stopped mid-run on it. [enforced: scripts/mutation_check.py] (2026-11-28)
- (shared) A test environment can hold a trap that the fixtures lack. An empty `/tmp/.git` made the archive refuse its root under /tmp, so archive tests fail there; set `TMPDIR` to a clean folder. (2026-11-28)
- (shared) Tests of dates and expiry use a fixed clock and fixed-date fixtures, or they fail after midnight. (From bagbadger.) (2026-11-28)
- A test that passes with the fix removed is worthless. Check each new test against the old code (`git stash` the source). All new tests in s1g to s1j did this. (2026-11-04)

## LLM trials and evaluation

- (shared) Choose a variant on tuning data only, and run the holdout once. Prompt variants here were tuned and scored on the same 4 clips, so those scores are optimistic. A check that compares a value with the data it came from is circular. (2026-11-28)
- (shared) A guard that runs clean may have a blind rule. "0 span failures" proves nothing until planted faults in synthetic input are flagged. A wrongly translated noun passed every guard. (2026-11-28)
- (shared) After each prompt change, rerun the same clips and compare the count of false positives. In slice A3, rules added to fix one clip made the results worse on the rule that matters. (2026-11-28)
- (shared) LLM thinking mode cost 2 to 4 times the time and did not improve item quality (qwen3:14b, slice A5). (2026-11-28)
- (shared) Logs, handoffs and memory record counts and ids only, never private text. The agent reads private text only for a task the owner approves, and never writes it down. (2026-11-28; changed 2026-11-30)
- (shared) Measure before you choose. Models were compared by ear because no WER tool existed (slice B adds one). (2026-11-28)
- An LLM on machine ASR text gave 0 of 6 todo precision on hard clips, and 1 of 2 on corrected clips. Items now come only from a Correction. (2026-11-28)

## Design

- (shared) Any record of "this was done" must name what it covers. The backup log lacked the Archive root and repository, so a backup of a test Archive made the real one look protected (F1). Bind log lines and status to root and repository. (2026-11-04)
- (shared) A check that compares "latest" must filter by what it checks. `restic snapshots latest` returned the newest Snapshot of any path (F2). (2026-11-04)
- (shared) Reuse an existing safety check for a new input. `check_location` already refused sync folders and git repositories. It took a few lines to apply it to the password file (F3). (2026-11-04)
- (shared) Fail closed on strange input. A Record time without a UTC offset crashed the status line (F6). It now counts as not protected. (2026-11-04)
- A backup that restic marks incomplete (exit 3) still saves a Snapshot, and it can be `latest`. Documents must say how to restore an older Snapshot (F4). (2026-11-04)
- A name-based sync-folder check misses other places (F8: a pCloud Drive letter under `/mnt`). The owner accepted this. Document known holes in the review file. (2026-11-04)

## restic and rclone (0.16.4 and 1.60.1)

- Excludes must be absolute paths. An anchored relative exclude is ignored. (2026-11-04)
- `--json` errors go to stderr. Exit 3 still prints a summary with a `snapshot_id`, so log a backup only after exit 0. (2026-11-04)
- Snapshot paths are absolute. Restore with `<id>:<root path>`, and filter with `--path` when the repository holds several paths. (2026-11-04)
- `snapshots --json --path X latest` with no match gives `[]` and exit 0, not an error. (2026-11-04)
- `restic check` does not read all data. A full restore does. (2026-11-04)
- Ctrl-C can leave a stale repository lock (`restic unlock`). (2026-11-04)

## Tooling and environment

- (shared) A wait loop with `pgrep -f name` matches its own command line and never ends. This is already in the bagbadger lessons, and it cost 40 minutes again here. The rule was not in `AGENTS.md`, so it was not read. Put recurring tool traps into the project rules file, not only into a lessons copy. (2026-11-04)
- (shared) A background-task notice can describe only the wrapper command. Check that the real process ended before you report a result. (2026-11-04)
- (shared) An external limit applies to its own measure. Bitwarden's 10 000 limit counts the encrypted value (about 4/3 of the text plus 70 characters), so a 9 935-character file failed. Ask how a limit is measured before trimming, and write the size test with the same measure. [enforced: tests/test_docs_size.py] (2026-11-04)
- (shared) Do not make a second copy of a document to fit a limit. A generated kit file was built and dropped. Split the source by audience instead: recovery steps in `RECOVERY.md`, owner tasks in `BACKUP.md`. (2026-11-04)
- (shared) A subagent defined in a session is not in that session's agent list; agents load at session start. Plan the first delegated run for a new session. (2026-11-28)
- (shared) A spec for a weaker agent names its pattern files; "as the other tests do" made a bagbadger agent stop. (2026-11-28)
- A hard stop the owner confirmed (password file must be mode 600) is a decision. Keep it in `HANDOFF.md` so no later slice softens it. (2026-11-04)
