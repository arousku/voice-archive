"""Archive layout, location safety checks, single-writer lock and atomic writes."""

from __future__ import annotations

import contextlib
import json
import os
import time
import uuid
from pathlib import Path
from typing import Callable

ARCHIVE_SCHEMA = 1
MARKER = "archive.json"
LOCK = ".lock"
STAGING = ".staging"
SYNC_FOLDER_HINTS = ("onedrive", "pcloud")


class ArchiveError(Exception):
    """A problem the user must fix. The message is shown as is."""


class IdCollisionError(ArchiveError):
    """Two different audio contents share a record id. Stops the whole import."""


def check_location(root: Path, label: str = "archive root") -> Path:
    """Refuse a folder inside a git repository or a sync folder (D-01)."""
    root = root.expanduser().resolve()
    for part in root.parts:
        if any(hint in part.lower() for hint in SYNC_FOLDER_HINTS):
            raise ArchiveError(f"{label} is inside a sync folder ({part!r}): {root}")
    for folder in (root, *root.parents):
        if (folder / ".git").exists():
            raise ArchiveError(f"{label} is inside a git repository ({folder}): {root}")
    return root


def atomic_write_bytes(path: Path, data: bytes) -> None:
    """Write via a temporary file in the same folder, fsync, then rename."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".tmp-{uuid.uuid4().hex}")
    try:
        with open(tmp, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(FileNotFoundError):
            tmp.unlink()
        raise
    fsync_dir(path.parent)


def fsync_dir(folder: Path) -> None:
    """Flush a folder entry to disk where the OS allows it (not on Windows)."""
    if os.name == "nt":
        return
    fd = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def dumps_json(data: dict) -> bytes:
    return (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def write_json(path: Path, data: dict) -> None:
    atomic_write_bytes(path, dumps_json(data))


def append_change(archive: "Archive", entry: dict) -> None:
    """Append one line to the change log before a derived Record value is rewritten."""
    log = archive.root / "history" / "changes.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n"
    with open(log, "a", encoding="utf-8") as handle:
        handle.write(line)
        handle.flush()
        os.fsync(handle.fileno())


class Archive:
    def __init__(self, root: Path):
        self.root = root

    @property
    def originals(self) -> Path:
        return self.root / "originals" / "sha256"

    @property
    def records(self) -> Path:
        return self.root / "records"

    @property
    def staging(self) -> Path:
        return self.root / STAGING


def init_archive(root: Path) -> tuple[Archive, bool]:
    """Create the archive layout. Return (archive, created). Safe to repeat."""
    root = check_location(root)
    marker = root / MARKER
    created = not marker.exists()
    root.mkdir(parents=True, exist_ok=True)
    archive = Archive(root)
    for folder in (archive.originals, archive.records, archive.staging):
        folder.mkdir(parents=True, exist_ok=True)
    if created:
        write_json(marker, {"schema_version": ARCHIVE_SCHEMA, "kind": "voice-archive"})
    else:
        open_archive(root)
    return archive, created


def open_archive(root: Path) -> Archive:
    root = check_location(root)
    marker = root / MARKER
    try:
        info = json.loads(marker.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ArchiveError(f"not an archive (run `init` first): {root}") from None
    except (OSError, ValueError) as exc:
        raise ArchiveError(f"unreadable archive marker {marker}: {exc}") from None
    if not isinstance(info, dict) or info.get("schema_version") != ARCHIVE_SCHEMA:
        raise ArchiveError(f"unsupported archive schema in {marker}")
    return Archive(root)


@contextlib.contextmanager
def writer_lock(archive: Archive):
    """Hold the single-writer lock. The OS drops it if the process dies."""
    handle = open(archive.root / LOCK, "a+b")
    try:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        raise ArchiveError("another process holds the archive write lock") from None
    try:
        yield
    finally:
        handle.close()


def lock_with_wait(archive: Archive, wait: float, sleep: Callable[[float], None],
                   notice: Callable[[str], None]):
    """Return an entered writer_lock context, retrying for `wait` seconds while another process holds it.

    The caller must call `__exit__(None, None, None)` on the result.
    """
    deadline = time.monotonic() + wait
    told = False
    while True:
        lock = writer_lock(archive)
        try:
            lock.__enter__()
            return lock
        except ArchiveError:
            if time.monotonic() >= deadline:
                raise
            if not told:
                notice("waiting for the archive lock (import or backup is running)")
                told = True
            sleep(1.0)
