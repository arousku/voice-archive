"""Record sidecars: build, validate, find, load."""

from __future__ import annotations

import json
import re
import wave
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePosixPath

from .archive import SCHEMA_VERSION, Archive

ID_RE = re.compile(r"^rec-[0-9a-f]{16}$")
SHA_RE = re.compile(r"^[0-9a-f]{64}$")
OCCURRENCE_FIELDS = (
    "device",
    "source_filename",
    "source_relative_path",
    "file_mtime_raw",
    "size_bytes",
    "imported_at",
)
EARLIEST_PLAUSIBLE = datetime(2000, 1, 1, tzinfo=UTC)


class RecordError(Exception):
    """A sidecar is missing fields, has wrong types, or is not valid JSON."""


def record_id(sha256: str) -> str:
    return "rec-" + sha256[:16]


def mtime_iso(mtime: float) -> str | None:
    try:
        return datetime.fromtimestamp(mtime, tz=UTC).isoformat(timespec="microseconds")
    except (OverflowError, OSError, ValueError):
        return None


def time_block(file_mtime_raw: str | None, imported_at: datetime) -> dict:
    """Honest time provenance. The device clock is never trusted (AGENTS.md)."""
    block = {
        "file_mtime_raw": file_mtime_raw,
        "recorded_at_candidate": None,
        "recorded_at_status": "unknown",
        "recorded_at_basis": "no-file-mtime",
        "event_at": None,
    }
    if file_mtime_raw is None:
        return block
    mtime = datetime.fromisoformat(file_mtime_raw)
    if EARLIEST_PLAUSIBLE <= mtime <= imported_at + timedelta(days=1):
        block.update(
            recorded_at_candidate=file_mtime_raw,
            recorded_at_status="unverified",
            recorded_at_basis="file-mtime-unverified-device-clock",
        )
    else:
        block["recorded_at_basis"] = "file-mtime-implausible"
    return block


def wav_duration(path: Path) -> float | None:
    """Duration for WAV files only. Other formats stay unknown in M0."""
    try:
        with wave.open(str(path), "rb") as handle:
            return round(handle.getnframes() / handle.getframerate(), 3)
    except (wave.Error, EOFError, OSError, ZeroDivisionError):
        return None


def new_record(sha256: str, relative_path: str, size: int, duration: float | None,
               occurrence: dict, time: dict) -> dict:
    return {
        "schema_version": SCHEMA_VERSION,
        "id": record_id(sha256),
        "partition_basis": "imported_at",
        "audio": {
            "sha256": sha256,
            "relative_path": relative_path,
            "size_bytes": size,
            "duration_seconds": duration,
        },
        "sources": [occurrence],
        "time": time,
        "transcriptions": [],
        "corrections": [],
        "derived_items": [],
        "processing": {"preservation": "local-only", "transcription": "pending"},
    }


def validate_record(rec: object) -> dict:
    """Raise RecordError unless `rec` has the M0 shape. Returns it unchanged."""
    if not isinstance(rec, dict):
        raise RecordError("record is not a JSON object")
    if rec.get("schema_version") != SCHEMA_VERSION:
        raise RecordError(f"unsupported schema_version: {rec.get('schema_version')!r}")
    audio = rec.get("audio")
    if not isinstance(audio, dict):
        raise RecordError("missing audio block")
    sha = audio.get("sha256")
    if not isinstance(sha, str) or not SHA_RE.match(sha):
        raise RecordError("audio.sha256 is not 64 lowercase hex")
    if rec.get("id") != record_id(sha):
        raise RecordError("id does not match audio.sha256")
    rel = audio.get("relative_path")
    if not isinstance(rel, str) or PurePosixPath(rel).is_absolute() or ".." in PurePosixPath(rel).parts:
        raise RecordError("audio.relative_path must be relative and stay inside the archive")
    if not isinstance(audio.get("size_bytes"), int) or audio["size_bytes"] <= 0:
        raise RecordError("audio.size_bytes must be a positive integer")
    sources = rec.get("sources")
    if not isinstance(sources, list) or not sources:
        raise RecordError("sources must be a non-empty list")
    for occ in sources:
        if not isinstance(occ, dict) or any(f not in occ for f in OCCURRENCE_FIELDS):
            raise RecordError("an import occurrence is missing required fields")
    if not isinstance(rec.get("time"), dict) or not isinstance(rec.get("processing"), dict):
        raise RecordError("missing time or processing block")
    return rec


def load_record(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RecordError(f"cannot read {path.name}: {exc}") from None
    try:
        return validate_record(data)
    except RecordError as exc:
        raise RecordError(f"{path.name}: {exc}") from None


def record_files(archive: Archive) -> list[Path]:
    return sorted(archive.records.glob("*/*/rec-*.json"))


def find_record_path(archive: Archive, rec_id: str) -> Path | None:
    matches = sorted(archive.records.glob(f"*/*/{rec_id}.json"))
    return matches[0] if matches else None


def record_path_for(archive: Archive, rec_id: str, imported_at: datetime) -> Path:
    return archive.records / f"{imported_at:%Y}" / f"{imported_at:%m}" / f"{rec_id}.json"
