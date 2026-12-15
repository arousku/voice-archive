"""Display the Event time of a Todo from its checked Span and the Record's times."""

from datetime import date, datetime, time, timedelta, timezone

from .clock import STANDARD, SUMMER, change_window
from .scoring_dates import calendar_window, spoken_window, window_relation


PASSED = " (window passed before import)"
MAY_HAVE_PASSED = " (window may have passed before import)"


def _aware(value: str | None) -> datetime | None:
    try:
        stamp = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    return stamp if stamp.utcoffset() is not None else None


def trusted_recorded_time(times: dict) -> datetime | None:
    """Return a clock-checked Recorded time with an offset and no conflict."""
    if times.get("recorded_at_status") == "clock-checked" and times.get("recorded_at_conflict") is False:
        return _aware(times.get("recorded_at_candidate"))
    return None


def _day(window: tuple, start: datetime | None) -> date | None:
    kind, *parts = window
    if kind == "date":
        day, month, year = parts
        return date(year, month, day)
    if start is None:
        return None
    if kind == "relative_day":
        return start.date() + timedelta(days=parts[0])
    # A bare weekday on that same weekday could mean today or next week.
    days = (parts[1] - 1 - start.weekday()) % 7
    return start.date() + timedelta(days=days) if days else None


def _import_marker(day: date, phrase: str, start: datetime, imported: datetime) -> str:
    """The late-import marker of a window that ends on or before `day`, or "" when it is still open."""
    # The checked offset applies to the recorder's clock. Do not extrapolate it
    # across a time change to put a deadline on an exact instant.
    try:
        cutoff = day if window_relation(phrase) == "before" else day + timedelta(days=1)
        first, last = change_window(start.date())
        midnight = datetime.combine(cutoff, time.min)
        if first < cutoff < last:
            return PASSED if imported >= midnight.replace(tzinfo=start.tzinfo) else ""
        # The offset at the cutoff is the winter or the summer one, so the doubt is one hour.
        if imported >= midnight.replace(tzinfo=timezone(STANDARD)):  # the later of the two instants
            return PASSED
        if imported >= midnight.replace(tzinfo=timezone(SUMMER)):
            return MAY_HAVE_PASSED
    except (ValueError, OverflowError):
        pass
    return ""


def event_time_line(item: dict, record: dict) -> str | None:
    """Use current Clock check status each time the Item is shown."""
    phrase = item.get("due")
    if (item["type"] != "todo" or item["unsure"] or item.get("decision") == "dismissed"
            or not phrase or phrase != spoken_window(item["span"])):
        return None
    line = f'  Event time (as said): "{phrase}"'
    window = calendar_window(phrase)
    if window is None:
        return line + " (no exact day)"
    start = trusted_recorded_time(record["time"])
    try:
        day = _day(window, start)
    except (ValueError, OverflowError):
        day = None
    if day is None:
        reason = "Recorded time untrusted" if start is None and window[0] != "date" else "ambiguous day"
        return line + f" ({reason})"
    if window[0] != "date":
        line += f" ({day.isoformat()}, computed from Recorded time)"
    imported = _aware(record["sources"][0]["imported_at"])
    if start and imported:
        line += _import_marker(day, phrase, start, imported)
    return line
