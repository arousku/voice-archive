"""The owner's decision on an Item (ADR 0007, slice R1): the queue, accept, edit, dismiss and undo.

Only the Item's `decision`, `decided_at`, `decided_by`, `type`, `other_name` and `summary` change, and `model` is
added on an edit. `decided_by` is `owner` or `agent` (amendment B1): an agent decision is never the owner's. The Span, its times and the model's unsure flag never change. Each write takes the writer lock and reads
the Record again; a decision on a Record that changed meanwhile writes nothing. The change log gets ids, the
decision and the types, never a Summary line or a Span. Nothing here prints text.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

from . import migrate
from . import records as rec
from .archive import Archive, ArchiveError, append_change, atomic_write_bytes, dumps_json, lock_with_wait
from .due import trusted_recorded_time
from .verify import items_text_current

DECISIONS = ("accepted", "edited", "dismissed")
DECIDERS = ("owner", "agent")
REVIEW_TYPES = ("memory", "todo", "memo")  # A3: `other` only stays `other`, it is never chosen
LOCK_WAIT_SECONDS = 10.0  # the page waits for the answer; a longer hold (backup) gives "busy, try again"


class ReviewError(ArchiveError):
    """A decision that was refused. Nothing was written. The message never holds text."""


@dataclass(frozen=True)
class Seen:
    """What the page showed: the run and the Item's type and Span. Item ids repeat in every run (it-1, it-2)."""

    run_at: str
    type: str
    span: str
    item: dict | None = None  # the browser has a snapshot, including the Summary line and timing
    run: dict | None = None


@dataclass(frozen=True)
class Entry:
    """One open Item in the queue. `item` is a copy of the stored Item: it holds text, for the page only."""

    record_id: str
    recorded_at: str | None
    run_at: str
    item: dict
    run: dict
    stale: bool
    recorded_at_trusted: bool

    @property
    def item_id(self) -> str:
        return self.item["id"]

    @property
    def seen(self) -> Seen:
        return Seen(self.run_at, self.item["type"], self.item["span"])


@dataclass
class Queue:
    entries: list[Entry]
    unreadable: list[str]  # Record file names that could not be read: the queue is then not the whole archive


@dataclass(frozen=True)
class Receipt:
    """What a decision wrote: enough to undo exactly this decision and no other."""

    record_id: str
    item_id: str
    run_at: str
    decision: str
    decided_at: str
    span: str
    decided_by: str
    sidecar_stamp: tuple[int, int, int, int]


def _sidecar_stamp(path: Path) -> tuple[int, int, int, int]:
    # A same-second reopen and repeat decision can give identical Item fields.
    # Record writes replace the Sidecar, and the stamp detects that replacement.
    stat = path.stat()
    return stat.st_dev, stat.st_ino, stat.st_mtime_ns, stat.st_ctime_ns


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _decision(item: dict) -> str:
    return item.get("decision", "open")


def _sort_key(recorded_at: str | None, rec_id: str) -> tuple:
    """Instants, not strings: the offsets differ (EET, EEST). No Recorded time (or an unreadable one) goes last."""
    try:
        return (0, datetime.fromisoformat(recorded_at).timestamp(), rec_id)
    except (TypeError, ValueError):
        return (1, 0.0, rec_id)


def _require_schema(archive: Archive) -> None:
    try:
        migrate.require_current_schema(archive, "review")
    except ReviewError:
        raise
    except ArchiveError as exc:
        raise ReviewError(str(exc)) from None


def queue(archive: Archive, rec_id: str | None = None) -> Queue:
    """Open Items of all Records (or of one), oldest Recorded time first; Records with none go last."""
    _require_schema(archive)
    if rec_id is not None:
        path = rec.find_record_path(archive, rec_id)
        if path is None:
            raise ReviewError(f"no such Record: {rec_id}")
        paths = [path]
    else:
        paths = rec.record_files(archive)
    found, unreadable = [], []
    for path in paths:
        try:
            record = rec.load_record(path)
        except rec.RecordError:
            unreadable.append(path.name)
            continue
        run = record.get("items_run")
        if not run:
            continue
        times = record["time"]
        recorded_at = times.get("recorded_at_candidate")
        recorded_at_trusted = trusted_recorded_time(times) is not None
        stale = not items_text_current(record, run)
        for item in record["derived_items"]:
            if _decision(item) == "open":
                found.append(Entry(record["id"], recorded_at, run["created_at"], item, run, stale,
                                   recorded_at_trusted))
    # sort() is stable, so the Items of one Record keep their stored order
    found.sort(key=lambda e: _sort_key(e.recorded_at, e.record_id))
    return Queue(found, unreadable)


def _load(archive: Archive, rec_id: str) -> tuple[Path, dict]:
    path = rec.find_record_path(archive, rec_id)
    if path is None:
        raise ReviewError(f"no such Record: {rec_id}")
    try:
        return path, rec.load_record(path)
    except rec.RecordError as exc:
        raise ReviewError(str(exc)) from None


def _find(record: dict, item_id: str) -> dict:
    for item in record["derived_items"]:
        if item.get("id") == item_id:
            return item
    raise ReviewError(f"{record['id']} has no Item {item_id} now; nothing written")


def seen_now(archive: Archive, rec_id: str, item_id: str, run_at: str) -> Seen:
    """For `va decide`: the run time the caller read in `va show`, with the Item's type and Span as stored now.

    `decide` checks the run time again under the lock. Known gap: a rerun in the same second that gives a new
    Item under the same id is caught by the page's Seen, not by this one.
    """
    item = _find(_load(archive, rec_id)[1], item_id)
    return Seen(run_at, item["type"], item["span"])


def _clean_summary(summary: str) -> str:
    line = summary.strip()
    if not line:
        raise ReviewError("an empty Summary line; nothing written")
    if "\n" in line or "\r" in line:
        raise ReviewError("a Summary line is one line; nothing written")
    return line


def _check_item(item: dict) -> None:
    """The shape this module writes. Not part of records.validate_record: that would widen `va verify`."""
    decision = _decision(item)
    if decision not in ("open", *DECISIONS):
        raise ReviewError(f"unknown decision {decision!r}")
    if (decision == "open") == ("decided_at" in item):
        raise ReviewError("decided_at belongs to a decided Item only")
    if (decision == "edited") != ("model" in item):
        raise ReviewError("model belongs to an edited Item only")
    if decision == "open" and "decided_by" in item or decision != "open" and item.get("decided_by") not in DECIDERS:
        raise ReviewError("decided_by (owner or agent) belongs to a decided Item only")


def _write(archive: Archive, path: Path, record: dict, change: dict) -> None:
    for item in record["derived_items"]:
        _check_item(item)
    rec.validate_record(record)
    append_change(archive, change)
    atomic_write_bytes(path, dumps_json(record))


def _locked(archive: Archive, lock_wait: float, sleep: Callable[[float], None], notice: Callable[[str], None]):
    try:
        return lock_with_wait(archive, lock_wait, sleep, notice)
    except ArchiveError:
        raise ReviewError("the archive is busy (import, backup or items run); nothing written, try again") from None


def decide(archive: Archive, rec_id: str, item_id: str, seen: Seen, decision: str, *, by: str,
           new_type: str | None = None, new_summary: str | None = None,
           lock_wait: float = LOCK_WAIT_SECONDS, sleep: Callable[[float], None] = time.sleep,
           notice: Callable[[str], None] = lambda message: None,
           now: Callable[[], str] = _now) -> Receipt:
    """Accept, edit or dismiss one open Item. Raises ReviewError and writes nothing when it is refused.

    An edit gives `new_type` (memory, todo or memo; `other` only when the Item is `other`) and, if the line
    changes, `new_summary` (one line; None keeps the current line). An edit that changes nothing is refused.
    """
    if decision not in DECISIONS:
        raise ReviewError(f"unknown decision {decision!r}")
    if by not in DECIDERS:
        raise ReviewError(f"by must be owner or agent, not {by!r}")
    if decision != "edited" and (new_type is not None or new_summary is not None):
        raise ReviewError("only an edit changes the type or the Summary line")
    summary = _clean_summary(new_summary) if new_summary is not None else None
    _require_schema(archive)
    lock = _locked(archive, lock_wait, sleep, notice)
    try:
        path, record = _load(archive, rec_id)
        run = record.get("items_run")
        if not run or run.get("created_at") != seen.run_at:
            raise ReviewError(f"{rec_id} has new Items since review started; nothing written")
        item = _find(record, item_id)
        if item["type"] != seen.type or item["span"] != seen.span:
            raise ReviewError(f"{rec_id} {item_id} is not the Item the page showed; nothing written")
        if _decision(item) != "open":
            raise ReviewError(f"{rec_id} {item_id} already has a decision; nothing written")
        if seen.item is not None and (item != seen.item or run != seen.run):
            raise ReviewError("The Item changed since review started. Start a new session.")
        if seen.item is not None and not items_text_current(record, run):
            raise ReviewError("The Item is Stale. Review the current text before deciding.")
        before_type = item["type"]
        decided_at = now()
        if decision == "edited":
            allowed = REVIEW_TYPES + (("other",) if item["type"] == "other" else ())
            if new_type not in allowed:
                raise ReviewError(f"type must be one of {', '.join(allowed)}; nothing written")
            line = item["summary"] if summary is None else summary
            if new_type == item["type"] and line == item["summary"]:
                raise ReviewError("the edit changes nothing; accept the Item instead")
            item["model"] = {"type": item["type"], "other_name": item["other_name"], "summary": item["summary"]}
            item["type"] = new_type
            if new_type != "other":
                item["other_name"] = ""
            item["summary"] = line
        item["decision"] = decision
        item["decided_at"] = decided_at
        item["decided_by"] = by
        _write(archive, path, record, {"at": decided_at, "command": "review", "record": rec_id, "item": item_id,
                                       "items_run": seen.run_at, "decision": decision, "by": by,
                                       "type_from": before_type, "type_to": item["type"],
                                       "summary_changed": decision == "edited"
                                       and item["summary"] != item["model"]["summary"]})
        stamp = _sidecar_stamp(path)
    finally:
        lock.__exit__(None, None, None)
    return Receipt(rec_id, item_id, seen.run_at, decision, decided_at, seen.span, by, stamp)


def _reopen_item(item: dict) -> None:
    model = item.pop("model", None)
    if model is not None:
        item["type"], item["other_name"], item["summary"] = model["type"], model["other_name"], model["summary"]
    del item["decided_at"]
    item.pop("decided_by", None)
    item["decision"] = "open"


def _reopen_change(rec_id: str, item_id: str, run_at: str, item: dict, by: str, now: Callable[[], str]) -> dict:
    return {"at": now(), "command": "review-undo", "record": rec_id, "item": item_id, "items_run": run_at,
            "decision": item["decision"], "decided_by": item["decided_by"], "by": by, "type_from": item["type"],
            "type_to": item["model"]["type"] if "model" in item else item["type"]}


def undo(archive: Archive, receipt: Receipt, lock_wait: float = LOCK_WAIT_SECONDS,
         sleep: Callable[[float], None] = time.sleep, notice: Callable[[str], None] = lambda message: None,
         now: Callable[[], str] = _now) -> None:
    """Make the Item of `receipt` open again, with the model's own type and Summary line (A4).

    Refused, writing nothing, unless the Item still holds exactly the decision of the receipt.
    """
    _require_schema(archive)
    lock = _locked(archive, lock_wait, sleep, notice)
    try:
        path, record = _load(archive, receipt.record_id)
        run = record.get("items_run")
        if not run or run.get("created_at") != receipt.run_at:
            raise ReviewError(f"{receipt.record_id} has new Items; nothing to undo")
        item = _find(record, receipt.item_id)
        if item["span"] != receipt.span or _decision(item) != receipt.decision \
                or item.get("decided_at") != receipt.decided_at or item.get("decided_by") != receipt.decided_by:
            raise ReviewError(f"{receipt.record_id} {receipt.item_id} changed since that decision; nothing undone")
        if _sidecar_stamp(path) != receipt.sidecar_stamp:
            raise ReviewError("The Record changed since that decision. Nothing undone.")
        change = _reopen_change(receipt.record_id, receipt.item_id, receipt.run_at, item, receipt.decided_by, now)
        _reopen_item(item)
        _write(archive, path, record, change)
    finally:
        lock.__exit__(None, None, None)


def reopen(archive: Archive, rec_id: str, item_id: str, run_at: str, *, by: str,
           lock_wait: float = LOCK_WAIT_SECONDS, sleep: Callable[[float], None] = time.sleep,
           notice: Callable[[str], None] = lambda message: None, now: Callable[[], str] = _now) -> str:
    """Make a decided Item open again, with the model's values (amendment B3). Returns the decision it removed.

    The agent may reopen only an agent decision; the owner may reopen any. Refused, writing nothing, when the
    run changed or the Item is open.
    """
    if by not in DECIDERS:
        raise ReviewError(f"by must be owner or agent, not {by!r}")
    _require_schema(archive)
    lock = _locked(archive, lock_wait, sleep, notice)
    try:
        path, record = _load(archive, rec_id)
        run = record.get("items_run")
        if not run or run.get("created_at") != run_at:
            raise ReviewError(f"{rec_id} has new Items since that run; nothing written")
        item = _find(record, item_id)
        if _decision(item) == "open":
            raise ReviewError(f"{rec_id} {item_id} is open; nothing to reopen")
        if by == "agent" and item.get("decided_by") != "agent":
            raise ReviewError(f"{rec_id} {item_id} is the owner's decision; the agent does not reopen it")
        removed = item["decision"]
        change = _reopen_change(rec_id, item_id, run_at, item, by, now)
        _reopen_item(item)
        _write(archive, path, record, change)
    finally:
        lock.__exit__(None, None, None)
    return removed
