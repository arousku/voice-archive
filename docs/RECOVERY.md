# Recovery

**Status: M1 gate passed 2026-11-03** (real pCloud remote; commands also run on synthetic data, restic 0.16.4). `git clone` of the project is untested.

Goal: restore the Archive from pCloud on a new PC, using only this file and the Recovery kit.
This file is kept in a Bitwarden note, so it stays short. Setup, `backup` and `restore-test` are in `docs/BACKUP.md`.

## What protects the Archive

- restic copies the Archive root into an encrypted repository: `rclone:pcloud:voice-archive-restic` (pCloud, EU). See ADR 0003. The Snapshot holds the Archive root except `.staging/` and `.lock`.
- pCloud sees only encrypted chunks. **Without the restic password the backup is lost.**
- `backup` is manual. Changes after the "Last good backup" time are **not remotely protected**. Run `backup` soon after each `import`, `migrate`, `clock-check`, `transcribe` or `correct`.
- The VPS relay (if it ever exists) is not a backup.

## Recovery kit

Keep these in Bitwarden (optional: paper copy in a safe place). **Never** in pCloud, the repository or the Archive root.

1. The restic password.
2. The repository address: `rclone:pcloud:voice-archive-restic`.
3. The pCloud account login (2FA recovery codes included).
4. The rclone remote name (`pcloud`) and the region (EU).
5. A copy of this file. The project is in a private GitHub repository (`arousku/voice-archive`), so the GitHub login is also necessary to install it. restic alone can restore the files.

The Bitwarden master password differs from the pCloud password. Both accounts use 2FA.
If you lose the PC and the phone together, you need the Bitwarden 2FA recovery code. Keep that code outside Bitwarden (paper copy).

## Secrets on the PC

`~/.config/voice-archive/restic-password` (restic password, one line) and `~/.config/rclone/rclone.conf` (pCloud token) must be mode 600.

restic gets the password only through `RESTIC_PASSWORD_FILE`. Never put it on a command line or in shell history.
`backup` and `restore-test` stop if the password file has group or other permission bits (`chmod 600` it), or if it is inside the Archive root, a sync folder (OneDrive, pCloud) or a git repository. A symlink does not hide this.

## Shell setup for the restic commands

Run these two lines in the same shell before any `restic` block below:

```bash
export RESTIC_PASSWORD_FILE=~/.config/voice-archive/restic-password
R=rclone:pcloud:voice-archive-restic
```

If restic asks for a password, the `export` line is missing.

## Restore one file (works with restic alone)

Find the Record id with `voice-archive list`, for example `rec-89ac1358134106a2`. The 16 characters after `rec-` start the hash of the Original.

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

A Snapshot keeps the absolute path of the Archive root. The `latest:$A` form restores the Archive root's contents directly into the target, so `--include` paths start at the Archive root. Without `:$A` the files land under `~/restore-one/home/...`.
Only restore into a new folder. Never restore into the live Archive root.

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

   If `verify` reports problems, the Snapshot may be incomplete (restic exit 3). Restore an older one into a new empty folder (see Restore one file), then run `verify` again.
   The Snapshot has no `.staging/`. `import` makes it, so `init` is optional.

7. Use the restored folder as the new Archive root: `export VOICE_ARCHIVE_ROOT=~/archive-restored` (also put it in `~/.bashrc`). The old backup log is gone, so the status shows "No backup known" until the next `backup`. The new path has no Snapshot yet: run `backup` before `restore-test`.

## Problems

Do the shell setup above first.

- **"repository is already locked"** after a crash or Ctrl-C: make sure no `restic` runs, then `restic -r $R unlock`. Do not use `--remove-all` unless you know why.
- **"another process holds the archive write lock":** an `import` or other write runs. Wait until it ends, then run the command again.
- **pCloud or network unavailable:** `backup` fails with NOT REMOTELY PROTECTED. The local Archive is not harmed. Try again later. Until then, do not delete any source recordings.
- **Lost restic password with no copy:** the backup cannot be read. Nothing can fix this. Make a new repository with a new password and back up again from the local Archive.
- **"No backup known" after an update:** log lines written before M1 s1h do not name the Archive root and repository, so they do not count. Run `backup` once.
- **Damaged repository:** `restic -r $R check`. Keep the output. Run no repair command until you know what it changes.
