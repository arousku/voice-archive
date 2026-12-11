"""Read-only inventory and integrity check. Never writes to the archive."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from . import migrate
from . import records as rec
from . import store
from .archive import Archive


@dataclass
class VerifyReport:
    checked: int = 0
    problems: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    inventory: list[dict] = field(default_factory=list)


def library_inventory(archive: Archive) -> list[dict]:
    """Return library rows with current topics and saved Item counts, without opening Originals."""
    inventory = []
    for path in rec.record_files(archive):
        try:
            record = rec.load_record(path)
        except rec.RecordError:
            continue
        gist = None
        source = None
        reviewed = False
        counts = dict.fromkeys(("todo", "memo", "memory"), 0)
        if record["schema_version"] == rec.RECORD_SCHEMA:
            for item in record["derived_items"]:
                kind = item.get("type")
                reviewed |= item.get("decision", "open") != "open"
                if isinstance(kind, str) and kind in counts and item.get("decision") != "dismissed":
                    counts[kind] += 1
            run = record.get("items_run")
            if run is not None:
                processing = record["processing"]
                if run.get("text_quality") == "empty":
                    source = "empty"
                elif processing["items"] == "retry_cloud":
                    source = "retry_cloud"
                elif run.get("where") == "local":
                    source = "local_only" if processing.get("items_local") else "local"
                elif run.get("where") == "cloud":
                    source = "cloud"
                else:
                    source = "unknown"
                if (record["transcriptions"] and run.get("transcription_id") == record["transcriptions"][-1]["id"]
                        and isinstance(run.get("gist"), str)):
                    gist = run["gist"]
        inventory.append({
            "id": record["id"],
            "first_imported_at": record["sources"][0]["imported_at"],
            "recorded_at_candidate": record["time"].get("recorded_at_candidate"),
            "gist": gist,
            "item_counts": counts,
            "items_source": source,
            "items_reviewed": reviewed,
        })
    return sorted(inventory, key=lambda row: row["id"])


def _stamp(value: object) -> datetime | None:
    try:
        stamp = datetime.fromisoformat(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return stamp if stamp.utcoffset() is not None else None


def _items_text_current(record: dict, run: dict) -> bool:
    """False when the run's Transcription is not the newest, or a Correction came after it (Stale).

    Items always come from a Transcription, never a Correction (ADR 0006 Q8).
    """
    texts = record["transcriptions"]
    if not texts or run.get("transcription_id") != texts[-1]["id"]:
        return False
    made = _stamp(texts[-1].get("created_at"))
    for fix in record["corrections"]:
        fixed = _stamp(fix.get("created_at"))
        if made is None or fixed is None or fixed >= made:
            return False
    return True


def lines_inventory(archive: Archive) -> list[dict]:
    """Return one row per saved Item for the Summary lines tab. Prints private text; changes nothing.

    Stale (GLOSSARY): an open Item from a Transcription that a newer Transcription or Correction replaced.
    """
    rows = []
    for path in rec.record_files(archive):
        try:
            record = rec.load_record(path)
        except rec.RecordError:
            continue
        run = record.get("items_run")
        if record["schema_version"] != rec.RECORD_SCHEMA or run is None:
            continue
        texts = record["transcriptions"]
        current = _items_text_current(record, run)
        gist = run.get("gist")
        topics = gist if texts and run.get("transcription_id") == texts[-1]["id"] and isinstance(gist, str) else None
        for item in record["derived_items"]:
            decision = item.get("decision", "open")
            flags = [name for name, on in (("unsure", item.get("unsure")), ("scene", item.get("scene")),
                                           ("no line", item.get("summary") is None),
                                           ("stale", decision == "open" and not current),
                                           ("todo pass", bool(item.get("todo_pass")))) if on]
            model = item.get("model") if decision == "edited" else None
            rows.append({
                "record_id": record["id"],
                "item_id": item["id"],
                "type": item["type"],
                "summary": item.get("summary"),
                "span": item["span"],
                "start": item.get("start"),
                "end": item.get("end"),
                "recorded_at_candidate": record["time"].get("recorded_at_candidate"),
                "decision": decision,
                "flags": flags,
                "topics": topics,
                "model_summary": model.get("summary") if isinstance(model, dict) else None,
            })
    return rows


def verify(archive: Archive) -> VerifyReport:
    report = VerifyReport()
    referenced: set[Path] = set()
    old_schema = 0
    for path in rec.record_files(archive):
        report.checked += 1
        try:
            record = rec.load_record(path)
        except rec.RecordError as exc:
            report.problems.append(f"bad sidecar: {exc}")
            continue
        if record["schema_version"] != rec.RECORD_SCHEMA:
            old_schema += 1
        elif record["time"].get("recorded_at_conflict"):
            values = ", ".join(record["time"].get("recorded_at_conflict_values", []))
            report.notes.append(f"{record['id']}: file names give different start times ({values}); the first is used")
        if path.stem != record["id"]:
            report.problems.append(f"{path.name}: file name does not match id {record['id']}")
        audio = record["audio"]
        original = (archive.root / audio["relative_path"]).resolve()
        referenced.add(original)
        if not original.is_file():
            report.problems.append(f"{record['id']}: missing original {audio['relative_path']}")
        else:
            sha, size = store.hash_file(original)
            if sha != audio["sha256"] or size != audio["size_bytes"]:
                report.problems.append(f"{record['id']}: original does not match its hash or size")
        report.inventory.append({
            "id": record["id"],
            "sha256": audio["sha256"],
            "relative_path": audio["relative_path"],
            "size_bytes": audio["size_bytes"],
            "occurrences": len(record["sources"]),
            "first_imported_at": record["sources"][0]["imported_at"],
            "recorded_at_candidate": record["time"].get("recorded_at_candidate"),
            "recorded_at_status": record["time"].get("recorded_at_status"),
            "local": bool(record["processing"].get("items_local")),
            "record_file": path.relative_to(archive.root).as_posix(),
        })
    for stored in sorted(archive.originals.glob("*/*")):
        if stored.is_file() and stored.resolve() not in referenced:
            report.problems.append(f"orphan original (no record): {stored.relative_to(archive.root).as_posix()}")
    report.notes.extend(migrate.time_notes(archive))
    if old_schema:
        report.notes.append(f"{old_schema} record(s) use an older schema: run `voice-archive migrate`")
    for leftover in sorted(archive.staging.glob("*")):
        report.notes.append(f"leftover staging file (removed by next import): {leftover.name}")
    report.inventory.sort(key=lambda item: item["id"])
    return report
