"""Content-addressed store for originals: hash, copy to staging, verify, promote."""

from __future__ import annotations

import contextlib
import hashlib
import os
import uuid
from pathlib import Path

from .archive import Archive, ArchiveError, fsync_dir

CHUNK = 1024 * 1024


def hash_file(path: Path) -> tuple[str, int]:
    """Return (sha256 hex, size in bytes). Reads the file once, read-only."""
    digest = hashlib.sha256()
    size = 0
    with open(path, "rb") as handle:
        while chunk := handle.read(CHUNK):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def original_dir(archive: Archive, sha256: str) -> Path:
    return archive.originals / sha256[:2]


def find_original(archive: Archive, sha256: str) -> Path | None:
    """Find a stored original by hash, whatever its extension."""
    folder = original_dir(archive, sha256)
    if not folder.is_dir():
        return None
    matches = sorted(folder.glob(f"{sha256}.*"))
    return matches[0] if matches else None


def clean_staging(archive: Archive) -> int:
    """Remove leftover staging files from an interrupted run. They are never trusted."""
    removed = 0
    # A restored Archive has no .staging/ (the Snapshot excludes it). It is derived, so make it here.
    archive.staging.mkdir(exist_ok=True)
    for leftover in archive.staging.iterdir():
        if leftover.is_file():
            leftover.unlink()
            removed += 1
    return removed


def store_original(archive: Archive, source: Path, sha256: str, size: int, ext: str) -> tuple[Path, bool]:
    """Copy `source` into the store. Return (final path, newly_stored).

    The copy is hashed while it is written. A mismatch with the expected hash
    means the source changed during the copy, so nothing is promoted.
    """
    existing = find_original(archive, sha256)
    if existing is not None:
        stored_hash, stored_size = hash_file(existing)
        if stored_hash != sha256 or stored_size != size:
            raise ArchiveError(f"stored original is corrupt, not overwriting: {existing}")
        return existing, False

    final = original_dir(archive, sha256) / f"{sha256}{ext}"
    staged = archive.staging / f"{uuid.uuid4().hex}.part"
    digest = hashlib.sha256()
    copied = 0
    try:
        with open(source, "rb") as src, open(staged, "wb") as dst:
            while chunk := src.read(CHUNK):
                digest.update(chunk)
                copied += len(chunk)
                dst.write(chunk)
            dst.flush()
            os.fsync(dst.fileno())
        if digest.hexdigest() != sha256 or copied != size:
            raise ArchiveError(f"source changed while copying, skipped: {source.name}")
        final.parent.mkdir(parents=True, exist_ok=True)
        os.replace(staged, final)
        fsync_dir(final.parent)
    except BaseException:
        with contextlib.suppress(FileNotFoundError):
            staged.unlink()
        raise
    verified_hash, verified_size = hash_file(final)
    if verified_hash != sha256 or verified_size != size:
        # Our own fresh copy, never the source: remove it so no bad original stays trusted.
        final.unlink()
        raise ArchiveError(f"verification failed after promote, copy removed: {final.name}")
    return final, True
