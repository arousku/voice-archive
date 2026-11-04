"""Corrections and `show` (ADR 0004).

A Correction holds the owner's full replacement text and names the version it is based on.
It never changes a Transcription or an older Correction. Only `show_text` returns text;
`add_correction` returns ids and counts, and the change log never holds text.
"""

from __future__ import annotations

import os
import shlex
import subprocess
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import backup_log, migrate
from . import records as rec
from .archive import Archive, ArchiveError, append_change, atomic_write_bytes, dumps_json, writer_lock


@dataclass
class Outcome:
    record_id: str
    status: str  # added | unchanged | error
    detail: str = ""
    correction_id: str = ""


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def current_version(record: dict) -> dict | None:
    """The newest Correction, else the newest Transcription, else None. Lists are append-only."""
    if record["corrections"]:
        return record["corrections"][-1]
    if record["transcriptions"]:
        return record["transcriptions"][-1]
    return None


def newer_transcriptions(record: dict) -> int:
    """How many Transcriptions came after the newest Correction (they do not replace it).

    Timestamps have one-second resolution, so a tie counts as newer unless the Transcription
    is the one the Correction chain started from.
    """
    if not record["corrections"]:
        return 0
    by_id = {c["id"]: c for c in record["corrections"]}
    last = record["corrections"][-1]
    root = last["based_on"]
    while root in by_id:
        root = by_id[root]["based_on"]
    cutoff = datetime.fromisoformat(last["created_at"])
    return sum(1 for t in record["transcriptions"]
               if t["id"] != root and datetime.fromisoformat(t["created_at"]) >= cutoff)


def _clean(text: str) -> str:
    return text.strip()


def _load(archive: Archive, rec_id: str) -> tuple[Path, dict]:
    path = rec.find_record_path(archive, rec_id)
    if path is None:
        raise ArchiveError(f"no such Record: {rec_id}")
    try:
        return path, rec.load_record(path)
    except rec.RecordError as exc:
        raise ArchiveError(str(exc)) from None


def prepare(archive: Archive, rec_id: str) -> tuple[str, str]:
    """(id, text) of the version the owner will edit. Raises when there is nothing to correct."""
    migrate.require_current_schema(archive, "correct")
    _, record = _load(archive, rec_id)
    version = current_version(record)
    if version is None:
        raise ArchiveError(f"{rec_id} has no Transcription to correct yet; run transcribe first")
    return version["id"], version["text"]


def add_correction(archive: Archive, rec_id: str, based_on: str, shown_text: str, new_text: str,
                   note: str = "") -> Outcome:
    """Append a Correction based on `based_on`, the version the owner saw.

    Empty or unchanged text adds nothing. The Record is read again under the lock.
    """
    migrate.require_current_schema(archive, "correct")
    text = _clean(new_text)
    if not text:
        return Outcome(rec_id, "unchanged", "empty text; nothing added")
    if text == _clean(shown_text):
        return Outcome(rec_id, "unchanged", "text not changed; nothing added")
    with writer_lock(archive):
        path, record = _load(archive, rec_id)
        known = {e["id"] for e in record["transcriptions"] + record["corrections"]}
        if based_on not in known:
            raise ArchiveError(f"{based_on} is not a version of {rec_id}")
        entry = {"id": "co-" + uuid.uuid4().hex[:12], "created_at": _now(), "based_on": based_on,
                 "text": text, "note": note}
        record["corrections"].append(entry)
        rec.validate_record(record)
        append_change(archive, {"at": entry["created_at"], "command": "correct", "record": rec_id,
                                "correction": entry["id"], "based_on": based_on, "chars": len(text)})
        atomic_write_bytes(path, dumps_json(record))
    return Outcome(rec_id, "added", "", entry["id"])


def edit_in_editor(initial: str, editor: str | None = None) -> str:
    """Open `initial` in $VISUAL/$EDITOR on a mode-600 file in <State root>/tmp/. Delete the file afterwards."""
    command = editor or os.environ.get("VISUAL") or os.environ.get("EDITOR")
    if not command:
        raise ArchiveError("set $EDITOR (or $VISUAL), or use --from-file")
    folder = backup_log.state_root() / "tmp"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = folder / f"correct-{uuid.uuid4().hex}.txt"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(initial + "\n")
        try:
            result = subprocess.run([*shlex.split(command), str(path)])
        except OSError as exc:
            raise ArchiveError(f"cannot start the editor: {exc}") from None
        if result.returncode != 0:
            raise ArchiveError(f"the editor exited with status {result.returncode}; nothing added")
        return path.read_text(encoding="utf-8")
    finally:
        path.unlink(missing_ok=True)


def show_text(archive: Archive, rec_id: str, all_versions: bool = False) -> list[str]:
    """Lines for `show`. This is the only place that returns transcript text. Changes nothing."""
    _, record = _load(archive, rec_id)
    processing = record["processing"]
    lines = [f"{rec_id}  transcription: {processing.get('transcription', 'unknown')}"]
    if record["schema_version"] != rec.RECORD_SCHEMA:
        lines.append(f"record schema {record['schema_version']}: run migrate to see Transcriptions")
        return lines
    error = processing.get("transcription_error")
    if error:
        lines.append(f"last failure {error['at']} ({error['model']}): {error['message']}")
    current = current_version(record)
    if current is None:
        lines.append("no Transcription yet")
        return lines
    kind = "Correction" if record["corrections"] else "Transcription (machine caption)"
    lines.append(f"current: {kind} {current['id']}")
    lines.append(current["text"] if current["text"] else "(empty text)")
    newer = newer_transcriptions(record)
    if newer:
        lines.append(f"note: {newer} Transcription(s) are newer than the newest Correction; "
                     "they do not replace it")
    versions = [f"{t['id']} Transcription {t['model']} {t['created_at']}" for t in record["transcriptions"]]
    versions += [f"{c['id']} Correction on {c['based_on']} {c['created_at']}" for c in record["corrections"]]
    lines.append("versions: " + "; ".join(versions))
    if all_versions:
        for entry in record["transcriptions"] + record["corrections"]:
            label = "Transcription (machine caption)" if entry["id"].startswith("tr-") else "Correction"
            lines += ["", f"--- {entry['id']}  {label}  {entry['created_at']}", entry["text"]]
            if entry.get("note"):
                lines.append(f"note: {entry['note']}")
    return lines
