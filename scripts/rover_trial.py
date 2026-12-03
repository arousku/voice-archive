"""ROVER word vote over three ASR text files (plan docs/plans/2026-12-03-rover-trial.md). Local only.

    PYTHONPATH=src .venv/bin/python scripts/rover_trial.py --arm-files PIVOT,F2,F3 [--archive P]

Each file is a {rec-id: text} JSON from an earlier trial. The terminal shows ids, counts and totals only, never
text. The voted text goes to a mode-600 JSON in a new <State root>/summary-trials/rover-<time>/ folder.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path

from voice_archive import archive as arch, backup_log, records as rec, wer

BASE = (150, 162, 498)  # the pivot's normalised edits, strict edits and words (sweep `base`)
MAX_NORMALISED = 140
MAX_STRICT = 162


def tokens(text: str) -> list[tuple[str, str]]:
    """(surface word, key) pairs. A word of punctuation only has no key and is dropped."""
    pairs = ((word, wer.words(word, True)) for word in wer.words(text))
    return [(word, key[0]) for word, key in pairs if key]


def align(pivot: list[str], other: list[str]) -> tuple[list[int | None], list[list[int]]]:
    """Per pivot word the index of the aligned other word (None: deleted); per gap the inserted indices."""
    cost = [[i + j if not i or not j else 0 for j in range(len(other) + 1)] for i in range(len(pivot) + 1)]
    for i in range(1, len(pivot) + 1):
        for j in range(1, len(other) + 1):
            cost[i][j] = min(cost[i - 1][j - 1] + (pivot[i - 1] != other[j - 1]),
                             cost[i - 1][j] + 1, cost[i][j - 1] + 1)
    slots: list[int | None] = [None] * len(pivot)
    gaps: list[list[int]] = [[] for _ in range(len(pivot) + 1)]
    i, j = len(pivot), len(other)
    while i or j:  # first choice that keeps the smallest cost: diagonal, deletion, insertion
        if i and j and cost[i][j] == cost[i - 1][j - 1] + (pivot[i - 1] != other[j - 1]):
            i, j = i - 1, j - 1
            slots[i] = j
        elif i and cost[i][j] == cost[i - 1][j] + 1:
            i -= 1
        else:
            j -= 1
            gaps[i].insert(0, j)
    return slots, gaps


def common(first: list[str], second: list[str]) -> list[int]:
    """Indices into `first` of the longest common subsequence, with the same backtrace order as `align`."""
    size = [[0] * (len(second) + 1) for _ in range(len(first) + 1)]
    for i in range(1, len(first) + 1):
        for j in range(1, len(second) + 1):
            size[i][j] = (size[i - 1][j - 1] + 1 if first[i - 1] == second[j - 1]
                          else max(size[i - 1][j], size[i][j - 1]))
    kept: list[int] = []
    i, j = len(first), len(second)
    while i and j:
        if first[i - 1] == second[j - 1] and size[i][j] == size[i - 1][j - 1] + 1:
            i, j = i - 1, j - 1
            kept.insert(0, i)
        elif size[i][j] == size[i - 1][j]:
            i -= 1
        else:
            j -= 1
    return kept


def vote(pivot_text: str, second_text: str, third_text: str) -> str:
    pivot, second, third = tokens(pivot_text), tokens(second_text), tokens(third_text)
    keys = [key for _, key in pivot]
    slots2, gaps2 = align(keys, [key for _, key in second])
    slots3, gaps3 = align(keys, [key for _, key in third])
    output: list[str] = []
    for i in range(len(pivot) + 1):
        inserted2 = [second[j] for j in gaps2[i]]
        inserted3 = [third[j][1] for j in gaps3[i]]
        output += [inserted2[k][0] for k in common([key for _, key in inserted2], inserted3)]
        if i == len(pivot):
            break
        a = None if slots2[i] is None else second[slots2[i]]
        b = None if slots3[i] is None else third[slots3[i]]
        key_a, key_b = a and a[1], b and b[1]
        if key_a == key_b and key_a != keys[i]:  # both others outvote the pivot
            if a is not None:
                output.append(a[0])
        else:
            output.append(pivot[i][0])
    return " ".join(output)


def load_texts(path: str) -> dict[str, str]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not all(isinstance(v, str) for v in data.values()):
        raise ValueError(f"not a {{rec-id: text}} file: {path}")
    return data


def private_json(path: Path, data: dict) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=1)


def main(argv: list[str], out=print, base=BASE) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--arm-files", required=True, help="PIVOT,F2,F3")
    parser.add_argument("--archive", default=os.environ.get("VOICE_ARCHIVE_ROOT"))
    args = parser.parse_args(argv)
    files = [f for f in args.arm_files.split(",") if f]
    if len(files) != 3:
        parser.error("--arm-files needs exactly three files")
    if not args.archive:
        parser.error("no archive root: use --archive or VOICE_ARCHIVE_ROOT")
    sources = [load_texts(f) for f in files]
    ids = list(sources[0])
    differing = sorted(set(ids) ^ set(sources[1]) | set(ids) ^ set(sources[2]))
    if differing:
        out(f"stopped: the files do not hold the same ids: {', '.join(differing)}")
        return 1
    archive = arch.open_archive(Path(args.archive))
    references = {}
    for rec_id in ids:
        path = rec.find_record_path(archive, rec_id)
        if path is None:
            out(f"stopped: no Record {rec_id}")
            return 1
        corrections = rec.load_record(path)["corrections"]
        references[rec_id] = corrections[-1]["text"] if corrections else None
    voted = {rec_id: vote(*(source[rec_id] for source in sources)) for rec_id in ids}

    # identity: the pivot voted with itself, so only the tokenising changes it. Not part of the verdict.
    identity = {rec_id: vote(*[sources[0][rec_id]] * 3) for rec_id in ids}
    names = ["pivot", "second", "third", "identity", "voted"]
    scores = {name: ([], []) for name in names}  # normalised, strict
    for rec_id in ids:
        if references[rec_id] is None:
            out(f"{rec_id}  no Correction, not scored")
            continue
        cells = []
        for name, texts in zip(names, [*sources, identity, voted]):
            n = wer.score(references[rec_id], texts[rec_id], normalised=True)
            s = wer.score(references[rec_id], texts[rec_id])
            scores[name][0].append(n)
            scores[name][1].append(s)
            cells.append(f"{name} {n.edits}/{s.edits}")
        out(f"{rec_id}  {n.words} words; norm/strict edits: {', '.join(cells)}")
    totals = {name: (wer.total(n), wer.total(s)) for name, (n, s) in scores.items()}
    for name, (n, s) in totals.items():
        out(f"TOTAL {name:8}  normalised {n.edits}/{n.words}; strict {s.edits}/{s.words}")
    pivot_n, pivot_s = totals["pivot"]
    voted_n, voted_s = totals["voted"]
    if (pivot_n.edits, pivot_s.edits, pivot_n.words) != base:
        out(f"NO VERDICT: the pivot must give {base[0]} normalised and {base[1]} strict edits over {base[2]} words")
    else:
        passed = voted_n.edits <= MAX_NORMALISED and voted_s.edits <= MAX_STRICT
        out(f"{'PASS' if passed else 'FAIL'} (rule: normalised <= {MAX_NORMALISED}, strict <= {MAX_STRICT})")

    folder = backup_log.state_root() / "summary-trials" / ("rover-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    folder.mkdir(parents=True, mode=0o700)
    private_json(folder / "voted.json", voted)
    out(f"voted text (mode 600): {folder / 'voted.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
