"""Corrections and `show` (ADR 0004).

A Correction holds the owner's full replacement text and names the version it is based on.
It never changes a Transcription or an older Correction. Only `show_text` returns text;
`add_correction` returns ids and counts, and the change log never holds text.
"""

from __future__ import annotations

import os
import shlex
import signal
import subprocess
import sys
import time
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import backup_log, items, migrate
from . import records as rec
from .archive import Archive, ArchiveError, append_change, atomic_write_bytes, dumps_json, lock_with_wait

LOCK_WAIT_SECONDS = 60.0  # the owner's text is waiting; a backup can still hold the lock longer, then a rescue file keeps it
EDITOR_QUICK_SECONDS = 2.0  # an editor that returns sooner than this with the text unchanged probably did not wait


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
    """How many Transcriptions were added after the one the Correction chain is based on.

    They do not replace a Correction. The list is append-only, so its order says which came later;
    timestamps (one-second resolution) and the time of the Correction do not matter. A Transcription
    that arrives while the owner edits is counted, because the Correction is based on the older one.
    """
    if not record["corrections"]:
        return 0
    root = chain_root(record)
    ids = [t["id"] for t in record["transcriptions"]]
    return len(ids) - ids.index(root) - 1


def chain_root(record: dict) -> str:
    """The id of the Transcription that the newest Correction's chain starts from. Needs a Correction."""
    by_id = {c["id"]: c for c in record["corrections"]}
    root = record["corrections"][-1]["based_on"]
    while root in by_id:
        root = by_id[root]["based_on"]
    return root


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


def _notice(message: str) -> None:
    print(message, file=sys.stderr)


def add_correction(archive: Archive, rec_id: str, based_on: str, shown_text: str, new_text: str,
                   note: str = "", lock_wait: float | None = None, sleep=time.sleep,
                   notice=_notice) -> Outcome:
    """Append a Correction based on `based_on`, the version the owner saw.

    Empty or unchanged text adds nothing. The Record is read again under the lock. The call waits up to
    `lock_wait` seconds for the lock, then raises ArchiveError; the caller must keep the text (rescue_copy).
    """
    migrate.require_current_schema(archive, "correct")
    text = _clean(new_text)
    if not text:
        return Outcome(rec_id, "unchanged", "empty text; nothing added")
    if text == _clean(shown_text):
        return Outcome(rec_id, "unchanged", "text not changed; nothing added")
    lock = lock_with_wait(archive, LOCK_WAIT_SECONDS if lock_wait is None else lock_wait, sleep, notice)
    try:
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
    finally:
        lock.__exit__(None, None, None)
    return Outcome(rec_id, "added", "", entry["id"])


def edit_folder() -> Path:
    """<State root>/tmp, mode 700. mkdir's mode is masked by umask and ignored for an old folder, so chmod."""
    folder = backup_log.state_root() / "tmp"
    folder.mkdir(parents=True, exist_ok=True)
    os.chmod(folder, 0o700)
    return folder


def old_edit_files() -> list[Path]:
    """Files an earlier `correct` left behind (a closed terminal, or a rescue copy). They may hold transcript text."""
    folder = backup_log.state_root() / "tmp"
    return sorted(folder.glob("correct-*.txt")) if folder.is_dir() else []


def rescue_copy(text: str) -> Path:
    """Save the owner's text to a new mode-600 file, so a failed write does not lose it."""
    path = edit_folder() / f"correct-rescue-{uuid.uuid4().hex}.txt"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


def _hangup_as_exit(signum, frame):
    raise SystemExit(128 + signum)


def edit_in_editor(initial: str, editor: str | None = None, notice=_notice) -> str:
    """Open `initial` in $VISUAL/$EDITOR on a mode-600 file in <State root>/tmp/. Delete the file afterwards.

    A hangup (closed terminal) or SIGTERM ends the run through SystemExit, so the file is still deleted.
    """
    command = editor or os.environ.get("VISUAL") or os.environ.get("EDITOR")
    if not command:
        raise ArchiveError("set $EDITOR (or $VISUAL), or use --from-file")
    folder = edit_folder()
    path = folder / f"correct-{uuid.uuid4().hex}.txt"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    previous = {}
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(initial + "\n")
        for name in ("SIGHUP", "SIGTERM"):
            number = getattr(signal, name, None)
            if number is not None:
                try:
                    previous[number] = signal.signal(number, _hangup_as_exit)
                except ValueError:  # not the main thread
                    pass
        started = time.monotonic()
        try:
            result = subprocess.run([*shlex.split(command), str(path)])
        except OSError as exc:
            raise ArchiveError(f"cannot start the editor: {exc}") from None
        if result.returncode != 0:
            raise ArchiveError(f"the editor exited with status {result.returncode}; nothing added")
        text = path.read_text(encoding="utf-8")
        elapsed = time.monotonic() - started
        if _clean(text) == _clean(initial) and elapsed < EDITOR_QUICK_SECONDS:
            notice(f"the editor returned after {elapsed:.1f} s and the text is unchanged. If your editor "
                   'opens a window and exits at once, make it wait, for example EDITOR="code --wait".')
        return text
    finally:
        for number, handler in previous.items():
            signal.signal(number, handler)
        path.unlink(missing_ok=True)


def show_text(archive: Archive, rec_id: str, all_versions: bool = False) -> list[str]:
    """Lines for `show`. This is the only place that returns transcript text. Changes nothing."""
    _, record = _load(archive, rec_id)
    processing = record["processing"]
    lines = [f"{rec_id}  transcription: {processing.get('transcription', 'unknown')}"]
    if record["schema_version"] != rec.RECORD_SCHEMA:
        lines.append(f"record schema {record['schema_version']}: run migrate to see Transcriptions")
        return lines
    if processing.get("items_local"):
        lines.append("local: yes")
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
        lines.append(f"note: {newer} Transcription(s) are newer than the one the Corrections are based on; "
                     "they do not replace the Correction")
    versions = [f"{t['id']} Transcription {t['model']} {t['created_at']}" for t in record["transcriptions"]]
    versions += [f"{c['id']} Correction on {c['based_on']} {c['created_at']}" for c in record["corrections"]]
    lines.append("versions: " + "; ".join(versions))
    lines += items.show_lines(archive, record)
    if all_versions:
        for entry in record["transcriptions"] + record["corrections"]:
            label = "Transcription (machine caption)" if entry["id"].startswith("tr-") else "Correction"
            lines += ["", f"--- {entry['id']}  {label}  {entry['created_at']}", entry["text"]]
            if entry.get("note"):
                lines.append(f"note: {entry['note']}")
    return lines
