"""Owner-only M5 observation, run from the checkout while imports and processing are idle.

In WSL: PYTHONPATH=src .venv/bin/python -B scripts/pilot_counts.py
Use --private to display the two logged Snapshot references locally. Keep them off GitHub.
Reads Sidecars (which contain private text), change history, sample membership and
local backup logs. Never opens Originals, starts a model, calls restic or writes a file.
"""
from __future__ import annotations

import fcntl
import json
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from voice_archive import archive, backup, backup_log, records, scoring

EET = timezone(timedelta(hours=2))  # the whole pilot is in winter time
START = datetime(2026, 12, 6, tzinfo=EET)
END = datetime(2027, 1, 5, tzinfo=EET)
WEEK = timedelta(days=7)
COLUMNS = ("Imports", "Todos", "From pass", "Corrections", "Missing time", "Untrusted",
           "Transcription failures", "Retry marks", "Pass retries")
ERRORS = (archive.ArchiveError, records.RecordError, ValueError, OSError, KeyError,
          TypeError, AttributeError, OverflowError)


def lines(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            yield json.loads(line)


def latest(path, root, repo, private):
    """Report evidence only. A short restic reference cannot establish exact identity."""
    try:
        found = []
        for entry in lines(path):
            if entry.get("root") != str(root) or entry.get("repo") != repo:
                continue
            ref = entry["snapshot_id"]
            if not re.fullmatch(r"[a-f0-9]{8}|[a-f0-9]{64}", ref):
                raise ValueError
            if path.name == backup_log.RESTORE_LOG_NAME and len(ref) != 64:
                raise ValueError
            found.append((scoring._timestamp(entry["at"]), ref))
        if not found:
            return "unknown (no matching entry)"
        at, ref = max(found)
        if sum(t == at for t, _ in found) != 1:
            raise ValueError
        return at.astimezone(EET).isoformat() + (f"  {ref}" if private else "")
    except ERRORS:
        return "unknown (missing, ambiguous or unreadable log)"


def report(store, now):
    stop = min(now, END)
    if stop <= START or not store.records.is_dir():
        raise ValueError
    rows = {}
    day = START
    while day < stop:
        rows[day] = Counter()
        day += WEEK

    def add(at, key, amount=1):
        if START <= at < stop:
            rows[START + ((at - START) // WEEK) * WEEK][key] += amount

    samples = set()
    for folder in (store.root / "labels", store.root / "labels" / "round-1"):
        ids = {x["id"] for x in lines(folder / "sample.jsonl")}
        if not ids or not all(records.ID_RE.fullmatch(i) for i in ids):
            raise ValueError
        samples.update(ids)
    history = defaultdict(list)
    for change in lines(store.root / "history" / "changes.jsonl"):
        if change["command"] in ("items", "transcribe"):
            history[change["record"]].append(change)

    seen, before, after = set(), [], []
    gaps = pending = failed = retry = excluded = 0
    for path in records.record_files(store):
        if path.is_symlink() or not path.resolve().is_relative_to(store.records.resolve()):
            raise ValueError
        rec = records.load_record(path)
        key = rec["id"]
        if key in seen or key != path.stem:
            raise ValueError
        seen.add(key)
        imported = scoring._timestamp(rec["sources"][0]["imported_at"])
        if key in samples or not START <= imported < stop:
            continue
        add(imported, "Imports")
        clock = rec["time"]
        if not clock.get("recorded_at_candidate"):
            add(imported, "Missing time")
        else:
            try:
                delay, _ = scoring._lags(rec, imported)
            except (ValueError, TypeError, OverflowError):
                delay = None
            if delay is None or delay < 0:
                add(imported, "Untrusted")
            else:
                before.append(delay)
        for correction in rec["corrections"]:
            add(scoring._timestamp(correction["created_at"]), "Corrections")
        state = rec["processing"]
        pending += state["items"] == "pending" and state["transcription"] != "failed"
        failed += state["transcription"] == "failed"
        retry += state["items"] == "retry_cloud" or state.get("todo_pass") == "retry"
        full, passes = [], []
        for change in history[key]:
            at = scoring._timestamp(change["at"])
            if change["command"] == "transcribe":
                if change.get("failed"):
                    add(at, "Transcription failures")
                continue
            if "items" in change:
                full.append(change)
            if "todo_pass" in change:
                passes.append(change)
                if "todo_rerun" in change:
                    continue
                if change["todo_pass"] == "retry":
                    add(at, "Retry marks")
                if "items" not in change:
                    add(at, "Pass retries")
        run = rec.get("items_run")
        if not run:
            gaps += bool(full)
            continue
        # History is appended before the Sidecar write. Require corroboration.
        # Earlier versions of overwritten runs cannot be reconstructed reliably.
        at = scoring._timestamp(run["created_at"])
        if (len(full) != 1 or "todo_rerun" in full[0] or full[0]["at"] != run["created_at"]
                or not imported <= at < stop):
            gaps += 1
            continue
        after.append((at - imported).total_seconds())
        todos = [i for i in rec["derived_items"] if i.get("model", i)["type"] == "todo"]
        extra = sum("todo_pass" in i for i in todos)
        if run.get("todo_pass", {}).get("added", 0) != extra:
            raise ValueError
        add(at, "Todos", len(todos) - extra)
        if extra:
            if not passes or passes[-1]["todo_pass"].get("added") != extra:
                raise ValueError
            if any("todo_rerun" in p for p in passes):
                excluded += extra
                continue
            # A pass-only retry can finish in a later week than the first Items.
            arrived = scoring._timestamp(passes[-1]["at"])
            if arrived < at or ("items" not in passes[-1] and passes[-1]["at"] != run["todo_pass"]["created_at"]):
                raise ValueError
            add(arrived, "Todos", extra)
            add(arrived, "From pass", extra)
    if not seen or not samples <= seen:
        raise ValueError
    print("Ordinary first imports only. Both samples excluded. Times in EET through", stop.isoformat(), "(exclusive)")
    print("Week start\t" + "\t".join(COLUMNS))
    for day, row in rows.items():
        print(day.date(), *(row[name] for name in COLUMNS), sep="\t")
    print("Recorded to first import", scoring._lag_counts(before))
    print("First import to Items", scoring._lag_counts(after))
    print(f"Current state for these imports: pending {pending}, failed {failed}, awaiting retry {retry}")
    print(f"Pass additions excluded from re-runs within this group: {excluded}")
    print(f"Records omitted for uncertain Items history: {gaps}")
    if gaps:
        print("PARTIAL: Todo counts and processing delays omit these Records.")
    print("Retry marks are logged requests. Count other failures and attempts manually.")


def main(args):
    if args not in ([], ["--private"]):
        print("Usage: pilot_counts.py [--private]")
        return 2
    try:
        root = Path(os.environ.get("VOICE_ARCHIVE_ROOT") or Path.home() / "voice-archive-data")
        store = archive.open_archive(root)
        with (store.root / archive.LOCK).open("rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
            repo = backup.configured_repo()
            print("Local log evidence only for the configured Archive root and repository. No live check.")
            print("Backup logged:", latest(backup_log.log_path(), store.root, repo, bool(args)))
            print("Restore-test logged:", latest(backup_log.restore_log_path(), store.root, repo, bool(args)))
            report(store, datetime.now(EET))
    except ERRORS:
        print("Counts unavailable. Check the idle Archive, both M4 samples, Sidecars and history locally.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
