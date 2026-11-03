# Recovery

**Status: DRAFT (M1 s1e-prep).** Sections marked PENDING need `backup` and `restore-test` (slices s1c, s1d). The gate is not met until one file is restored from the real remote and its hash matches.

Goal: restore the Archive from pCloud on a new PC, using only this file and the Recovery kit. No developer memory needed.

## What protects the Archive

- The Archive root (Originals and Records) is copied by restic into an encrypted repository: `rclone:pcloud:voice-archive-restic` (pCloud, EU). See ADR 0003.
- pCloud sees only encrypted chunks. **Without the restic password the backup is lost.**
- `backup` is manual. Records imported after the "Last good backup" time are **not remotely protected**. Run `backup` soon after each `import`.
- The VPS relay (if it ever exists) is not a backup.

## Recovery kit

Keep these in Bitwarden (optional: paper copy in a safe place). **Never** in pCloud, the repository or the Archive root.

1. The restic password.
2. The repository address: `rclone:pcloud:voice-archive-restic`.
3. The pCloud account login (2FA recovery codes included).
4. The rclone remote name (`pcloud`) and the region (EU).
5. This file, or the repository URL where it lives.

The Bitwarden master password differs from the pCloud password. Both accounts use 2FA.

## Secrets on the PC

| File | Content | Mode |
|---|---|---|
| `~/.config/voice-archive/restic-password` | restic password, one line | 600 |
| `~/.config/rclone/rclone.conf` | pCloud token | 600 |

restic gets the password only through `RESTIC_PASSWORD_FILE`. Never put it on a command line or in shell history.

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
Open point: the exact rclone prompts for the EU region. Check them against rclone's pcloud docs when you run `rclone config`.

## Back up (PENDING: s1c)

```bash
voice-archive backup --archive "$VOICE_ARCHIVE_ROOT"
```

On any failure the command prints **NOT REMOTELY PROTECTED** and exits non-zero. Nothing is deleted. Fix the cause and run it again.

## Check the backup

```bash
voice-archive restore-test --archive "$VOICE_ARCHIVE_ROOT"
```

It runs `restic check`, restores the latest snapshot into a temporary folder (mode 700, outside sync folders), compares each Original's SHA-256 with its file name, runs `verify` on the restored copy, reports Records added or changed since the snapshot, and deletes the folder. Exit 0 means all of that passed. **RESTORE TEST FAILED** means the backup is not proven. Run it after the first backup and now and then after that.

The restored copy needs as much free space as the Archive root. It goes in the system temporary folder (`/tmp`); set `TMPDIR` to use another folder outside sync folders. If the command says the folder was not deleted, delete it by hand: it holds private audio.

## Restore one file (works today with restic alone)

```bash
export RESTIC_PASSWORD_FILE=~/.config/voice-archive/restic-password
R=rclone:pcloud:voice-archive-restic
restic -r $R snapshots                      # the Paths column shows the Archive root path, e.g. /home/arttu/voice-archive
A=<Archive root path from the Paths column>
restic -r $R ls latest | grep <first characters of the hash>
mkdir -m 700 ~/restore-one
restic -r $R restore "latest:$A" --target ~/restore-one --include '/originals/sha256/ab/<full hash>.mp3'
sha256sum ~/restore-one/originals/sha256/ab/<full hash>.mp3     # the hash must equal the file name
```

A snapshot keeps the full absolute path of the Archive root. `restore latest` without `:$A` puts the files under `~/restore-one/home/...`. The `latest:$A` form restores the Archive root's contents directly into the target, and `--include` paths then start at the Archive root. Tested with restic 0.16.4.
Only `restore` into a new folder. Never restore into the live Archive root.

## Restore everything on a new PC

1. Install Ubuntu or WSL2, then `sudo apt install restic rclone`.
2. Get the Recovery kit from Bitwarden. Run `rclone config` and make the remote `pcloud` again (EU region).
3. Write the restic password to `~/.config/voice-archive/restic-password`, mode 600.
4. Restore into a new empty folder outside OneDrive and pCloud folders:

   ```bash
   mkdir -m 700 ~/archive-restored
   restic -r rclone:pcloud:voice-archive-restic snapshots       # read the Archive root path (A) in the Paths column
   restic -r rclone:pcloud:voice-archive-restic restore "latest:$A" --target ~/archive-restored
   ```

5. Install this project, then run `voice-archive verify --archive ~/archive-restored`. It must report 0 problems.
6. Run `voice-archive timeline --archive ~/archive-restored` to rebuild the Timeline.
7. Use the restored folder as the new Archive root. The old PC's State root (backup log) is gone: the status shows "No backup known" until the next `backup`. This is correct.

## Problems

- **"repository is already locked"** after a crash: make sure no `restic` runs, then `restic -r $R unlock`. Do not use `--remove-all` unless you know why.
- **pCloud or network unavailable:** `backup` fails with NOT REMOTELY PROTECTED. The local Archive is not harmed. Try again later. Until then, do not delete any source recordings.
- **Lost restic password with no copy:** the backup cannot be read. Nothing can fix this. Make a new repository with a new password and back up again from the local Archive.
- **Lost backup log:** harmless. The status shows "No backup known" until the next good backup.
- **Damaged repository:** `restic -r $R check`. Report the output before any repair command.
- **No `forget` or `prune`** runs in M1. The repository only grows (ADR 0002, ADR 0003).
