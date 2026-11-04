# Recovery kit (short copy for Bitwarden)

GENERATED from docs/RECOVERY.md by scripts/make_recovery_kit.py. Do not edit; edit RECOVERY.md.
Full guide: docs/RECOVERY.md in the project (GitHub `arousku/voice-archive`, private).
Need: restic password (in Bitwarden), pCloud login + 2FA codes, GitHub login + 2FA codes.
Repository: `rclone:pcloud:voice-archive-restic` (rclone remote `pcloud`, EU region).
Without the restic password the backup is lost.

## Shell setup for the restic commands

Each block below that runs `restic` directly needs these two lines in the same shell first:

```bash
export RESTIC_PASSWORD_FILE=~/.config/voice-archive/restic-password
R=rclone:pcloud:voice-archive-restic
```

If restic asks for a password, the `export` line is missing.

## Restore one file (works with restic alone)

Find the Record id with `voice-archive list`, for example `rec-89ac1358134106a2`. The 16 characters after `rec-` start the hash of the Original.
Do the shell setup above first.

```bash
restic -r $R snapshots                      # the Paths column shows the Archive root path, e.g. /home/arttu/voice-archive
A=<Archive root path from the Paths column>
restic -r $R ls --path "$A" latest | grep <16 characters after rec->
# one line ends in originals/sha256/<2 characters>/<full hash>.<extension>
F=originals/sha256/<2 characters>/<full hash>.<extension>     # that line without "$A/" at the start
mkdir -m 700 ~/restore-one
restic -r $R restore --path "$A" "latest:$A" --target ~/restore-one --include "/$F"
sha256sum ~/restore-one/$F                  # the hash must equal the file name
```

A Snapshot keeps the full absolute path of the Archive root. `restore latest` without `:$A` puts the files under `~/restore-one/home/...`. The `latest:$A` form restores the Archive root's contents directly into the target, and `--include` paths then start at the Archive root.
Only `restore` into a new folder. Never restore into the live Archive root.

The `--path "$A"` option makes `latest` mean the newest Snapshot of this Archive root path. Use it when the repository holds several paths, for example after a move to a new PC.
`latest` can be a bad Snapshot. restic exit 3 (incomplete backup) still saves a Snapshot, and `backup` reports it as a failure. Do this if the file is missing or `sha256sum` differs:

```bash
restic -r $R snapshots --path "$A"          # pick an older Snapshot id
restic -r $R restore "<id>:$A" --target ~/restore-one --include "/$F"
```

Repeat with the next older id until the hash equals the file name.

## Restore everything on a new PC

1. Install Ubuntu or WSL2, then `sudo apt install restic rclone`.
2. Get the Recovery kit from Bitwarden. Run `rclone config` and make the remote `pcloud` again (EU region).
3. Write the restic password to the password file. Paste the password, press Enter, then press Ctrl-D:

   ```bash
   mkdir -p ~/.config/voice-archive && chmod 700 ~/.config/voice-archive
   ( umask 077; cat > ~/.config/voice-archive/restic-password )
   export RESTIC_PASSWORD_FILE=~/.config/voice-archive/restic-password
   R=rclone:pcloud:voice-archive-restic
   ```

4. Restore into a new empty folder outside OneDrive and pCloud folders:

   ```bash
   restic -r $R snapshots                   # read the Archive root path in the Paths column
   A=<Archive root path from the Paths column>
   mkdir -m 700 ~/archive-restored
   restic -r $R restore --path "$A" "latest:$A" --target ~/archive-restored
   ```

5. Install this project (GitHub login necessary):

   ```bash
   git clone https://github.com/arousku/voice-archive.git ~/code/voice-archive
   cd ~/code/voice-archive && python3 -m venv .venv && source .venv/bin/activate && pip install -e .
   ```

6. Prepare and check the restored folder:

   ```bash
   voice-archive init --archive ~/archive-restored      # "already initialized"; harmless
   voice-archive verify --archive ~/archive-restored    # must report 0 problems
   voice-archive timeline --archive ~/archive-restored  # rebuilds the Timeline
   ```

   If `verify` reports problems, the Snapshot may be incomplete (restic exit 3). Restore an older Snapshot into a new empty folder: `restic -r $R snapshots --path "$A"`, then `restore "<id>:$A"`. Run `verify` again.
   The Snapshot does not hold `.staging/`. `import` makes it when needed, so `init` is optional.

7. Use the restored folder as the new Archive root: `export VOICE_ARCHIVE_ROOT=~/archive-restored` (also put it in `~/.bashrc`). The old PC's State root (backup log) is gone: the status shows "No backup known" until the next `backup`. This is correct. The new path also has no Snapshot yet, so run `backup` before `restore-test`.

## Problems

Do the shell setup above first.

- **"repository is already locked"** after a crash or Ctrl-C: make sure no `restic` runs, then `restic -r $R unlock`. Do not use `--remove-all` unless you know why.
- **"another process holds the archive write lock":** an `import` or other write runs. Wait until it ends, then run the command again.
- **pCloud or network unavailable:** `backup` fails with NOT REMOTELY PROTECTED. The local Archive is not harmed. Try again later. Until then, do not delete any source recordings.
- **Lost restic password with no copy:** the backup cannot be read. Nothing can fix this. Make a new repository with a new password and back up again from the local Archive.
- **Lost backup log:** harmless. The status shows "No backup known" until the next good backup.
- **"No backup known" after an update:** log lines written before M1 s1h do not name the Archive root and repository, so they do not count. Run `backup` once.
- **Damaged repository:** `restic -r $R check`. Keep the output. Do not run a repair command until you know what it changes.
- **No `forget` or `prune`** runs in M1. The repository only grows (ADR 0002, ADR 0003).
