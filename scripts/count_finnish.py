"""One-pass owner count for the Finnish line trial (owner grilling 2026-11-30, after the holdout). An owner helper.

Reads the private report of `--prompt notes,notes_fi` on the 7 tuning clips. Shows one `notes_fi` summary line at a
time, with its Span; the owner presses y or n (u = undo, q = quit). Then it asks whether the owner prefers the
Finnish lines to items with type and span only. Fixed rule: at most 1 untrue Finnish line, and the owner prefers
them; a pass keeps Finnish summary lines, a fail gives type and span only. It prints counts and the verdict only,
never a line of text, and writes nothing. The owner runs it; a coding agent never does.

    .venv/bin/python scripts/count_finnish.py REPORT
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("count_voice", REPO / "scripts" / "count_voice.py")
count_voice = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(count_voice)


def main(path, key=count_voice.getkey, out=print) -> int:
    blocks = count_voice.parse(path)
    order = list(dict.fromkeys(b["rec"] for b in blocks))
    by = {(b["rec"], b["prompt"]): b for b in blocks}
    if not any(prompt == "notes_fi" for _, prompt in by):
        out("no notes_fi part in this report, nothing counted")
        return 1

    questions = []  # (key, screen, question)
    for c, rec in enumerate(order, 1):
        b = by.get((rec, "notes_fi"))
        if b is None or b["unclear"]:
            continue
        for i, it in enumerate(b["items"], 1):
            mark = "  (dropped by the check)" if it["dropped"] else ""
            screen = (f"clip {c} of {len(order)}  ·  item {i} of {len(b['items'])}  [{it['type']}]\n\n"
                      f"  line: {it['summary']}{mark}\n\n  span: {it['span']}")
            questions.append(("untrue", screen, "Is this line UNTRUE in any way?"))
    questions.append(("prefer", "All lines done.",
                      "Do you prefer these Finnish lines to items with type and span only?"))

    answers, i = [None] * len(questions), 0
    while i < len(questions):
        _, screen, question = questions[i]
        out(f"\033[2J\033[Hquestion {i + 1} of {len(questions)}\n\n{screen}\n\n{question}   "
            "y / n   (u = undo, q = quit)", end="", flush=True)
        k = key()
        if k in ("q", "\x03"):
            out("\nquit, nothing counted")
            return 1
        if k == "u":
            i = max(0, i - 1)
        elif k in ("y", "n"):
            answers[i] = k == "y"
            i += 1
    out("\033[2J\033[H", end="")

    untrue = sum(a for (k, _, _), a in zip(questions, answers) if k == "untrue")
    lines = sum(1 for k, _, _ in questions if k == "untrue")
    prefer = answers[-1]
    items = [(rec, len(by[(rec, "notes")]["items"]) if (rec, "notes") in by else None,
              len(by[(rec, "notes_fi")]["items"]) if (rec, "notes_fi") in by else None) for rec in order]
    for line in verdict(items, untrue, lines, prefer):
        out(line)
    return 0


def verdict(items, untrue: int, lines: int, prefer: bool) -> list[str]:
    """The result lines: counts and the fixed rule, never a line of text."""
    out = ["Finnish line trial result (counts only):", "items per clip, notes -> notes_fi:"]
    for rec, n_notes, n_fi in items:
        out.append(f"  {rec}  {'-' if n_notes is None else n_notes} -> {'-' if n_fi is None else n_fi}")
    rules = [("rule 1: untrue Finnish lines <= 1", f"{untrue} of {lines}", untrue <= 1),
             ("rule 2: owner prefers Finnish lines to type and span only", "yes" if prefer else "no", prefer)]
    out += [f"{'PASS' if ok else 'FAIL'}  {name}: {value}" for name, value, ok in rules]
    out.append("VERDICT: Finnish summary lines stay" if all(ok for *_, ok in rules)
               else "VERDICT: items show type and span only")
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
