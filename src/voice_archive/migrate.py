"""Explicit Record rewrites: migrate, Clock check recompute. Raw values are never changed."""

from __future__ import annotations

import json
from datetime import date, datetime

from . import clock
from . import records as rec
from .archive import Archive, ArchiveError, append_change, atomic_write_bytes, dumps_json, writer_lock


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def migrate(archive: Archive, dry_run: bool = False) -> list[tuple[str, int, dict, dict]]:
    """Move schema 1, 2 and 3 Records to schema 4.

    Return (record id, old schema, old time, new time) per Record. Only 1 -> 2 recomputes the time block;
    2 -> 3 drops the unused processing.preservation (ADR 0004). 3 -> 4 sets processing.items = pending
    (ADR 0006) and stops when a Record already has derived_items. Every Record is checked before any write.
    """
    if dry_run:
        return [plan[:4] for plan in _plan(archive)]
    with writer_lock(archive):
        plans = _plan(archive)
        for rec_id, old_schema, old_time, _new_time, path, record, removed in plans:
            append_change(archive, {"at": _now(), "command": "migrate", "record": rec_id,
                                    "from_schema": old_schema, "to_schema": rec.RECORD_SCHEMA,
                                    "old_time": old_time, "new_time": record["time"], "removed": removed})
            atomic_write_bytes(path, dumps_json(record))
        return [plan[:4] for plan in plans]


def _plan(archive: Archive) -> list[tuple]:
    plans = []
    checks = clock.load_checks(archive)
    for path in rec.record_files(archive):
        record = rec.load_record(path)
        old_schema = record["schema_version"]
        if old_schema == rec.RECORD_SCHEMA:
            continue
        old_time = record["time"]
        if old_schema == 1:
            record["time"] = rec.compute_time(record["sources"], checks, old_time.get("event_at"))
        processing = record["processing"]
        if old_schema < 3 and (processing.get("transcription") != "pending" or record.get("transcriptions")
                               or record.get("corrections")):
            raise ArchiveError(f"{record['id']}: schema {old_schema} Record already has transcription data; "
                               "migrate does not know its format. Nothing was changed.")
        if record.get("derived_items"):
            raise ArchiveError(f"{record['id']}: schema {old_schema} Record already has derived_items; "
                               "migrate does not know their format. Nothing was changed.")
        removed = {}
        if "preservation" in processing:
            removed["processing.preservation"] = processing.pop("preservation")
        processing["items"] = "pending"
        record.setdefault("derived_items", [])
        record["schema_version"] = rec.RECORD_SCHEMA
        rec.validate_record(record)
        plans.append((record["id"], old_schema, old_time, record["time"], path, record, removed))
    return plans


def require_current_schema(archive: Archive, command: str) -> None:
    """Refuse a write that would skip old-schema Records and still report success."""
    for path in rec.record_files(archive):
        try:
            record = rec.load_record(path)
        except rec.RecordError:
            continue  # verify reports it; the command handles it per Record
        if record["schema_version"] != rec.RECORD_SCHEMA:
            raise ArchiveError(f"{record['id']} uses record schema {record['schema_version']}: "
                               f"run `voice-archive migrate` before {command}")


def recompute(archive: Archive, command: str) -> list[tuple[str, dict, dict]]:
    """Recompute the time block of all current-schema Records; write only changed ones. Caller holds the lock."""
    changed = []
    checks = clock.load_checks(archive)
    for path in rec.record_files(archive):
        record = rec.load_record(path)
        if record["schema_version"] != rec.RECORD_SCHEMA:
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


def add_clock_check(archive: Archive, device: str, offset: str, checked_on: date,
                    valid_from: date | None = None, today: date | None = None):
    """Store a Clock check in devices/<device>.json and recompute the Records it affects.

    Return (check, warnings, changed Records).
    """
    check, warnings = clock.new_check(device, offset, checked_on, valid_from, today or date.today())
    with writer_lock(archive):
        require_current_schema(archive, "clock-check")
        clock.load_checks(archive)  # refuse to add to an unreadable device file
        path = clock.device_file(archive, device)
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
        else:
            data = {"schema_version": clock.DEVICE_SCHEMA, "device": device, "clock_checks": []}
        data["clock_checks"].append(dict(check, added_at=_now()))
        append_change(archive, {"at": _now(), "command": "clock-check", "device": device, "check": check})
        atomic_write_bytes(path, dumps_json(data))
        changed = recompute(archive, "clock-check")
    return check, warnings, changed


def time_notes(archive: Archive) -> list[str]:
    """Warn when recordings rely on a carried offset after a time change (ADR 0001)."""
    carried: dict[str, int] = {}
    for path in rec.record_files(archive):
        try:
            record = rec.load_record(path)
        except rec.RecordError:
            continue  # verify reports it
        if record["time"].get("recorded_at_basis") == clock.BASIS_CARRIED:
            device = record["sources"][0]["device"]
            carried[device] = carried.get(device, 0) + 1
    return [f"{count} recording(s) from {device} are after its last Clock check window; the clock may be "
            f"one hour off since a time change. Check the clock and run `voice-archive clock-check`."
            for device, count in sorted(carried.items())]
