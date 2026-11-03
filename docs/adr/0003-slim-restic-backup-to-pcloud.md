# Slim restic backup to pCloud

Off-site backup uses restic with its rclone backend (`-r rclone:pcloud:voice-archive-restic`) to the owner's pCloud account (EU, paid Basic). The simpler option was to encrypt each new Original with `age` and copy the files into the pCloud Drive folder on Windows. We rejected it: it has no snapshots, so a damaged Record bundle overwrites the good copy; it has no remote integrity check; it must track uploads itself; and writing from WSL into the pCloud Drive virtual disk is untested. restic gives snapshots, deduplication and `restic check` without project code for them. The project code stays slim: `backup`, `restore-test` and a local backup log. We dropped a preflight command, per-Record preservation status and automatic backup after `import`.

## Consequences

- restic encrypts every repository, so pCloud sees only encrypted chunks. Losing the restic password loses the backup.
- The recovery kit (restic password, remote name, restore steps, pCloud account) lives in the owner's existing Bitwarden, which is end-to-end encrypted and separate from pCloud, optionally also on paper. Never in pCloud, the repository or the Archive root. The Bitwarden master password differs from the pCloud password; both accounts use 2FA.
- Secrets on the PC: `~/.config/voice-archive/restic-password` and `~/.config/rclone/rclone.conf`, mode 600. restic gets the password only through `RESTIC_PASSWORD_FILE`.
- Tools come from Ubuntu apt (restic 0.16.4, rclone 1.60.1). Each backup log line records the versions.
- A snapshot holds the Archive root without `.staging/` and `.lock`. The Timeline, the State root and secrets are not in it.
- Status is "Last good backup" from a log in the State root. Originals are only added, so Records imported after that time are not remotely protected. A lost log shows "No backup known".
- `backup` takes the archive lock and does not run automatically. `backup` and `restore-test` keep the M0 sync-folder check, on the Archive root and on the restore folder.
- No `forget`/`prune` until audio removal exists (ADR 0002).
- The `processing.preservation` field in Records is unused. It goes at the next schema change.
