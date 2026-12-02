"""One-pass count for the voice tuning run (ADR 0005 amendment 2026-11-29, voice). An owner helper.

Shows one gist or summary line at a time, with its Span; the owner presses y or n (u = undo, q = quit). It asks
only what the fixed rules need: is each `notes` line untrue, would the owner keep each item of both prompts, and
does the owner prefer the `notes` voice. It does the repeat check (items per clip, old list-off run against the
new `grouped` run) by itself. It prints counts and the rule verdicts only, never a line of text. It reads the two
private reports and writes nothing. The owner runs it; a coding agent never does.

    .venv/bin/python scripts/count_voice.py OLD_REPORT NEW_REPORT
"""
from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TRIAL = REPO / "scripts" / "summary_trial.py"
HEADER = re.compile(r"^(rec-[0-9a-f]{16})  .*  model ")
ITEM = re.compile(r"^\d+\. \[(.+?)\]")


def parse(path):
    blocks, cur, item = [], None, None
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        m = HEADER.match(line)
        if m:
            prompt = re.search(r"  prompt (\w+)", line)
            cur = {"rec": m.group(1), "head": line, "prompt": prompt.group(1) if prompt else None,
                   "gist": None, "gist_dropped": False, "items": [], "unclear": False}
            blocks.append(cur)
            continue
        if cur is None:
            continue
        if line == "text unclear, please listen":
            cur["unclear"] = True
        elif line.startswith("gist (machine-written): "):
            cur["gist"] = line.split(": ", 1)[1]
        elif line.startswith("gist (DROPPED): "):
            cur["gist"], cur["gist_dropped"] = line.split(": ", 1)[1], True
        elif ITEM.match(line):
            item = {"type": ITEM.match(line).group(1), "summary": "", "dropped": False, "span": ""}
            cur["items"].append(item)
        elif item is not None and line.startswith("   summary (machine-written): "):
            item["summary"] = line.split(": ", 1)[1]
        elif item is not None and line.startswith("   summary (DROPPED): "):
            item["summary"], item["dropped"] = line.split(": ", 1)[1], True
        elif item is not None and line.startswith('   span: "'):
            item["span"] = line[len('   span: "'):-1]
    return blocks


def getkey():
    if not sys.stdin.isatty():
        return (sys.stdin.readline().strip() or "q")[0].lower()
    import termios
    import tty
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        return sys.stdin.read(1).lower()
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


def load_trial():
    if str(REPO / "src") not in sys.path:
        sys.path.insert(0, str(REPO / "src"))
    spec = importlib.util.spec_from_file_location("trial", TRIAL)
    trial = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(trial)
    return trial


def main(old_path, new_path, key=getkey, out=print) -> int:
    trial = load_trial()
    old = {b["rec"]: len(b["items"]) for b in parse(old_path) if "name list off" in b["head"]}
    new = parse(new_path)
    order = list(dict.fromkeys(b["rec"] for b in new))
    by = {(b["rec"], b["prompt"]): b for b in new}

    repeat = []
    for rec in order:
        g = by.get((rec, "grouped"))
        n_new = len(g["items"]) if g else 0
        n_old = old.get(rec)
        repeat.append((rec, n_old, n_new, n_old is not None and abs(n_old - n_new) > 1))

    questions = []  # (key, screen, question)
    for c, rec in enumerate(order, 1):
        for prompt in ("grouped", "notes"):
            b = by.get((rec, prompt))
            if b is None or b["unclear"]:
                continue
            where = f"clip {c} of {len(order)}  ·  prompt {prompt}"
            if prompt == "notes" and b["gist"]:
                mark = "  (dropped by the check)" if b["gist_dropped"] else ""
                questions.append(("gist_untrue", f"{where}  ·  gist\n\n  {b['gist']}{mark}",
                                  "Is this gist UNTRUE in any way?"))
            for i, it in enumerate(b["items"], 1):
                mark = "  (dropped by the check)" if it["dropped"] else ""
                screen = (f"{where}  ·  item {i} of {len(b['items'])}  [{it['type']}]\n\n"
                          f"  line: {it['summary']}{mark}\n\n  span: {it['span']}")
                if prompt == "notes":
                    questions.append(("summary_untrue", screen, "Is this line UNTRUE in any way?"))
                questions.append((f"keep_{prompt}", screen, "Would you KEEP this item?"))
    questions.append(("prefer", "All lines done.", "Do you prefer the voice of the notes prompt?"))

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

    count = lambda key: sum(a for (k, _, _), a in zip(questions, answers) if k == key)
    gists, summaries = count("gist_untrue"), count("summary_untrue")
    keep_g, keep_n, prefer = count("keep_grouped"), count("keep_notes"), bool(count("prefer"))
    voice = 0
    for rec in order:
        b = by.get((rec, "notes"))
        if b and not b["unclear"]:
            voice += sum(trial.voice_line(line) for line in [b["gist"] or ""] + [it["summary"] for it in b["items"]])

    for line in verdict(repeat, gists, summaries, voice, keep_g, keep_n, prefer):
        out(line)
    return 0


def verdict(repeat, gists: int, summaries: int, voice: int, keep_g: int, keep_n: int, prefer: bool) -> list[str]:
    """The result lines: counts and the fixed rules of ADR 0005 (voice), never a line of text."""
    lines = ["Voice tuning run result (counts only):", "repeat check, items per clip, old list-off -> new grouped:"]
    for rec, n_old, n_new, bad in repeat:
        lines.append(f"  {rec}  {'-' if n_old is None else n_old} -> {n_new}" + ("  DIFFERS BY MORE THAN 1" if bad else ""))
    total = gists + summaries
    rules = [
        ("rule 1: untrue lines in notes <= 11 (baseline 13)", f"{total} ({gists} gists, {summaries} summaries)", total <= 11),
        ("rule 2: voice lines in notes <= 1", str(voice), voice <= 1),
        ("rule 3: keep notes >= keep grouped - 1", f"notes {keep_n}, grouped {keep_g}", keep_n >= keep_g - 1),
        ("rule 4: owner prefers the notes voice", "yes" if prefer else "no", prefer),
    ]
    lines += [f"{'PASS' if ok else 'FAIL'}  {name}: {value}" for name, value, ok in rules]
    lines.append(f"{'STAYS' if gists <= 1 else 'REMOVED'}  gist (Q13, at most 1 untrue gist in notes): {gists}")
    if any(bad for *_, bad in repeat):
        lines.append("STOP: the repeat check differs; the owner decides before anyone judges.")
    else:
        lines.append("VERDICT: notes is the holdout candidate" if all(ok for *_, ok in rules)
                     else "VERDICT: the voice rule is closed")
    return lines

if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1], sys.argv[2]))
