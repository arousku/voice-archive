# Recovery

**Status: M1 gate passed 2026-11-03.** The owner ran first-time setup, `backup`, `restore-test` and a one-file restore on the real pCloud remote. Every restic and voice-archive command below was also run on synthetic data with a local repository (restic 0.16.4, clean shell). `git clone` of the project is untested.

Goal: restore the Archive from pCloud on a new PC, using only this file and the Recovery kit. No developer memory needed.

## What protects the Archive

- restic copies the Archive root into an encrypted repository: `rclone:pcloud:voice-archive-restic` (pCloud, EU). See ADR 0003. The Snapshot holds everything in the Archive root except `.staging/` and `.lock`.
- pCloud sees only encrypted chunks. **Without the restic password the backup is lost.**
- `backup` is manual. Changes after the "Last good backup" time are **not remotely protected**. Run `backup` soon after each `import`, `migrate` or `clock-check`.
- The VPS relay (if it ever exists) is not a backup.

## Recovery kit

Keep these in Bitwarden (optional: paper copy in a safe place). **Never** in pCloud, the repository or the Archive root.

1. The restic password.
2. The repository address: `rclone:pcloud:voice-archive-restic`.
3. The pCloud account login (2FA recovery codes included).
4. The rclone remote name (`pcloud`) and the region (EU).
5. A copy of `docs/RECOVERY_KIT.md`. Bitwarden notes allow 10 000 characters and this file is longer, so a script builds the kit from the restore and problem sections of this file: `python3 scripts/make_recovery_kit.py`. A test fails if the kit is stale. Paste the kit into Bitwarden again after each change. The project is in a private GitHub repository (`arousku/voice-archive`), so the GitHub login is also necessary to install it. restic alone can restore the files.

The Bitwarden master password differs from the pCloud password. Both accounts use 2FA.
If you lose the PC and the phone together, you need the Bitwarden 2FA recovery code. Keep that code outside Bitwarden, for example on the paper copy.

## Secrets on the PC

| File | Content | Mode |
|---|---|---|
| `~/.config/voice-archive/restic-password` | restic password, one line | 600 |
| `~/.config/rclone/rclone.conf` | pCloud token | 600 |

restic gets the password only through `RESTIC_PASSWORD_FILE`. Never put it on a command line or in shell history.
`backup` and `restore-test` stop if the password file has group or other permission bits. Run `chmod 600` on it.
They also stop if the password file is inside the Archive root, a sync folder (OneDrive, pCloud) or a git repository. A symlink does not hide this. Keep the file in `~/.config/voice-archive/`.

## Shell setup for the restic commands

Each block below that runs `restic` directly needs these two lines in the same shell first:

```bash
export RESTIC_PASSWORD_FILE=~/.config/voice-archive/restic-password
R=rclone:pcloud:voice-archive-restic
```

If restic asks for a password, the `export` line is missing.

## First-time setup (owner runs these)

```bash
sudo apt install restic rclone          # restic 0.16.4, rclone 1.60.1 tested
rclone config                           # new remote "pcloud", type pcloud, choose the EU region; browser login
mkdir -p ~/.config/voice-archive && chmod 700 ~/.config/voice-archive
# write a long random password into the file, then store it in Bitwarden at once:
( umask 077; openssl rand -base64 32 > ~/.config/voice-archive/restic-password )
export RESTIC_PASSWORD_FILE=~/.config/voice-archive/restic-password
restic -r rclone:pcloud:voice-archive-restic init
```

Check: `restic -r rclone:pcloud:voice-archive-restic snapshots` lists zero snapshots and asks for no password.
If the rclone prompts for the EU region differ, check them against rclone's pcloud docs.

## Back up

```bash
voice-archive backup --archive "$VOICE_ARCHIVE_ROOT"
```

The command uses the repository and the password file above. `--repo` and `--password-file` (or `RESTIC_REPOSITORY` and `RESTIC_PASSWORD_FILE`) change them.
It takes the Archive write lock, so it stops if an `import` runs.

On failure the command prints **NOT REMOTELY PROTECTED** and exits non-zero. Nothing is deleted. Fix the cause and run it again.
One failure prints a different warning: "snapshot … was made, but the backup log was not written". The Snapshot exists, but `list` and `import` do not show it. Fix the State root (`~/.local/state/voice-archive`) and run `backup` again.

The first backup to pCloud can take hours. The command shows no progress until restic ends. Do not stop it with Ctrl-C: that can leave a stale lock in the repository (see Problems).

## Check the backup

```bash
voice-archive restore-test --archive "$VOICE_ARCHIVE_ROOT"
```

It does these steps:

1. It runs `restic check`.
2. It restores the latest Snapshot of this Archive root into a temporary folder (mode 700, outside sync folders). If the repository has no Snapshot of this exact path, the test fails.
3. It compares each Original's SHA-256 with its file name.
4. It runs `verify` on the restored copy.
5. It reports Records added, changed or missing since the Snapshot.
6. It deletes the folder.

Exit 0 means steps 1 to 4 and 6 passed. **RESTORE TEST FAILED** means the backup is not proven. Run it after the first backup and now and then after that.
If it warns that Records are missing from the Archive root, run `voice-archive verify` on the live Archive.

The test downloads the whole Snapshot from pCloud. The restored copy needs as much free space as the Archive root. It goes in the system temporary folder (`/tmp`); set `TMPDIR` to use another folder outside sync folders. If the command says the folder was not deleted, delete it by hand: it holds private audio.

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
