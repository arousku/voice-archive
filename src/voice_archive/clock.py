"""Recorder clock: Kodak file names, the Finnish time-change rule and Clock checks (ADR 0001)."""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta, timezone

from .archive import Archive, ArchiveError

# Kodak VRC550 names: DDMMYYYYHHMMSS.MP3, local start time of the device clock, no zone.
KODAK_NAME_RE = re.compile(r"^(\d{2})(\d{2})(\d{4})(\d{2})(\d{2})(\d{2})\.mp3$", re.IGNORECASE)
# A name before this date means a reset clock, not a real recording.
NAME_EARLIEST = date(2020, 1, 1)
STANDARD = timedelta(hours=2)  # Finnish winter time
SUMMER = timedelta(hours=3)  # Finnish summer time
OFFSET_RE = re.compile(r"^([+-])(\d{2}):(\d{2})$")
DEVICE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
DEVICE_SCHEMA = 1

BASIS_CHECKED = "filename-start-checked-offset"
BASIS_CARRIED = "filename-start-carried-offset"
BASIS_ASSUMED = "filename-start-assumed-offset"


def parse_kodak_name(name: str) -> datetime | None:
    """Return the naive wall-clock start time in a Kodak file name, or None."""
    match = KODAK_NAME_RE.match(name)
    if not match:
        return None
    day, month, year, hour, minute, second = (int(g) for g in match.groups())
    try:
        return datetime(year, month, day, hour, minute, second)
    except ValueError:
        return None


def _last_sunday(year: int, month: int) -> date:
    last = date(year, month, 31)  # March and October both have 31 days
    return last - timedelta(days=(last.weekday() - 6) % 7)


def change_dates(year: int) -> tuple[date, date]:
    """EU summer time: last Sunday of March to last Sunday of October, at 01:00 UTC."""
    return _last_sunday(year, 3), _last_sunday(year, 10)


def helsinki_offset(wall: datetime) -> timedelta:
    """Finnish offset for a wall-clock time. The hour around a change is ambiguous; accepted."""
    spring, autumn = change_dates(wall.year)
    instant = wall - STANDARD
    start = datetime.combine(spring, datetime.min.time()) + timedelta(hours=1)
    end = datetime.combine(autumn, datetime.min.time()) + timedelta(hours=1)
    return SUMMER if start <= instant < end else STANDARD


def change_window(day: date) -> tuple[date, date]:
    """(last time change on or before `day`, first time change after `day`)."""
    changes = sorted(d for year in (day.year - 1, day.year, day.year + 1) for d in change_dates(year))
    before = max(d for d in changes if d <= day)
    after = min(d for d in changes if d > day)
    return before, after


def parse_offset(text: str) -> timedelta:
    match = OFFSET_RE.match(text)
    if not match or int(match.group(2)) > 14 or int(match.group(3)) > 59:
        raise ArchiveError(f"offset must look like +02:00, got {text!r}")
    sign = -1 if match.group(1) == "-" else 1
    return sign * timedelta(hours=int(match.group(2)), minutes=int(match.group(3)))


def check_device_name(device: str) -> str:
    if not DEVICE_RE.match(device):
        raise ArchiveError(f"device name may use letters, digits, '.', '_' and '-': {device!r}")
    return device


def device_file(archive: Archive, device: str):
    return archive.root / "devices" / f"{check_device_name(device)}.json"


def load_checks(archive: Archive) -> dict[str, list[dict]]:
    """All Clock checks by device. A missing devices folder means no checks."""
    folder = archive.root / "devices"
    result: dict[str, list[dict]] = {}
    if not folder.is_dir():
        return result
    for path in sorted(folder.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            device = check_device_name(data["device"])
            checks = data["clock_checks"]
            if data.get("schema_version") != DEVICE_SCHEMA or path.stem != device or not isinstance(checks, list):
                raise ValueError("unexpected shape")
            for check in checks:
                parse_offset(check["offset"])
                date.fromisoformat(check["checked_on"])
                if date.fromisoformat(check["valid_from"]) >= date.fromisoformat(check["valid_until"]):
                    raise ValueError("empty trust window")
        except (OSError, ValueError, KeyError, TypeError, ArchiveError) as exc:
            raise ArchiveError(f"unreadable device file {path.name}: {exc}") from None
        result[device] = checks
    return result


def new_check(device: str, offset: str, checked_on: date, valid_from: date | None, today: date) -> tuple[dict, list[str]]:
    """Build one Clock check and return it with warnings. Raises ArchiveError on bad input."""
    check_device_name(device)
    parse_offset(offset)
    warnings = []
    if checked_on > today:
        raise ArchiveError(f"--checked-on is in the future: {checked_on}")
    last_change, next_change = change_window(checked_on)
    if valid_from is None:
        valid_from = last_change
    elif valid_from > checked_on:
        raise ArchiveError("--valid-from must be on or before --checked-on")
    elif valid_from < last_change:
        warnings.append(f"the trust window crosses the time change on {last_change}; "
                        "only do this if the clock offset did not change then")
    check = {
        "checked_on": checked_on.isoformat(),
        "offset": offset,
        "valid_from": valid_from.isoformat(),
        "valid_until": next_change.isoformat(),
    }
    return check, warnings


def choose_offset(wall: datetime, checks: list[dict]) -> tuple[timedelta, str, str]:
    """Return (offset, basis, status) for a wall-clock start time of one device."""
    day = wall.date()
    inside = [c for c in checks if date.fromisoformat(c["valid_from"]) <= day < date.fromisoformat(c["valid_until"])]
    if inside:
        best = max(inside, key=lambda c: c["checked_on"])
        return parse_offset(best["offset"]), BASIS_CHECKED, "clock-checked"
    earlier = [c for c in checks if date.fromisoformat(c["valid_until"]) <= day]
    if earlier:
        best = max(earlier, key=lambda c: c["checked_on"])
        return parse_offset(best["offset"]), BASIS_CARRIED, "unverified"
    return helsinki_offset(wall), BASIS_ASSUMED, "unverified"


def with_offset(wall: datetime, offset: timedelta) -> datetime:
    return wall.replace(tzinfo=timezone(offset))
