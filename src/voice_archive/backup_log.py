"""State root and backup log. The log is advice for the owner, never a safety proof (ADR 0003)."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from . import records
from .archive import Archive, fsync_dir

LOG_NAME = "backup.jsonl"
NO_BACKUP = "No backup known"


def state_root() -> Path:
    """The folder for logs and config. It holds nothing irreplaceable."""
    env = os.environ.get("VOICE_ARCHIVE_STATE")
    return Path(env) if env else Path.home() / ".local" / "state" / "voice-archive"


def log_path() -> Path:
    return state_root() / LOG_NAME


def record_good_backup(snapshot_id: str, at: datetime, versions: dict[str, str], root: Path, repo: str) -> None:
    """Append one line. Call only after restic exited 0 and gave a snapshot id.

    The line names the Archive root and the repository, so a backup of another
    Archive or to another repository never counts for this one (M1 review F1).
    """
    if at.tzinfo is None:
        raise ValueError("backup time needs a UTC offset")
    if not snapshot_id:
        raise ValueError("a good backup needs a snapshot id")
    if not root.is_absolute():
        raise ValueError("a good backup needs the absolute Archive root")
    if not repo:
        raise ValueError("a good backup needs the repository")
    path = log_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = {"at": at.isoformat(), "snapshot_id": snapshot_id, "versions": versions,
             "root": str(root), "repo": repo}
    created = not path.exists()
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    if created:
        fsync_dir(path.parent)


def last_good_backup(root: Path, repo: str) -> datetime | None:
    """Time of the newest good backup of `root` to `repo`, or None.

    A missing or damaged log gives None. Entries without root and repo (written
    before M1 s1h) do not say what they cover, so they count as unknown.
    """
    try:
        text = log_path().read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    newest = None
    for line in text.splitlines():
        try:
            entry = json.loads(line)
            at = datetime.fromisoformat(entry["at"])
            ok = (bool(entry["snapshot_id"]) and at.tzinfo is not None
                  and entry.get("root") == str(root) and entry.get("repo") == repo)
        except (ValueError, KeyError, TypeError, AttributeError):
            continue  # one bad line must not hide the good ones
        if ok and (newest is None or at > newest):
            newest = at
    return newest


def status_line(archive: Archive, repo: str) -> str:
    """'Last good backup: …; N Records imported since' for this Archive root and repository.

    Reads Records only, no hashing.
    """
    at = last_good_backup(archive.root, repo)
    imported = []
    for path in records.record_files(archive):
        try:
            times = [datetime.fromisoformat(source["imported_at"]) for source in records.load_record(path)["sources"]]
            newest = max(times)  # a new occurrence of a known file changes the Record too
            imported.append(newest if newest.utcoffset() is not None else None)
        except (records.RecordError, KeyError, TypeError, ValueError):
            imported.append(None)  # unreadable Record or time without UTC offset: count it as not protected
    if at is None:
        return f"Last good backup: {NO_BACKUP}; {len(imported)} Records not remotely protected"
    since = sum(1 for when in imported if when is None or when > at)
    line = f"Last good backup: {at.isoformat()}; {since} Records imported since"
    if changed_since(archive, at):
        line += "; Records changed since (migrate, clock-check, transcribe or correct): run backup"
    return line


def changed_since(archive: Archive, at: datetime) -> bool:
    """True if the change log or a device file (Clock checks) is newer than the last good backup."""
    files = [archive.root / "history" / "changes.jsonl", *sorted((archive.root / "devices").glob("*.json"))]
    for path in files:
        try:
            if datetime.fromtimestamp(path.stat().st_mtime, timezone.utc) > at:
                return True
        except OSError:
            continue
    return False
