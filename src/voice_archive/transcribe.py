"""Add machine-caption Transcriptions to Records (ADR 0004).

ASR runs without the archive lock. Each Record write takes the lock, reads the
Record again, appends, and writes atomically, so `import` and `backup` can run
between Records. Nothing here prints or logs transcript text.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

from . import asr, migrate, store
from . import records as rec
from .archive import Archive, ArchiveError, append_change, atomic_write_bytes, dumps_json, writer_lock

LOCK_WAIT_SECONDS = 1800.0  # a backup can hold the lock for a long time; ASR work is too costly to drop


@dataclass
class Outcome:
    record_id: str
    status: str  # done | failed | error | skipped
    detail: str = ""
    elapsed_seconds: float | None = None
    segments: int | None = None


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def select_pending(archive: Archive, retry_failed: bool = False, limit: int | None = None) -> list[str]:
    """Record ids in `pending` (and `failed` with retry_failed) state. Never a `done` Record."""
    wanted = ("pending", "failed") if retry_failed else ("pending",)
    ids = []
    for path in rec.record_files(archive):
        try:
            record = rec.load_record(path)
        except rec.RecordError:
            ids.append(path.stem)  # reported as an error per Record, so the run cannot look clean
            continue
        if record["processing"].get("transcription") in wanted:
            ids.append(record["id"])
    return ids[:limit] if limit is not None else ids


def select_all(archive: Archive) -> list[str]:
    return [path.stem for path in rec.record_files(archive)]


def _lock_with_wait(archive: Archive, wait: float, sleep: Callable[[float], None], notice: Callable[[str], None]):
    """Return an entered writer_lock context, retrying while another process holds it."""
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


def _entry(backend: asr.Backend, segments: list[asr.Segment], audio_sha256: str, elapsed: float) -> dict:
    entry = {
        "id": "tr-" + uuid.uuid4().hex[:12],
        "created_at": _now(),
        "engine": backend.engine,
        "engine_version": backend.engine_version,
        "model": backend.model,
        "model_sha256": backend.model_sha256,
        "device": backend.device,
        "compute_type": backend.compute_type,
        "settings": dict(backend.settings),
        "audio_sha256": audio_sha256,
        "elapsed_seconds": round(elapsed, 3),
        "text": " ".join(s.text.strip() for s in segments if s.text.strip()),
        "segments": [{"start": s.start, "end": s.end, "text": s.text,
                      "avg_logprob": s.avg_logprob, "no_speech_prob": s.no_speech_prob} for s in segments],
    }
    # The language the engine used for the clip (settings.language may say "auto"). Absent when the engine
    # reported none; old entries have no `language` either. No schema change (ADR 0004 amendment 2026-11-16).
    language = getattr(backend, "last_language", (None, None))[0]
    if language:
        entry["language"] = language
    return entry


def transcribe_records(archive: Archive, backend: asr.Backend, ids: list[str], again: bool,
                       notice: Callable[[str], None] = print, lock_wait: float = LOCK_WAIT_SECONDS,
                       sleep: Callable[[float], None] = time.sleep) -> list[Outcome]:
    """Transcribe the Records in `ids`. With again=False a `done` Record is never touched.

    KeyboardInterrupt propagates; the Record being worked on is left as it was.
    """
    migrate.require_current_schema(archive, "transcribe")
    outcomes = []
    for rec_id in ids:
        try:
            outcome = _one(archive, backend, rec_id, again, notice, lock_wait, sleep)
        except OSError as exc:  # atomic writes: the Record file is old or new, never half
            outcome = Outcome(rec_id, "error", f"write failed: {exc}")
        outcomes.append(outcome)
        notice(_line(outcome))
    return outcomes


def _line(o: Outcome) -> str:
    """Counts and timings only. Never transcript text."""
    parts = [o.record_id, o.status]
    if o.elapsed_seconds is not None:
        parts.append(f"{o.elapsed_seconds:.1f}s")
    if o.segments is not None:
        parts.append(f"{o.segments} segment(s)")
    if o.detail:
        parts.append(f"({o.detail})")
    return "  ".join(parts)


def _one(archive, backend, rec_id, again, notice, lock_wait, sleep) -> Outcome:
    path = rec.find_record_path(archive, rec_id)
    if path is None:
        return Outcome(rec_id, "error", "no such Record")
    try:
        record = rec.load_record(path)
    except rec.RecordError as exc:
        return Outcome(rec_id, "error", str(exc))
    if not again and record["processing"].get("transcription") == "done":
        return Outcome(rec_id, "skipped", "already done")
    audio = record["audio"]
    original = archive.root / audio["relative_path"]
    try:
        sha, size = store.hash_file(original)
    except OSError:
        return Outcome(rec_id, "error", "Original missing or unreadable; left as it was")
    if sha != audio["sha256"] or size != audio["size_bytes"]:
        return Outcome(rec_id, "error", "Original does not match its hash; left as it was. Run verify")

    started = time.monotonic()
    try:
        segments = backend.transcribe(original)
    except Exception as exc:  # any backend failure; KeyboardInterrupt is not caught
        elapsed = time.monotonic() - started
        return _write_failure(archive, path, rec_id, backend, exc, elapsed, notice, lock_wait, sleep)
    elapsed = time.monotonic() - started
    entry = _entry(backend, segments, sha, elapsed)

    try:
        lock = _lock_with_wait(archive, lock_wait, sleep, notice)
    except ArchiveError as exc:
        return Outcome(rec_id, "error", f"{exc}; result dropped, Record left as it was")
    try:
        current = rec.load_record(path)  # read again: a Correction or import may have changed it
        if not again and current["processing"].get("transcription") == "done":
            return Outcome(rec_id, "skipped", "done by another run meanwhile")
        current["transcriptions"].append(entry)
        current["processing"]["transcription"] = "done"
        current["processing"].pop("transcription_error", None)
        rec.validate_record(current)
        append_change(archive, {"at": entry["created_at"], "command": "transcribe", "record": rec_id,
                                "transcription": entry["id"], "model": entry["model"],
                                "segments": len(entry["segments"])})
        atomic_write_bytes(path, dumps_json(current))
    except rec.RecordError as exc:
        return Outcome(rec_id, "error", f"{exc}; result dropped")
    finally:
        lock.__exit__(None, None, None)
    return Outcome(rec_id, "done", "", entry["elapsed_seconds"], len(entry["segments"]))


def _write_failure(archive, path, rec_id, backend, exc, elapsed, notice, lock_wait, sleep) -> Outcome:
    """Set `failed` on a Record with no Transcription. A `done` Record stays `done` (re-run failed)."""
    message = f"{type(exc).__name__}: {exc}"[:500]
    try:
        lock = _lock_with_wait(archive, lock_wait, sleep, notice)
    except ArchiveError as lock_exc:
        return Outcome(rec_id, "error", f"ASR failed and {lock_exc}; Record left as it was")
    try:
        current = rec.load_record(path)
        if current["transcriptions"]:
            return Outcome(rec_id, "failed", f"{message}; older Transcription kept, state stays done",
                           round(elapsed, 3))
        at = _now()
        current["processing"]["transcription"] = "failed"
        current["processing"]["transcription_error"] = {"at": at, "message": message, "model": backend.model}
        rec.validate_record(current)
        append_change(archive, {"at": at, "command": "transcribe", "record": rec_id, "failed": True,
                                "model": backend.model})
        atomic_write_bytes(path, dumps_json(current))
    except rec.RecordError as rec_exc:
        return Outcome(rec_id, "error", f"{rec_exc}; failure not recorded")
    finally:
        lock.__exit__(None, None, None)
    return Outcome(rec_id, "failed", message, round(elapsed, 3))
