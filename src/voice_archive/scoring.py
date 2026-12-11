"""Read-only scoring for ADR 0005 (u) and (v). Reports contain counts and IDs."""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import median

from . import items as extraction
from . import labels, task_export
from .archive import Archive, ArchiveError
from .scoring_dates import unsupported_fields

PROMPT = "notes2"
MODELS = {"cloud": "glm-5.3-flash", "local": "qwen3:14b"}
GATE_CLIPS = 20
ITEM_ID = re.compile(r"it-[1-9][0-9]*")


class ScoringError(Exception):
    """A fixed diagnostic, without values copied from the input."""

    def __init__(self, reason: str, record_ids: list[str] | None = None, problems: int = 1):
        super().__init__(reason)
        self.report = {"error": reason, "problems": problems, "record_ids": record_ids or []}


def _position(text: str, span: str, *, ignore_case: bool = False) -> tuple[int, int]:
    """Get one range in the same whitespace-normalized text for both sides.

    A repeated Item Span uses its first occurrence, as Item timing does.
    """
    phrase = labels.squash(span)
    if not phrase:
        raise ValueError
    if not ignore_case:
        start = text.index(phrase)
        return start, start + len(phrase)
    # Case folding can expand a character. Keep the original character offsets.
    offsets = []
    for index, character in enumerate(text):
        offsets.extend([index] * len(character.casefold()))
    start = text.casefold().index(phrase.casefold())
    end = start + len(phrase.casefold())
    if (start and offsets[start - 1] == offsets[start]) or (
        end < len(offsets) and offsets[end - 1] == offsets[end]
    ):
        raise ValueError
    return offsets[start], offsets[end - 1] + 1


def _covers(item_range: tuple[int, int], label_range: tuple[int, int]) -> bool:
    start, end = label_range
    overlap = min(item_range[1], end) - max(item_range[0], start)
    return 2 * overlap >= end - start


def _recall_matches(options: list[list[int]], order: list[int]) -> set[int]:
    """Match distinct Items to Labels, keeping earlier (explicit) Labels matched if possible."""
    owner: dict[int, int] = {}

    def assign(label: int, seen: set[int]) -> bool:
        for item in options[label]:
            if item in seen:
                continue
            seen.add(item)
            if item not in owner or assign(owner[item], seen):
                owner[item] = label
                return True
        return False

    for label in order:
        assign(label, set())
    return set(owner.values())


def _model_items(record: dict) -> list[dict]:
    items = []
    seen = set()
    for stored in record["derived_items"]:
        item_id = stored.get("id")
        if not isinstance(item_id, str) or not ITEM_ID.fullmatch(item_id) or item_id in seen:
            raise ValueError
        seen.add(item_id)
        # Review preserves the model's original type and Summary line for edited Items.
        model = stored["model"] if stored.get("decision") == "edited" else stored
        if not isinstance(model, dict):
            raise ValueError
        kind, span, summary, due = model["type"], stored["span"], model["summary"], stored.get("due")
        if kind not in (*labels.TYPES, "other") or not isinstance(span, str):
            raise ValueError
        if summary is not None and not isinstance(summary, str) or due is not None and not isinstance(due, str):
            raise ValueError
        items.append({"id": item_id, "type": kind, "span": span, "summary": summary, "due": due,
                      "unsure": stored.get("unsure", False)})
    return items


def _timestamp(value: str) -> datetime:
    time = datetime.fromisoformat(value)
    if time.utcoffset() is None:
        raise ValueError
    return time


def _lags(record: dict, run_time: datetime) -> tuple[float | None, float]:
    imported = _timestamp(record["sources"][0]["imported_at"])
    time = record["time"]
    recorded_lag = None
    candidate = time.get("recorded_at_candidate")
    if (candidate is not None and time.get("recorded_at_status") == "clock-checked"
            and time.get("recorded_at_conflict") is False):
        recorded = _timestamp(candidate)
        recorded_lag = (imported - recorded).total_seconds()
    return recorded_lag, (run_time - imported).total_seconds()


def _lag_counts(values: list[float]) -> dict:
    return {"count": len(values), "median_seconds": median(values) if values else None,
            "max_seconds": max(values, default=None)}


def _lag_report(recorded: list[float], imported: list[float]) -> dict:
    return {"recorded_to_imported": _lag_counts(recorded),
            "without_trusted_recorded_time": len(imported) - len(recorded),
            "imported_to_items": _lag_counts(imported)}


def _export_counts(path: Path | None, todos: dict[tuple[str, str], tuple[bool, datetime]]) -> dict | None:
    if path is None:
        return None
    try:
        if path.is_symlink() or not path.is_file():
            raise ValueError
        manifest = json.loads(path.read_text(encoding="utf-8"))
        weeks, entries = manifest["weeks"], manifest["items"]
        if (weeks is not None and (type(weeks) is not int or weeks < 1)) or not isinstance(entries, list):
            raise ValueError
        exported = set()
        false_positives = 0
        for entry in entries:
            key = (entry["record_id"], entry["item_id"])
            if key in exported or key not in todos:
                raise ValueError
            is_false_positive, run_time = todos[key]
            if _timestamp(entry["items_run_created_at"]) != run_time:
                raise ValueError
            exported.add(key)
            false_positives += is_false_positive
    except (OSError, KeyError, TypeError, ValueError, OverflowError, RecursionError):
        raise ScoringError("invalid_export_evidence") from None
    return _export_totals(weeks, len(exported), false_positives)


def _export_totals(weeks: int | None, count: int, false_positives: int) -> dict:
    return {"weeks": weeks, "todos": count, "todos_per_week": count / weeks if weeks is not None else None,
            "false_positives": false_positives, "false_positive_share": false_positives / count if count else None}


def _extraction_mark(engine: str, clip_count: int, explicit: dict, todos: dict, hits: int, items: int) -> dict:
    if engine == "local" or clip_count != GATE_CLIPS or todos["labels"] < 10:
        return {"recall_explicit": None, "pass": None}
    explicit_only = explicit["labels"] >= 10
    recall = explicit if explicit_only else todos
    passed = 10 * recall["typed_hits"] >= 7 * recall["labels"] and 2 * hits >= items
    return {"recall_explicit": explicit_only, "pass": passed}


def _count_clip(clip: labels.ValidatedClip, engine: str, report: dict, todos: dict,
                recorded_lags: list[float], imported_lags: list[float], tasks: list[dict] | None, *,
                covers=None) -> None:
    """Count one clip. `covers` replaces the match rule for a trial's secondary lines only; the gate uses _covers."""
    covers = covers or _covers
    record = clip.record
    rec_id = record["id"]
    entry = record["transcriptions"][-1]
    run = record.get("items_run")
    if run is None:
        raise ScoringError("missing_items_run", [rec_id])
    if run.get("transcription_id") != entry["id"]:
        raise ScoringError("stale_items_run", [rec_id])
    text = labels.squash(entry["text"])
    items = _model_items(record)
    quality = run.get("text_quality")
    empty_run = not text and not items and quality == "empty"
    answered = bool(text) and (quality == "good" or (quality == "unclear" and not items))
    if (record["processing"]["items"] != "done" or run.get("prompt") != PROMPT or run.get("reasoning") != "none"
            or not (empty_run or answered)
            or not (empty_run or (run.get("where") == engine and run.get("model") == MODELS[engine]))):
        raise ScoringError("wrong_items_run", [rec_id])
    if tasks is not None and any(item.get("decision", "open") != "open" for item in record["derived_items"]):
        raise ScoringError("reviewed_items_in_export", [rec_id])
    run_time = _timestamp(run["created_at"])
    recorded_lag, imported_lag = _lags(record, run_time)
    if recorded_lag is not None:
        recorded_lags.append(recorded_lag)
    imported_lags.append(imported_lag)
    label_ranges = [_position(text, label["span"]) for label in clip.labels]
    typed = [[] for _ in clip.labels]
    covered = set()
    for index, item in enumerate(items):
        position = _position(text, item["span"], ignore_case=True)
        item_id = {"record_id": rec_id, "item_id": item["id"]}
        hit = []
        for number, (label, span) in enumerate(zip(clip.labels, label_ranges, strict=True)):
            if covers(position, span):
                hit.append(label)
                covered.add(number)
                if label["type"] == item["type"]:
                    typed[number].append(index)
        report["items"] += 1
        if not hit:
            report["false_positive_ids"].append(item_id)
        due_phrases = [label["due"] for label in hit if label["due"] is not None]
        dates = unsupported_fields(item, due_phrases)
        if dates:
            report["unsupported_date_fields"] += dates
            report["unsupported_date_item_ids"].append(item_id)
        if item["type"] == "todo":
            todos[(rec_id, item["id"])] = (not hit, run_time)
            if tasks is not None:
                summary = item["summary"] if not dates else None
                start, end = extraction.item_times(entry, item["span"])
                tasks.append({**item_id, "items_run_created_at": run["created_at"],
                              "summary": summary, "span": item["span"], "unsure": item["unsure"],
                              "model": run["model"], "sha256": record["audio"]["sha256"],
                              "start": start, "end": end})

    order = sorted(range(len(clip.labels)), key=lambda index: clip.labels[index]["explicit"] != "explicit")
    matched = _recall_matches(typed, order)
    for index, label in enumerate(clip.labels):
        counts = [report["recall"][label["type"]]]
        if label["explicit"] == "explicit":
            counts.append(report["recall"]["explicit_todo"])
        for group in counts:
            group["labels"] += 1
            group["span_hits"] += index in covered
            group["typed_hits"] += index in matched


def score(archive: Archive, frozen_sha256: str, engine: str, exports: Path | None = None, *,
          write_tasks: bool = False, tasks_weeks: int | None = None,
          name_list_sha256: str | None = None) -> dict:
    export_requested = write_tasks or tasks_weeks is not None
    if export_requested and (exports is not None or engine != "cloud"):
        raise ScoringError("invalid_tasks_export_request")
    if tasks_weeks is not None and (type(tasks_weeks) is not int or tasks_weeks < 1):
        raise ScoringError("invalid_tasks_export_request")
    if not re.fullmatch(r"[a-f0-9]{64}", frozen_sha256):
        raise ScoringError("invalid_freeze")
    if name_list_sha256 is not None and not re.fullmatch(r"[a-f0-9]{64}", name_list_sha256):
        raise ScoringError("invalid_name_list_digest")
    clips = {}
    try:
        if labels.labels_folder(archive).is_symlink():
            raise ScoringError("invalid_labels_folder")
        expected = labels.read_sample(archive)["test"]
        if not expected:
            raise ScoringError("empty_test_sample")
        validated = labels.check_group(archive, "test", expected, expected_sha256=frozen_sha256, clips=clips)
    except (ArchiveError, OSError, TypeError, ValueError, KeyError, RecursionError):
        raise ScoringError("unreadable_holdout") from None
    if validated.sha256 != frozen_sha256:
        raise ScoringError("invalid_test_labels", [key for key in expected if key not in clips],
                           len(validated.problems) + len(validated.missing))
    report = {
        "test_clips": len(expected), "no_items_clips": validated.no_items, "skipped": validated.skipped,
        "recall": {kind: Counter(labels=0, span_hits=0, typed_hits=0) for kind in (*labels.TYPES, "explicit_todo")},
        "items": 0, "false_positive_ids": [], "unsupported_date_fields": 0, "unsupported_date_item_ids": [],
    }
    recorded_lags, imported_lags, todos = [], [], {}
    tasks = [] if export_requested else None
    for rec_id in expected:
        try:
            clip = clips[rec_id]
            _count_clip(clip, engine, report, todos, recorded_lags, imported_lags, tasks)
            if name_list_sha256 is not None and clip.record["items_run"].get("name_list_sha256") != name_list_sha256:
                raise ScoringError("wrong_name_list", [rec_id])
        except (KeyError, TypeError, ValueError, OverflowError, RecursionError):
            raise ScoringError("invalid_scoring_record", [rec_id]) from None
    false_positives = len(report["false_positive_ids"])
    hits = report["items"] - false_positives
    report["precision"] = {"hits": hits, "items": report["items"], "false_positives": false_positives}
    report["extraction_mark"] = _extraction_mark(engine, len(expected), report["recall"]["explicit_todo"],
                                                 report["recall"]["todo"], hits, report["items"])
    report["import_lag"] = _lag_report(recorded_lags, imported_lags)
    report["exported_todos"] = _export_counts(exports, todos)
    if name_list_sha256 is not None:
        report["name_list_verified"] = True
    if tasks is not None:
        try:
            report["tasks_export"] = task_export.write_tasks(archive, tasks_weeks, tasks)
        except (ArchiveError, OSError):
            raise ScoringError("tasks_export_failed") from None
        report["exported_todos"] = _export_totals(tasks_weeks, len(tasks),
                                                 sum(is_false for is_false, _ in todos.values()))
    return report
