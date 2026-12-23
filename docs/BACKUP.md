# Backup

Owner tasks for the restic backup to pCloud (ADR 0003). Recovery steps, the Recovery kit and the password file rules are in `docs/RECOVERY.md`.
For an existing installation, skip first-time setup. In the WSL shell, activate the
checkout's virtual environment and confirm `VOICE_ARCHIVE_ROOT` points to the intended Archive.
The commands below use the plain CLI. If you have a custom repository, State root or password
file, keep those settings consistent for backup, testing and pilot counts.

## First-time setup (owner runs these)

Only for a new repository. For an existing backup, use the existing password from the
[Recovery kit](RECOVERY.md). Stop on any error. Never regenerate an existing password.

```bash
sudo apt install restic rclone          # restic 0.16.4, rclone 1.60.1 tested
rclone config                           # new remote "pcloud", type pcloud, choose the EU region; browser login
mkdir -p ~/.config/voice-archive && chmod 700 ~/.config/voice-archive
# write a long random password into the file, then store it in Bitwarden at once:
( set -C; umask 077; openssl rand -base64 32 > ~/.config/voice-archive/restic-password )
export RESTIC_PASSWORD_FILE=~/.config/voice-archive/restic-password
restic -r rclone:pcloud:voice-archive-restic init
```

Check: `restic -r rclone:pcloud:voice-archive-restic snapshots` lists zero snapshots and asks for no password.

## Back up

```bash
voice-archive backup --archive "$VOICE_ARCHIVE_ROOT"
```

The command uses the repository and the password file (see Secrets on the PC in `docs/RECOVERY.md`). `--repo` and `--password-file` (or `RESTIC_REPOSITORY` and `RESTIC_PASSWORD_FILE`) change them.
It takes the Archive write lock, so it stops if an `import` runs.

Check the exit status. **NOT REMOTELY PROTECTED** means the backup failed. Nothing is deleted. Fix the cause and run it again.
A different nonzero result warns that the Snapshot was made but the backup log was not written. The Snapshot exists, but `list` and `import` do not show it. Fix the State root (`VOICE_ARCHIVE_STATE`, default `~/.local/state/voice-archive`) and run `backup` again.

The first backup to pCloud can take hours. The command shows no progress until restic ends. Do not stop it with Ctrl-C: that can leave a stale lock in the repository (see Problems in `docs/RECOVERY.md`).

## Check the backup

The owner runs this check on the PC. It uses the newest Snapshot for the exact Archive
root in the selected repository. This can differ from the last successful backup in the
local log. A failed backup can leave an incomplete Snapshot. Record the reference tested
and check the exit code. Keep all identifiers and output local.

```bash
voice-archive restore-test --archive "$VOICE_ARCHIVE_ROOT"
```

It runs `restic check`, restores the latest Snapshot of this Archive root into a temporary folder (mode 700, outside sync folders), compares each Original's SHA-256 with its file name, runs `verify` on the copy, reports Records added, changed or missing since the Snapshot, and deletes the folder. It fails if the repository has no Snapshot of this exact path.

Exit 0 means the copy is complete and verified. **RESTORE TEST FAILED** means the backup is not proven. Run it after the first backup and now and then after that.
Each exit 0 adds one line to `<State root>/restore-test.jsonl`: the time, the Archive root, the repository, the Snapshot id and time, the counts (Originals, Records, added, changed, missing) and the Name list state. A failed test adds no line. `backup` prints the last line of this Archive root and repository ("Last restore-test: …"). If the test passes but cannot write the line, it prints a warning and exits 1; fix the State root and run it again.
If it warns that Records are missing from the Archive root, run `voice-archive verify` on the live Archive.

The test downloads the whole Snapshot from pCloud. The restored copy needs as much free space as the Archive root. It goes in the system temporary folder (`/tmp`); set `TMPDIR` to use another folder outside sync folders. If the command says the folder was not deleted, delete it by hand: it holds private audio.
