"""Explicit Record rewrites: migrate, Clock check recompute. Raw values are never changed."""

from __future__ import annotations

import json
from datetime import date, datetime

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


def recompute(archive: Archive, command: str) -> list[tuple[str, dict, dict]]:
    """Recompute the time block of all schema 2 Records; write only changed ones. Caller holds the lock."""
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
