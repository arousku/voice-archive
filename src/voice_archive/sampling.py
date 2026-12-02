"""`sample`: pick the 30 clips of the labelled test and freeze them (M3 slice 2, ADR 0005 amendment 2026-11-21).

Reads Record metadata only: length, Transcription segment numbers (avg_logprob), ids. No transcript text is
read into any output. The only audio access is a header-only length read when a Record has no duration (MP3).
The result is `<Archive root>/labels/sample.jsonl` (folder 700, file 600), written once.

Rules (agent choices where the ADR is silent are marked "choice"; the owner confirms them before the first run):
- Pool: Records with a done Transcription and a known length.
- Length groups: short up to 15.0 s, medium over 15.0 up to 60.0 s, long over 60.0 s. 15 / 10 / 5 clips.
- Split into development and test by the same proportions, largest remainder (choice): 5/3/2 and 10/7/3.
- Order inside a group: sha256 of "seed:id" (same seed, same clips, on every Python version).
- Cap: the 30 clips hold at most 2 hours of audio. A candidate that would break the cap is skipped (choice);
  a group that cannot be filled stops the run, nothing is written, nothing is taken from another group.
- 5 "no-item candidates" among the 30 (choice): the 2 with the lowest mean segment avg_logprob (a clip with no
  number at all counts as lowest) and 3 more by seeded order. The flag is a hypothesis; the owner's Labels decide.
"""

from __future__ import annotations

import hashlib
import json
import os
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import records as rec
from .archive import Archive, ArchiveError, fsync_dir, writer_lock

FOLDER_NAME = "labels"
FILE_NAME = "sample.jsonl"

SHORT_MAX = 15.0
MEDIUM_MAX = 60.0
LENGTH_GROUPS = ("short", "medium", "long")
QUOTAS = {"short": (5, 10), "medium": (3, 7), "long": (2, 3)}  # (development, test); 15 / 10 / 5 in all
CAP_SECONDS = 2 * 60 * 60.0
NOISY_NO_ITEM = 2
RANDOM_NO_ITEM = 3

DurationReader = Callable[[Path], "float | None"]


def container_duration(path: Path) -> float | None:
    """Length from the container header (PyAV, from the `[asr]` extra). None when unknown."""
    try:
        import av
    except ImportError:
        return None
    try:
        with av.open(str(path)) as container:
            if container.duration is None:
                return None
            return container.duration / av.time_base
    except Exception:  # a damaged or unsupported file is "unknown", not a crash
        return None


@dataclass
class Candidate:
    record_id: str
    seconds: float
    source: str  # record | header | speech-end
    noise: float | None  # mean avg_logprob of the newest Transcription's segments; None when there is no number


@dataclass
class Entry:
    record_id: str
    group: str  # development | test
    length_group: str
    no_item_candidate: bool
    seconds: float


@dataclass
class Plan:
    seed: int
    entries: list[Entry]
    records: int = 0
    pool: int = 0
    skipped: dict[str, int] = field(default_factory=dict)
    sources: dict[str, int] = field(default_factory=dict)
    pool_by_length: dict[str, int] = field(default_factory=dict)
    skipped_for_cap: int = 0

    @property
    def total_seconds(self) -> float:
        return sum(entry.seconds for entry in self.entries)


def length_group(seconds: float) -> str:
    if seconds <= SHORT_MAX:
        return "short"
    if seconds <= MEDIUM_MAX:
        return "medium"
    return "long"


def seeded_key(seed: int, rec_id: str) -> str:
    return hashlib.sha256(f"{seed}:{rec_id}".encode("utf-8")).hexdigest()


def _mean_logprob(entry: dict) -> float | None:
    values = [s["avg_logprob"] for s in entry["segments"]
              if isinstance(s.get("avg_logprob"), (int, float)) and not isinstance(s["avg_logprob"], bool)]
    return sum(values) / len(values) if values else None


def _candidate(archive: Archive, record: dict, reader: DurationReader) -> Candidate | None:
    entry = record["transcriptions"][-1]
    noise = _mean_logprob(entry)
    audio = record["audio"]
    seconds = audio.get("duration_seconds")
    if isinstance(seconds, (int, float)) and not isinstance(seconds, bool) and seconds > 0:
        return Candidate(record["id"], float(seconds), "record", noise)
    seconds = reader(archive.root / audio["relative_path"])
    if seconds is not None and seconds > 0:
        return Candidate(record["id"], float(seconds), "header", noise)
    ends = [s["end"] for s in entry["segments"] if isinstance(s.get("end"), (int, float))]
    if ends and max(ends) > 0:  # speech end: shorter than the clip when it ends in silence
        return Candidate(record["id"], float(max(ends)), "speech-end", noise)
    return None


def _bump(counts: dict[str, int], key: str) -> None:
    counts[key] = counts.get(key, 0) + 1


def build_plan(archive: Archive, seed: int, reader: DurationReader = container_duration) -> Plan:
    """Choose the 30 clips. Writes nothing. Raises ArchiveError when a group cannot be filled."""
    plan = Plan(seed=seed, entries=[])
    pool: dict[str, list[Candidate]] = {name: [] for name in LENGTH_GROUPS}
    for path in rec.record_files(archive):
        plan.records += 1
        try:
            record = rec.load_record(path)
        except rec.RecordError:
            _bump(plan.skipped, "damaged Record")
            continue
        if record["processing"].get("transcription") != "done" or not record.get("transcriptions"):
            _bump(plan.skipped, "no done Transcription")
            continue
        candidate = _candidate(archive, record, reader)
        if candidate is None:
            _bump(plan.skipped, "length unknown")
            continue
        _bump(plan.sources, candidate.source)
        pool[length_group(candidate.seconds)].append(candidate)
        plan.pool += 1
    plan.pool_by_length = {name: len(pool[name]) for name in LENGTH_GROUPS}

    chosen: dict[str, list[Candidate]] = {}
    total = 0.0
    for name in LENGTH_GROUPS:
        need = sum(QUOTAS[name])
        picked: list[Candidate] = []
        for candidate in sorted(pool[name], key=lambda c: seeded_key(seed, c.record_id)):
            if len(picked) == need:
                break
            if total + candidate.seconds > CAP_SECONDS:
                plan.skipped_for_cap += 1
                continue
            picked.append(candidate)
            total += candidate.seconds
        if len(picked) < need:
            raise ArchiveError(
                f"cannot fill the {name} group: need {need}, found {len(picked)} usable "
                f"(pool {len(pool[name])}, skipped for the 2-hour cap {plan.skipped_for_cap}); nothing written")
        chosen[name] = picked

    everyone = [c for name in LENGTH_GROUPS for c in chosen[name]]
    noisiest = sorted(everyone, key=lambda c: (c.noise is not None, c.noise if c.noise is not None else 0.0,
                                               c.record_id))[:NOISY_NO_ITEM]
    left = [c for c in everyone if c not in noisiest]
    random_ones = sorted(left, key=lambda c: seeded_key(seed, c.record_id))[:RANDOM_NO_ITEM]
    flagged = {c.record_id for c in noisiest + random_ones}

    for group in ("development", "test"):
        for name in LENGTH_GROUPS:
            dev_count = QUOTAS[name][0]
            part = chosen[name][:dev_count] if group == "development" else chosen[name][dev_count:]
            for candidate in part:
                plan.entries.append(Entry(candidate.record_id, group, name,
                                          candidate.record_id in flagged, candidate.seconds))
    return plan


def plan_lines(plan: Plan) -> list[bytes]:
    lines = []
    for entry in plan.entries:
        data = {"id": entry.record_id, "group": entry.group, "length_group": entry.length_group,
                "no_item_candidate": entry.no_item_candidate, "seed": plan.seed}
        lines.append((json.dumps(data, sort_keys=True) + "\n").encode("utf-8"))
    return lines


def labels_folder(archive: Archive) -> Path:
    return archive.root / FOLDER_NAME


def write_plan(archive: Archive, plan: Plan, force: bool = False) -> Path:
    """Write labels/sample.jsonl under the archive lock. Refuses to replace it without `force`.

    Even with `force` it refuses while other files are in labels/: they hold Labels of the old sample.
    """
    folder = labels_folder(archive)
    target = folder / FILE_NAME
    with writer_lock(archive):
        if folder.is_symlink():
            raise ArchiveError(f"the labels folder is a symbolic link, refusing: {folder}")
        if target.exists() or target.is_symlink():
            if not force:
                raise ArchiveError(f"{target} exists; the sample is frozen (--force replaces it)")
            others = sorted(p.name for p in folder.iterdir()
                            if p.name != FILE_NAME and not p.name.startswith(".tmp-"))
            if others:
                raise ArchiveError(f"--force refused: labels/ holds other files ({len(others)}) "
                                   "that belong to the old sample")
        folder.mkdir(parents=True, exist_ok=True)
        os.chmod(folder, 0o700)
        tmp = folder / f".tmp-{uuid.uuid4().hex}"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(fd, "wb") as handle:
                os.fchmod(handle.fileno(), 0o600)
                handle.write(b"".join(plan_lines(plan)))
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, target)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
        fsync_dir(folder)
    return target


def report_lines(plan: Plan) -> list[str]:
    """Counts and ids only."""
    skipped = ", ".join(f"{n} {why}" for why, n in sorted(plan.skipped.items())) or "none"
    sources = ", ".join(f"{n} {name}" for name, n in sorted(plan.sources.items())) or "none"
    pool = ", ".join(f"{name} {plan.pool_by_length[name]}" for name in LENGTH_GROUPS)
    lines = [
        f"Records: {plan.records}; in the pool: {plan.pool} ({pool}); skipped: {skipped}",
        f"length from: {sources}",
        f"skipped for the 2-hour cap: {plan.skipped_for_cap}",
        f"chosen: {len(plan.entries)} clips, {plan.total_seconds / 3600:.2f} h of audio (cap 2 h), seed {plan.seed}",
    ]
    for group in ("development", "test"):
        counts = {name: sum(1 for e in plan.entries if e.group == group and e.length_group == name)
                  for name in LENGTH_GROUPS}
        lines.append(f"{group}: " + ", ".join(f"{name} {counts[name]}" for name in LENGTH_GROUPS))
    lines.append(f"no-item candidates: {sum(1 for e in plan.entries if e.no_item_candidate)}")
    for entry in plan.entries:
        flag = "  no-item candidate" if entry.no_item_candidate else ""
        lines.append(f"{entry.record_id}  {entry.group}  {entry.length_group}  {entry.seconds:.1f} s{flag}")
    return lines
