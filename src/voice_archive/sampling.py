"""`sample`: pick the 30 clips of the labelled test and freeze them (M3 slice 2; rules of ADR 0005 (u), slice 3b).
With `test_only`, pick the 19 test clips of Round 2 (the holdout of ADR 0005 (ak) H1) and no development clips.

Reads Record metadata only: length, Transcription segment numbers (avg_logprob), ids. No transcript text is
read into any output. The only audio access is a header-only length read when a Record has no duration (MP3).
The result is `<Archive root>/labels/sample.jsonl` (folder 700, file 600), written once.

Rules (ADR 0005 (u) Q3 and owner Q15, 2026-12-04; agent choices are marked "choice"):
- Pool: Records with a done Transcription and a known length, that the agent has not read: a Record with an
  `items_run` or an Item is left out, and so is each id in `labels/excluded.txt` (ids only, one per line, built
  by the agent from LOG, docs and State root trial files). The file must exist; an empty file means none.
- Length groups: short up to 15.0 s, medium over 15.0 up to 60.0 s, long over 60.0 s. 7 / 5 / 18 clips, the
  shares of the unread pool (LOG 2026-12-04): development 2/2/6, test 5/3/12.
- Order inside a group: sha256 of "seed:id" (same seed, same clips, on every Python version).
- No cap on the hours (the cap was for the owner's listening time) and no "no-item candidate" flag.
- A group that cannot be filled stops the run: nothing is written, nothing is taken from another group.
- Round 2 (ADR 0005 (v) Q18 and (ak) H1): test-only quotas short 4, medium 3, long 12, with the seed fixed
  before any run saw the pool (ROUND_2_SEED, choice); the same pool rule, order and stop rule.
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
EXCLUDED_NAME = "excluded.txt"

SHORT_MAX = 15.0
MEDIUM_MAX = 60.0
LENGTH_GROUPS = ("short", "medium", "long")
QUOTAS = {"short": (2, 5), "medium": (2, 3), "long": (6, 12)}  # (development, test); 7 / 5 / 18 in all
TEST_ONLY_QUOTAS = {"short": (0, 4), "medium": (0, 3), "long": (0, 12)}  # Round 2, ADR 0005 (ak) H1: 19 clips
ROUND_1_SEED = 0
ROUND_2_SEED = 2  # fixed on 2026-12-11, before any `sample --test-only` run (LOG)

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


@dataclass
class Entry:
    record_id: str
    group: str  # development | test
    length_group: str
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
    excluded_listed: int = 0
    excluded_unknown: int = 0  # ids in excluded.txt that name no Record of this archive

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


def read_excluded(archive: Archive) -> set[str]:
    """Ids in labels/excluded.txt. ArchiveError when the file is missing, a link, or holds a line that is no id."""
    folder = labels_folder(archive)
    path = folder / EXCLUDED_NAME
    if folder.is_symlink() or path.is_symlink():
        raise ArchiveError(f"the labels folder or {EXCLUDED_NAME} is a symbolic link, refusing")
    if not path.is_file():
        raise ArchiveError(f"no {path}: list the Records the agent has read, one id per line "
                           "(an empty file means none); nothing written")
    ids = set()
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        value = line.strip()
        if not value:
            continue
        if not rec.ID_RE.match(value):
            raise ArchiveError(f"{EXCLUDED_NAME} line {number}: not a Record id; nothing written")
        ids.add(value)
    return ids


def _candidate(archive: Archive, record: dict, reader: DurationReader) -> Candidate | None:
    entry = record["transcriptions"][-1]
    audio = record["audio"]
    seconds = audio.get("duration_seconds")
    if isinstance(seconds, (int, float)) and not isinstance(seconds, bool) and seconds > 0:
        return Candidate(record["id"], float(seconds), "record")
    seconds = reader(archive.root / audio["relative_path"])
    if seconds is not None and seconds > 0:
        return Candidate(record["id"], float(seconds), "header")
    ends = [s["end"] for s in entry["segments"] if isinstance(s.get("end"), (int, float))]
    if ends and max(ends) > 0:  # speech end: shorter than the clip when it ends in silence
        return Candidate(record["id"], float(max(ends)), "speech-end")
    return None


def _bump(counts: dict[str, int], key: str) -> None:
    counts[key] = counts.get(key, 0) + 1


def build_plan(archive: Archive, seed: int, reader: DurationReader = container_duration, *,
               test_only: bool = False) -> Plan:
    """Choose the 30 clips (test_only: the 19 Round 2 test clips). Writes nothing.

    Raises ArchiveError when a group cannot be filled, or when test_only has another seed than ROUND_2_SEED."""
    if test_only and seed != ROUND_2_SEED:
        raise ArchiveError(f"--test-only uses the fixed Round 2 seed {ROUND_2_SEED} only; nothing written")
    quotas = TEST_ONLY_QUOTAS if test_only else QUOTAS
    plan = Plan(seed=seed, entries=[])
    excluded = read_excluded(archive)
    plan.excluded_listed = len(excluded)
    found_ids: set[str] = set()
    pool: dict[str, list[Candidate]] = {name: [] for name in LENGTH_GROUPS}
    for path in rec.record_files(archive):
        plan.records += 1
        try:
            record = rec.load_record(path)
        except rec.RecordError:
            _bump(plan.skipped, "damaged Record")
            continue
        found_ids.add(record["id"])
        if record["id"] in excluded:
            _bump(plan.skipped, "in excluded.txt")
            continue
        if record.get("items_run") is not None or record.get("derived_items"):
            _bump(plan.skipped, "has Items (read by the agent)")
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
    plan.excluded_unknown = len(excluded - found_ids)

    chosen: dict[str, list[Candidate]] = {}
    for name in LENGTH_GROUPS:
        need = sum(quotas[name])
        picked = sorted(pool[name], key=lambda c: seeded_key(seed, c.record_id))[:need]
        if len(picked) < need:
            raise ArchiveError(f"cannot fill the {name} group: need {need}, found {len(picked)}; nothing written")
        chosen[name] = picked

    for group in ("development", "test"):
        for name in LENGTH_GROUPS:
            dev_count = quotas[name][0]
            part = chosen[name][:dev_count] if group == "development" else chosen[name][dev_count:]
            for candidate in part:
                plan.entries.append(Entry(candidate.record_id, group, name, candidate.seconds))
    return plan


def plan_lines(plan: Plan) -> list[bytes]:
    lines = []
    for entry in plan.entries:
        data = {"id": entry.record_id, "group": entry.group, "length_group": entry.length_group,
                "seed": plan.seed}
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
                            if p.name not in (FILE_NAME, EXCLUDED_NAME) and not p.name.startswith(".tmp-"))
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
        f"excluded.txt: {plan.excluded_listed} ids ({plan.excluded_unknown} name no Record of this archive)",
        f"chosen: {len(plan.entries)} clips, {plan.total_seconds / 3600:.2f} h of audio, seed {plan.seed}",
    ]
    for group in ("development", "test"):
        counts = {name: sum(1 for e in plan.entries if e.group == group and e.length_group == name)
                  for name in LENGTH_GROUPS}
        lines.append(f"{group}: " + ", ".join(f"{name} {counts[name]}" for name in LENGTH_GROUPS))
    for entry in plan.entries:
        lines.append(f"{entry.record_id}  {entry.group}  {entry.length_group}  {entry.seconds:.1f} s")
    return lines
