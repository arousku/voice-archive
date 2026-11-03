"""Explicit Record migrations and time recompute. Raw values are never changed."""

from __future__ import annotations

from datetime import datetime

from . import clock
from . import records as rec
from .archive import Archive, append_change, atomic_write_bytes, dumps_json, writer_lock


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def migrate(archive: Archive, dry_run: bool = False) -> list[tuple[str, dict, dict]]:
    """Move schema 1 Records to schema 2. Return (record id, old time, new time) per Record."""
    if dry_run:
        return _migrate(archive, dry_run=True)
    with writer_lock(archive):
        return _migrate(archive, dry_run=False)


def _migrate(archive: Archive, dry_run: bool) -> list[tuple[str, dict, dict]]:
    changed = []
    checks = clock.load_checks(archive)
    for path in rec.record_files(archive):
        record = rec.load_record(path)
        if record["schema_version"] != 1:
            continue
        old_time = record["time"]
        new_time = rec.compute_time(record["sources"], checks, old_time.get("event_at"))
        changed.append((record["id"], old_time, new_time))
        if dry_run:
            continue
        append_change(archive, {"at": _now(), "command": "migrate", "record": record["id"],
                                "from_schema": 1, "to_schema": rec.RECORD_SCHEMA,
                                "old_time": old_time, "new_time": new_time})
        record["schema_version"] = rec.RECORD_SCHEMA
        record["time"] = new_time
        atomic_write_bytes(path, dumps_json(record))
    return changed


def recompute(archive: Archive, command: str, devices: set[str] | None = None) -> list[tuple[str, dict, dict]]:
    """Recompute the time block of schema 2 Records. Caller holds the writer lock."""
    changed = []
    checks = clock.load_checks(archive)
    for path in rec.record_files(archive):
        record = rec.load_record(path)
        if record["schema_version"] != rec.RECORD_SCHEMA:
            continue
        if devices is not None and not devices & {s["device"] for s in record["sources"]}:
            continue
        old_time = record["time"]
        new_time = rec.compute_time(record["sources"], checks, old_time.get("event_at"))
        if new_time == old_time:
            continue
        changed.append((record["id"], old_time, new_time))
        append_change(archive, {"at": _now(), "command": command, "record": record["id"],
                                "old_time": old_time, "new_time": new_time})
        record["time"] = new_time
        atomic_write_bytes(path, dumps_json(record))
    return changed
