"""Off-site backup with restic and its rclone backend (ADR 0003).

A good backup is only restic exit 0 with a snapshot id in its --json summary.
Every other result is a failure. This module never deletes anything.
"""

from __future__ import annotations

import json
import os
import stat
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from . import archive as arch
from . import backup_log

DEFAULT_REPO = "rclone:pcloud:voice-archive-restic"
NOT_PROTECTED = "NOT REMOTELY PROTECTED"
# restic must get the password only through RESTIC_PASSWORD_FILE, and the repository only through -r.
DROPPED_ENV = ("RESTIC_PASSWORD", "RESTIC_PASSWORD_COMMAND", "RESTIC_REPOSITORY", "RESTIC_REPOSITORY_FILE")
STDERR_TAIL = 10


def configured_repo() -> str:
    """The repository that `backup` and `restore-test` use by default, and that the status line checks."""
    return os.environ.get("RESTIC_REPOSITORY") or DEFAULT_REPO


def default_password_file() -> Path:
    env = os.environ.get("RESTIC_PASSWORD_FILE")
    return Path(env) if env else Path.home() / ".config" / "voice-archive" / "restic-password"


@dataclass
class RunResult:
    returncode: int
    stdout: str
    stderr: str


Runner = Callable[[list[str], dict[str, str]], RunResult]


def subprocess_runner(argv: list[str], env: dict[str, str]) -> RunResult:
    """Run a tool and capture its output. A missing tool gives exit 127, not a traceback."""
    try:
        done = subprocess.run(argv, env=env, capture_output=True, text=True, check=False)
    except OSError as exc:
        return RunResult(127, "", f"cannot run {argv[0]}: {exc}")
    return RunResult(done.returncode, done.stdout, done.stderr)


def default_runner() -> Runner:
    """Looked up at call time, so tests can replace it."""
    return subprocess_runner


class BackupFailed(Exception):
    """restic did not make a good snapshot. The message says why."""


class LogNotWritten(Exception):
    """restic made a snapshot, but the backup log could not be written."""

    def __init__(self, snapshot_id: str, cause: OSError):
        super().__init__(f"snapshot {snapshot_id} was made, but the backup log was not written: {cause}")
        self.snapshot_id = snapshot_id


def check_password_file(path: Path, root: Path | None = None) -> Path:
    """The file must exist and only its owner may read it (mode 600 or stricter).

    ADR 0003: the key is never in a sync folder, a git repository or the Archive root.
    The real location counts, so a symlink does not hide it.
    """
    path = path.expanduser().absolute()
    try:
        info = path.stat()
    except OSError as exc:
        raise BackupFailed(f"restic password file not readable: {path} ({exc.strerror})") from None
    if not stat.S_ISREG(info.st_mode):
        raise BackupFailed(f"restic password file is not a regular file: {path}")
    if info.st_mode & 0o077:
        raise BackupFailed(f"restic password file {path} has mode {stat.S_IMODE(info.st_mode):o}; "
                           f"run: chmod 600 {path}")
    try:
        real = arch.check_location(path, "restic password file")
    except arch.ArchiveError as exc:
        raise BackupFailed(str(exc)) from None
    if root is not None and real.is_relative_to(root.expanduser().resolve()):
        raise BackupFailed(f"restic password file is inside the Archive root: {real}")
    return path


def restic_env(password_file: Path) -> dict[str, str]:
    """The current environment (rclone needs HOME and PATH) with only RESTIC_PASSWORD_FILE for the password."""
    env = {k: v for k, v in os.environ.items() if k not in DROPPED_ENV}
    env["RESTIC_PASSWORD_FILE"] = str(password_file)
    return env


def backup_argv(root: Path, repo: str) -> list[str]:
    """Excludes must be absolute paths: restic 0.16.4 ignores an anchored relative exclude."""
    return ["restic", "-r", repo, "backup", "--json",
            "--exclude", str(root / arch.STAGING), "--exclude", str(root / arch.LOCK), str(root)]


def summary_snapshot_id(stdout: str) -> str | None:
    """The snapshot id from the --json summary line, or None."""
    for line in stdout.splitlines():
        try:
            message = json.loads(line)
        except ValueError:
            continue
        if isinstance(message, dict) and message.get("message_type") == "summary":
            snapshot = message.get("snapshot_id")
            return snapshot if isinstance(snapshot, str) and snapshot else None
    return None


def tool_versions(runner: Runner, env: dict[str, str]) -> dict[str, str]:
    """'restic 0.16.4 compiled …' -> '0.16.4'. Any problem gives 'unknown'; it never fails a backup."""
    versions = {}
    for tool in ("restic", "rclone"):
        try:
            result = runner([tool, "version"], env)
            words = result.stdout.split()
            ok = result.returncode == 0 and len(words) >= 2 and words[0] == tool
            versions[tool] = words[1] if ok else "unknown"
        except Exception:  # noqa: BLE001 - the version is advice only
            versions[tool] = "unknown"
    return versions


def stderr_tail(stderr: str) -> str:
    lines = [line for line in stderr.splitlines() if line.strip()][-STDERR_TAIL:]
    return ("\n" + "\n".join(lines)) if lines else ""


def run_backup(root: Path, repo: str, password_file: Path, runner: Runner | None = None,
               now: Callable[[], datetime] | None = None) -> str:
    """Back up the Archive root. Return the snapshot id.

    Raise ArchiveError (bad location, lock held), BackupFailed or LogNotWritten.
    The log time is the time before restic starts; the lock blocks imports while restic runs.
    """
    runner = runner or default_runner()
    archive = arch.open_archive(root)
    env = restic_env(check_password_file(password_file, archive.root))
    with arch.writer_lock(archive):
        started = (now or (lambda: datetime.now(timezone.utc)))()
        result = runner(backup_argv(archive.root, repo), env)
    if result.returncode != 0:
        meaning = {1: "no snapshot", 3: "snapshot incomplete, some files not read", 127: "restic not found"}
        detail = meaning.get(result.returncode, "failed")
        raise BackupFailed(f"restic exit {result.returncode} ({detail}){stderr_tail(result.stderr)}")
    snapshot = summary_snapshot_id(result.stdout)
    if snapshot is None:
        raise BackupFailed(f"restic exit 0 but no snapshot id in its --json summary{stderr_tail(result.stderr)}")
    versions = tool_versions(runner, env)
    try:
        backup_log.record_good_backup(snapshot, started, versions, archive.root, repo)
    except OSError as exc:
        raise LogNotWritten(snapshot, exc) from None
    return snapshot
