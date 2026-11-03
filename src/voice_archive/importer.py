"""Copy-only import of audio files from a user-selected folder."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import clock, store
from . import records as rec
from .archive import Archive, ArchiveError, IdCollisionError, atomic_write_bytes, dumps_json, writer_lock

SUPPORTED_EXTENSIONS = (".wav", ".mp3", ".m4a")  # .wma only after a real sample proves it


@dataclass
class ItemResult:
    path: str  # relative to the import folder
    status: str  # imported | occurrence-added | already-imported | skipped | error
    detail: str = ""
    record_id: str = ""


def scan(folder: Path, recursive: bool) -> list[tuple[Path, str]]:
    """List regular files as (path, posix relative path). Symlinks are kept for reporting."""
    found: list[tuple[Path, str]] = []
    if recursive:
        for current, dirs, files in os.walk(folder, followlinks=False):
            dirs.sort()
            for name in sorted(files):
                path = Path(current) / name
                found.append((path, path.relative_to(folder).as_posix()))
    else:
        for path in sorted(folder.iterdir()):
            if not path.is_dir() or path.is_symlink():
                found.append((path, path.name))
    return found


def _classify(path: Path) -> str | None:
    """Return a skip reason, or None when the file may be imported."""
    if path.is_symlink():
        return "symbolic link, not followed"
    if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        return "unsupported extension"
    if path.stat().st_size == 0:
        return "zero-byte file"
    return None


def _same_occurrence(a: dict, b: dict) -> bool:
    keys = ("source_relative_path", "size_bytes", "file_mtime_raw")
    return all(a[k] == b[k] for k in keys)


def _import_one(archive: Archive, path: Path, relative: str, device: str,
                imported_at: datetime, dry_run: bool, checks: dict) -> ItemResult:
    st = path.stat()
    sha, size = store.hash_file(path)
    rec_id = rec.record_id(sha)
    occurrence = {
        "device": device,
        "source_filename": path.name,
        "source_relative_path": relative,
        "file_mtime_raw": rec.mtime_iso(st.st_mtime),
        "size_bytes": size,
        "imported_at": imported_at.isoformat(timespec="seconds"),
    }
    existing_path = rec.find_record_path(archive, rec_id)
    if existing_path is not None:
        record = rec.load_record(existing_path)
        if record["audio"]["sha256"] != sha:
            raise IdCollisionError(f"record id collision for {rec_id}: refusing to continue")
        if any(_same_occurrence(occurrence, old) for old in record["sources"]):
            return ItemResult(relative, "already-imported", record_id=rec_id)
        if record["schema_version"] != rec.RECORD_SCHEMA:
            raise ArchiveError(f"{rec_id} uses record schema {record['schema_version']}: run `voice-archive migrate` first")
        if dry_run:
            return ItemResult(relative, "occurrence-added", "dry run", rec_id)
        store.store_original(archive, path, sha, size, path.suffix.lower())
        record["sources"].append(occurrence)
        record["time"] = rec.compute_time(record["sources"], checks, record["time"].get("event_at"))
        atomic_write_bytes(existing_path, dumps_json(record))
        return ItemResult(relative, "occurrence-added", record_id=rec_id)

    if dry_run:
        return ItemResult(relative, "imported", "dry run", rec_id)
    final, _ = store.store_original(archive, path, sha, size, path.suffix.lower())
    record = rec.new_record(
        sha,
        final.relative_to(archive.root).as_posix(),
        size,
        rec.wav_duration(final),
        occurrence,
        rec.compute_time([occurrence], checks),
    )
    atomic_write_bytes(rec.record_path_for(archive, rec_id, imported_at), dumps_json(record))
    return ItemResult(relative, "imported", record_id=rec_id)


def import_folder(archive: Archive, folder: Path, device: str = "unknown", dry_run: bool = False,
                  recursive: bool = False, now: datetime | None = None) -> list[ItemResult]:
    if not folder.is_dir():
        raise ArchiveError(f"import folder not found: {folder}")
    results: list[ItemResult] = []

    def run() -> None:
        # Time and Clock checks are taken inside the lock, so a backup cannot fall between them and the writes.
        imported_at = now or datetime.now().astimezone()
        checks = clock.load_checks(archive)
        for path, relative in scan(folder, recursive):
            reason = _classify(path)
            if reason:
                results.append(ItemResult(relative, "skipped", reason))
                continue
            try:
                results.append(_import_one(archive, path, relative, device, imported_at, dry_run, checks))
            except IdCollisionError:
                raise
            except (ArchiveError, rec.RecordError, OSError) as exc:
                results.append(ItemResult(relative, "error", str(exc)))

    if dry_run:
        run()
    else:
        with writer_lock(archive):
            store.clean_staging(archive)
            run()
    return results
