# Recovery kit (short copy for Bitwarden)

Full guide: docs/RECOVERY.md in the project (GitHub `arousku/voice-archive`, private). This copy is only for a new PC after a loss.
Need: restic password (in Bitwarden), pCloud login + 2FA codes, GitHub login + 2FA codes.
Without the restic password the backup is lost. Never store the password in pCloud or the Archive.

Repository: `rclone:pcloud:voice-archive-restic` (rclone remote `pcloud`, type pcloud, EU region).

## Restore everything on a new PC

1. Install Ubuntu or WSL2, then `sudo apt install restic rclone`.
2. Run `rclone config`. Make the remote `pcloud` again (type pcloud, EU region, browser login).
3. Write the password to a file. Paste it, press Enter, then Ctrl-D:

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

5. Install the project (GitHub login needed):

```bash
git clone https://github.com/arousku/voice-archive.git ~/code/voice-archive
cd ~/code/voice-archive && python3 -m venv .venv && source .venv/bin/activate && pip install -e .
```

6. Check the restored folder. `verify` must report 0 problems:

```bash
voice-archive verify --archive ~/archive-restored
voice-archive timeline --archive ~/archive-restored
```

If `verify` reports problems, the latest Snapshot may be incomplete. List Snapshots with `restic -r $R snapshots --path "$A"` and restore an older id: `restore "<id>:$A"` into a new empty folder. Repeat until `verify` is clean.

7. Use it: `export VOICE_ARCHIVE_ROOT=~/archive-restored` (also put it in `~/.bashrc`). The status shows "No backup known" until the next `backup`. Run `voice-archive backup --archive "$VOICE_ARCHIVE_ROOT"` soon.

## Restore one file

Find the Record id with `voice-archive list` (`rec-` + 16 characters of the hash).

```bash
A=<Archive root path>
restic -r $R ls --path "$A" latest | grep <16 characters>     # line ends in originals/sha256/<2 chars>/<hash>.<ext>
F=originals/sha256/<2 chars>/<hash>.<ext>                     # without "$A/" at the start
mkdir -m 700 ~/restore-one
restic -r $R restore --path "$A" "latest:$A" --target ~/restore-one --include "/$F"
sha256sum ~/restore-one/$F                                    # hash must equal the file name
```

Never restore into the live Archive root. If the file is missing or the hash differs, restore an older Snapshot id (see step 6).

## Problems

- "repository is already locked": make sure no `restic` runs, then `restic -r $R unlock`.
- restic asks for a password: the `export RESTIC_PASSWORD_FILE=...` line is missing.
- Lost restic password with no copy: the backup cannot be read. Make a new repository and back up again from the local Archive.
- pCloud unavailable: try again later. Do not delete source recordings meanwhile.
