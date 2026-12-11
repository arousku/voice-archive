"""`va local`: keep a Record on the local model for Items (ADR 0006 Q1). Changes only processing flags, never text."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from . import migrate
from . import records as rec
from .archive import Archive, ArchiveError, append_change, atomic_write_bytes, dumps_json, writer_lock


@dataclass
class Outcome:
    record_id: str
    status: str  # set | cleared | unchanged
    detail: str = ""


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def set_local(archive: Archive, ids: list[str], off: bool = False) -> list[Outcome]:
    """Set (or with off=True clear) processing.items_local on each Record.

    All Records are read and checked before any write. A `retry_cloud` Record that becomes `local` is `done`:
    a local Record never keeps the retry flag, nor the Todo-pass retry mark.
    """
    with writer_lock(archive):
        migrate.require_current_schema(archive, "local")
        loaded = []
        for rec_id in dict.fromkeys(ids):
            path = rec.find_record_path(archive, rec_id)
            if path is None:
                raise ArchiveError(f"no such Record: {rec_id}")
            try:
                loaded.append((path, rec.load_record(path)))
            except rec.RecordError as exc:
                raise ArchiveError(str(exc)) from None
        outcomes = []
        for path, record in loaded:
            processing = record["processing"]
            if off:
                if not processing.pop("items_local", False):
                    outcomes.append(Outcome(record["id"], "unchanged", "was not local"))
                    continue
                status = "cleared"
            else:
                if processing.get("items_local"):
                    outcomes.append(Outcome(record["id"], "unchanged", "already local"))
                    continue
                processing["items_local"] = True
                if processing["items"] == "retry_cloud":
                    processing["items"] = "done"
                processing.pop("todo_pass", None)  # a local Record gets no Todo pass (ADR 0008 H6)
                status = "set"
            rec.validate_record(record)
            append_change(archive, {"at": _now(), "command": "local", "record": record["id"],
                                    "items_local": not off, "items": processing["items"]})
            atomic_write_bytes(path, dumps_json(record))
            outcomes.append(Outcome(record["id"], status))
        return outcomes
