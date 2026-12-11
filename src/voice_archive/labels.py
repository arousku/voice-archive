"""`labels`: check the agent's text Labels of the labelled test (M3 slice 3, ADR 0005 amendment (u) Q4, Q10, Q11).

The agent writes `<Archive root>/labels/development.jsonl` and `labels/test.jsonl` by hand (docs/labelling-guide.md,
"Text labels by the agent"). One line per clip:

    {"id": "rec-...", "transcription": "<Transcription id>", "no_items": false, "skipped": 0,
     "labels": [{"type": "todo", "span": "...", "due": "...", "explicit": "explicit"}]}

This module only reads. It prints counts and ids, never Label or transcript text. A file gets its SHA-256 printed
only when it is complete (every clip of its group in sample.jsonl has a line) and has no problem: that value is
the freeze (Q11).

Rules where the ADR is silent are marked "choice":
- The Span is compared with the newest Transcription (the text `va items` reads), case kept, runs of white
  space squashed on both sides. It must occur exactly once (choice: the scoring tool needs one place).
- `due` must occur in the same text, not only in the Span (choice: a time can be said in the next sentence).
- `due` is null or a non-empty string; an empty string is refused (choice: one way to say "none").
- Two Labels of one clip with the same type and the same Span are refused (choice).
- `no_items` true needs an empty `labels` list, and false needs at least one Label.
"""

from __future__ import annotations

import hashlib
import json
import re
import stat
from dataclasses import dataclass, field
from pathlib import Path

from . import records as rec
from .archive import Archive, ArchiveError
from .sampling import FILE_NAME as SAMPLE_NAME
from .sampling import labels_folder

GROUPS = ("development", "test")
TYPES = ("memory", "todo", "memo")
EXPLICIT_VALUES = ("explicit", "vague")
LINE_KEYS = {"id", "transcription", "no_items", "skipped", "labels"}
LABEL_KEYS = {"type", "span", "due", "explicit"}


def file_name(group: str) -> str:
    return f"{group}.jsonl"


def squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


@dataclass
class ValidatedClip:
    record: dict
    labels: list[dict]


@dataclass
class GroupReport:
    group: str
    expected: list[str]  # Record ids of this group in sample.jsonl
    present: bool = False
    labelled: list[str] = field(default_factory=list)
    types: dict[str, int] = field(default_factory=lambda: {name: 0 for name in TYPES})
    explicit_todos: int = 0
    no_items: int = 0
    skipped: int = 0
    problems: list[str] = field(default_factory=list)
    sha256: str | None = None

    @property
    def missing(self) -> list[str]:
        done = set(self.labelled)
        return [rec_id for rec_id in self.expected if rec_id not in done]

    @property
    def complete(self) -> bool:
        return self.present and not self.missing


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def read_sample(archive: Archive) -> dict[str, list[str]]:
    """Record ids per group from labels/sample.jsonl, in file order. ArchiveError when it is missing or bad.

    A test-only sample (`sample --test-only`, ADR 0005 (ak)) gives an empty development list."""
    path = labels_folder(archive) / SAMPLE_NAME
    if not path.is_file() or path.is_symlink():
        raise ArchiveError(f"no sample: {path} is missing (run `voice-archive sample` first)")
    groups: dict[str, list[str]] = {name: [] for name in GROUPS}
    seen: set[str] = set()
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            raise ArchiveError(f"{SAMPLE_NAME} line {number}: not JSON") from None
        rec_id = data.get("id") if isinstance(data, dict) else None
        group = data.get("group") if isinstance(data, dict) else None
        if not isinstance(rec_id, str) or not rec.ID_RE.fullmatch(rec_id) or group not in GROUPS or rec_id in seen:
            raise ArchiveError(f"{SAMPLE_NAME} line {number}: bad id or group")
        seen.add(rec_id)
        groups[group].append(rec_id)
    return groups


def _load_record(archive: Archive, rec_id: str) -> tuple[dict | None, str | None]:
    path = rec.find_record_path(archive, rec_id)
    if path is None:
        return None, "no such Record"
    try:
        record = rec.load_record(path)
    except rec.RecordError:
        return None, "damaged Record"
    if not record["transcriptions"]:
        return None, "the Record has no Transcription"
    if record["id"] != rec_id:
        return None, "wrong Record id"
    return record, None


def _check_label(index: int, label: object, text: str, seen: set) -> list[str]:
    where = f"label {index}"
    if not isinstance(label, dict):
        return [f"{where}: not an object"]
    keys = set(label)
    if keys != LABEL_KEYS:
        extra = len(keys - LABEL_KEYS)
        lack = ", ".join(sorted(LABEL_KEYS - keys))
        return [f"{where}: keys differ (unknown: {extra}; missing: {lack or 'none'})"]
    problems = []
    kind = label["type"]
    if kind not in TYPES:
        problems.append(f"{where}: type is not memory, todo or memo")
    span = label["span"]
    if not isinstance(span, str) or not squash(span):
        problems.append(f"{where}: span is not a non-empty string")
    else:
        found = text.count(squash(span))
        if found == 0:
            problems.append(f"{where}: span is not in the newest Transcription")
        elif found > 1:
            problems.append(f"{where}: span occurs {found} times in the Transcription; make it longer")
        if kind in TYPES:
            key = (kind, squash(span))
            if key in seen:
                problems.append(f"{where}: same type and span as an earlier label")
            seen.add(key)
    due, explicit = label["due"], label["explicit"]
    if kind == "todo":
        if due is not None:
            if not isinstance(due, str) or not squash(due):
                problems.append(f"{where}: due is not null or a non-empty string")
            elif squash(due) not in text:
                problems.append(f"{where}: due is not in the newest Transcription")
        if explicit not in EXPLICIT_VALUES:
            problems.append(f"{where}: explicit is not explicit or vague")
    elif kind in TYPES:
        if due is not None:
            problems.append(f"{where}: due is set on a {kind} (todo only)")
        if explicit is not None:
            problems.append(f"{where}: explicit is set on a {kind} (todo only)")
    return problems


def _check_line(archive: Archive, report: GroupReport, number: int, raw: str) -> ValidatedClip | None:
    def problem(message: str, rec_id: str | None = None) -> None:
        report.problems.append(f"{file_name(report.group)} line {number}{' ' + rec_id if rec_id else ''}: {message}")

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        problem("not JSON")
        return
    if not isinstance(data, dict):
        problem("not an object")
        return
    rec_id = data.get("id")
    if not isinstance(rec_id, str) or not rec.ID_RE.fullmatch(rec_id):
        problem("id is not a Record id")
        return
    if set(data) != LINE_KEYS:
        extra = len(set(data) - LINE_KEYS)
        lack = ", ".join(sorted(LINE_KEYS - set(data)))
        problem(f"keys differ (unknown: {extra}; missing: {lack or 'none'})", rec_id)
        return
    if rec_id not in report.expected:
        problem(f"not a {report.group} clip of the sample", rec_id)
        return
    if rec_id in report.labelled:
        problem("second line for this clip", rec_id)
        return
    report.labelled.append(rec_id)

    record, why = _load_record(archive, rec_id)
    if record is None:
        problem(why, rec_id)
        return
    entry = record["transcriptions"][-1]
    if data["transcription"] != entry["id"]:
        problem("transcription is not the newest Transcription id (stale or wrong)", rec_id)
    skipped = data["skipped"]
    if not _is_int(skipped) or skipped < 0:
        problem("skipped is not a whole number of 0 or more", rec_id)
    else:
        report.skipped += skipped
    labels = data["labels"]
    if not isinstance(labels, list):
        problem("labels is not a list", rec_id)
        return
    no_items = data["no_items"]
    if not isinstance(no_items, bool):
        problem("no_items is not true or false", rec_id)
    elif no_items and labels:
        problem("no_items is true but labels are given", rec_id)
    elif not no_items and not labels:
        problem("no_items is false but no label is given", rec_id)
    elif no_items:
        report.no_items += 1
    text = squash(entry["text"])
    seen: set = set()
    for index, label in enumerate(labels, start=1):
        found = _check_label(index, label, text, seen)
        for message in found:
            problem(message, rec_id)
        if not found:
            report.types[label["type"]] += 1
            if label["type"] == "todo" and label["explicit"] == "explicit":
                report.explicit_todos += 1
    return ValidatedClip(record, labels)


def check_group(archive: Archive, group: str, expected: list[str],
                *, expected_sha256: str | None = None,
                clips: dict[str, ValidatedClip] | None = None) -> GroupReport:
    report = GroupReport(group, expected)
    folder = labels_folder(archive)
    path = folder / file_name(group)
    if not path.exists() and not path.is_symlink():
        return report
    report.present = True  # a link is present too, so the report shows its problem
    if path.is_symlink():
        report.problems.append(f"{file_name(group)}: a symbolic link, refusing")
        return report
    mode = path.stat().st_mode
    if not stat.S_ISREG(mode):
        report.problems.append(f"{file_name(group)}: not a regular file")
        return report
    if stat.S_IMODE(mode) & 0o077:
        report.problems.append(f"{file_name(group)}: mode is not 600 (others can read it)")
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if expected_sha256 is not None and digest != expected_sha256:
        report.problems.append(f"{file_name(group)}: SHA-256 differs from the freeze")
        return report
    try:
        content = data.decode("utf-8")
    except UnicodeDecodeError:
        report.problems.append(f"{file_name(group)}: not UTF-8")
        return report
    for number, raw in enumerate(content.splitlines(), start=1):
        if not raw.strip():
            report.problems.append(f"{file_name(group)} line {number}: empty line")
            continue
        previous = len(report.problems)
        clip = _check_line(archive, report, number, raw)
        if clips is not None and clip is not None and len(report.problems) == previous:
            clips[clip.record["id"]] = clip
    if report.complete and not report.problems:
        report.sha256 = digest
    return report


def check(archive: Archive) -> list[GroupReport]:
    """Check both label files against sample.jsonl. Reads only; ArchiveError when the sample is unusable."""
    folder = labels_folder(archive)
    if folder.is_symlink():
        raise ArchiveError(f"the labels folder is a symbolic link, refusing: {folder}")
    sample = read_sample(archive)
    return [check_group(archive, group, sample[group]) for group in GROUPS]


def report_lines(reports: list[GroupReport]) -> list[str]:
    """Counts and ids only, never text."""
    lines = []
    for r in reports:
        if not r.present and not r.expected:  # a test-only sample (Round 2, ADR 0005 (ak)) has no development clips
            lines.append(f"{r.group}: no {r.group} clips in this sample")
            continue
        if not r.present:
            lines.append(f"{r.group}: {file_name(r.group)} not written yet (0 of {len(r.expected)} clips)")
            continue
        types = ", ".join(f"{name} {r.types[name]}" for name in TYPES)
        lines.append(f"{r.group}: {len(r.labelled)} of {len(r.expected)} clips; labels: {types} "
                     f"(explicit todo {r.explicit_todos}); no items {r.no_items}; skipped {r.skipped}; "
                     f"problems {len(r.problems)}")
        if r.missing:
            lines.append(f"  not labelled: {' '.join(r.missing)}")
        for message in r.problems:
            lines.append(f"  problem: {message}")
        if r.sha256:
            lines.append(f"  sha256 {file_name(r.group)}: {r.sha256} (complete, no problem)")
    return lines


def has_problems(reports: list[GroupReport]) -> bool:
    return any(r.problems for r in reports)
