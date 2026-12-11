"""Record sidecars: build, validate, find, load."""

from __future__ import annotations

import json
import re
import wave
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePosixPath

from . import clock
from .archive import Archive

RECORD_SCHEMA = 4
READABLE_SCHEMAS = (1, 2, 3, 4)  # 1 to 3 are read only; `migrate` moves them to 4
TRANSCRIPTION_STATES = ("pending", "done", "failed")
ITEMS_STATES = ("pending", "done", "retry_cloud")
TRANSCRIPTION_ERROR_FIELDS = ("at", "message", "model")
TRANSCRIPTION_FIELDS = ("id", "created_at", "engine", "engine_version", "model", "model_sha256", "device",
                        "compute_type", "settings", "audio_sha256", "elapsed_seconds", "text", "segments")
CORRECTION_FIELDS = ("id", "created_at", "based_on", "text", "note")
SEGMENT_FIELDS = ("start", "end", "text", "avg_logprob", "no_speech_prob")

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


def _plausible_mtime(file_mtime_raw: str | None, imported_at: datetime) -> bool:
    if file_mtime_raw is None:
        return False
    return EARLIEST_PLAUSIBLE <= datetime.fromisoformat(file_mtime_raw) <= imported_at + timedelta(days=1)


def compute_time(sources: list[dict], checks: dict[str, list[dict]], event_at: str | None = None) -> dict:
    """Derive the time block from raw occurrence values and Clock checks (ADR 0001).

    Recorded time is the start in a Kodak file name. The file mtime is only End time.
    The earliest occurrence with a usable name wins; other differing names are a conflict.
    """
    starts: list[tuple[dict, datetime, str, str]] = []
    implausible = False
    for occ in sources:
        wall = clock.parse_kodak_name(occ["source_filename"])
        if wall is None:
            continue
        offset, basis, status = clock.choose_offset(wall, checks.get(occ["device"], []))
        start = clock.with_offset(wall, offset)
        imported_at = datetime.fromisoformat(occ["imported_at"])
        if wall.date() < clock.NAME_EARLIEST or start > imported_at + timedelta(days=1):
            implausible = True
            continue
        starts.append((occ, start, basis, status))
    chosen = starts[0][0] if starts else sources[0]
    imported_at = datetime.fromisoformat(chosen["imported_at"])
    mtime = chosen["file_mtime_raw"]
    block = {
        "file_mtime_raw": mtime,
        "recorded_at_candidate": None,
        "recorded_at_status": "unknown",
        "recorded_at_basis": "filename-start-implausible" if implausible else "no-start-in-filename",
        "recorded_at_conflict": False,
        "recorded_at_conflict_values": [],
        "end_at_candidate": mtime if _plausible_mtime(mtime, imported_at) else None,
        "event_at": event_at,
    }
    if starts:
        _, start, basis, status = starts[0]
        walls = sorted({s[1].replace(tzinfo=None).isoformat() for s in starts})
        block.update(
            recorded_at_candidate=start.isoformat(),
            recorded_at_status=status,
            recorded_at_basis=basis,
            recorded_at_conflict=len(walls) > 1,
            recorded_at_conflict_values=walls if len(walls) > 1 else [],
        )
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
        "schema_version": RECORD_SCHEMA,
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
        "processing": {"transcription": "pending", "items": "pending"},
    }


def validate_record(rec: object) -> dict:
    """Raise RecordError unless `rec` has a readable shape. Returns it unchanged."""
    if not isinstance(rec, dict):
        raise RecordError("record is not a JSON object")
    if rec.get("schema_version") not in READABLE_SCHEMAS:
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
    if rec["schema_version"] == 3:
        _validate_v3(rec)
    elif rec["schema_version"] == 4:
        _validate_v4(rec)
    return rec


def _validate_v3(rec: dict) -> None:
    """Schema 3 adds transcription states (ADR 0004). Entry fields are checked by the code that writes them."""
    processing = rec["processing"]
    if "preservation" in processing:
        raise RecordError("schema 3 has no processing.preservation")
    state = processing.get("transcription")
    if state not in TRANSCRIPTION_STATES:
        raise RecordError(f"processing.transcription must be one of {', '.join(TRANSCRIPTION_STATES)}")
    if state == "failed":
        error = processing.get("transcription_error")
        if not isinstance(error, dict) or any(f not in error for f in TRANSCRIPTION_ERROR_FIELDS):
            raise RecordError("a failed transcription needs transcription_error with at, message, model")
    for name in ("transcriptions", "corrections"):
        entries = rec.get(name)
        if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
            raise RecordError(f"{name} must be a list of objects")
    for entry in rec["transcriptions"]:
        if any(f not in entry for f in TRANSCRIPTION_FIELDS):
            raise RecordError("a Transcription is missing required fields")
        if entry["audio_sha256"] != rec["audio"]["sha256"]:
            raise RecordError("a Transcription names a different audio hash")
        if not isinstance(entry["text"], str) or not isinstance(entry["segments"], list) or any(
                not isinstance(s, dict) or any(f not in s for f in SEGMENT_FIELDS) for s in entry["segments"]):
            raise RecordError("a Transcription has a bad text or segments field")
    ids = {e.get("id") for e in rec["transcriptions"]}
    for entry in rec["corrections"]:
        if any(f not in entry for f in CORRECTION_FIELDS):
            raise RecordError("a Correction is missing required fields")
        if not isinstance(entry["text"], str) or not isinstance(entry["note"], str):
            raise RecordError("a Correction has a bad text or note field")
        if entry["based_on"] not in ids:
            raise RecordError("a Correction is based on a version that does not come before it")
        ids.add(entry["id"])
    if rec["transcriptions"] and processing.get("transcription") == "pending":
        raise RecordError("a Record with a Transcription cannot be pending")


def _validate_v4(rec: dict) -> None:
    """Schema 4 adds the Items state (ADR 0006). Item and items_run fields are checked by the code that writes them."""
    _validate_v3(rec)
    processing = rec["processing"]
    state = processing.get("items")
    if state not in ITEMS_STATES:
        raise RecordError(f"processing.items must be one of {', '.join(ITEMS_STATES)}")
    local = processing.get("items_local")
    if "items_local" in processing and local is not True:
        raise RecordError("processing.items_local must be true or absent")
    items_run = rec.get("items_run")
    if state == "pending":
        if items_run is not None:
            raise RecordError("items_run exists only when processing.items is done or retry_cloud")
    elif not isinstance(items_run, dict):
        raise RecordError(f"processing.items {state} needs an items_run object")
    if state == "retry_cloud" and (items_run.get("where") != "local" or local):
        raise RecordError("retry_cloud needs items_run.where local and no items_local")
    # The Todo-pass retry mark (ADR 0008 Q10): optional, no schema bump (as ADR 0007 A1).
    if "todo_pass" in processing and (processing["todo_pass"] != "retry" or state == "pending" or local):
        raise RecordError("processing.todo_pass must be retry or absent, with Items done or retry_cloud and no "
                          "items_local")
    items = rec.get("derived_items")
    if not isinstance(items, list) or not all(isinstance(e, dict) for e in items):
        raise RecordError("derived_items must be a list of objects")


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
    if not ID_RE.match(rec_id):  # the id is part of a glob pattern: `rec-*` must not match a Record
        return None
    matches = sorted(archive.records.glob(f"*/*/{rec_id}.json"))
    return matches[0] if matches else None


def record_path_for(archive: Archive, rec_id: str, imported_at: datetime) -> Path:
    return archive.records / f"{imported_at:%Y}" / f"{imported_at:%m}" / f"{rec_id}.json"
