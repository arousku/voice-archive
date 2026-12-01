"""Whisper text clean-up trial (ADR 0005 amendment 2026-12-02 (m)). The `prepare` step is local; the cloud step is
`scripts/privatemode/send.mjs`; `score` is local again. Text only goes to Privatemode, never audio.

    PYTHONPATH=src .venv/bin/python scripts/cleanup_trial.py prepare rec-... [rec-...]   # local Whisper + payloads
    TEMP=0.2 node scripts/privatemode/send.mjs glm-5.3-flash <dir>/input.json <dir>/answers.json none
    PYTHONPATH=src .venv/bin/python scripts/cleanup_trial.py score <dir>

Directory: <State root>/summary-trials/cl-m/<time>/ (mode 700; files mode 600). Payload ids are `<rec-id>:A` (plain
Whisper text) and `<rec-id>:B` (words with probability below 0.5 marked [word]); the payload holds no Record id,
date or time. The terminal shows ids, counts and WER only, never text.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

from voice_archive import archive as arch, backup_log, benchmark, name_list, wer

THRESHOLD = 0.5
MAX_CHANGE = 0.15
FORMAT = {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}
PROMPT = (
    "The text below is a machine transcript of a Finnish voice note. It may contain wrong words. "
    "Fix only words that are very likely speech-recognition errors. Keep the wording as said: do not change "
    "colloquial Finnish to standard Finnish, do not add, remove or reorder content, do not touch numbers or dates, "
    "keep the punctuation style. Names may be changed only to entries of the Name list.{marks} "
    "Answer with the full corrected text as JSON: {{\"text\": \"...\"}}.")
MARKS = " Words in [brackets] are low-confidence; remove the brackets in the answer."
NAME_BLOCK = "\n\nName list (word: note):\n{entries}"


def private_json(path: Path, data: dict) -> Path:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=1)
    return path


def marked_text(segments) -> str:
    """Segment texts joined as `benchmark.run_text` joins them, low-probability words in [brackets]."""
    parts = []
    for seg in segments:
        words = getattr(seg, "words", None)
        if not words:
            parts.append(seg.text.strip())
            continue
        parts.append("".join(f" [{w.word.strip()}]" if w.probability < THRESHOLD else w.word for w in words).strip())
    return " ".join(p for p in parts if p)


def payload(text: str, names: name_list.NameList, marked: bool) -> dict:
    system = PROMPT.format(marks=MARKS if marked else "")
    entries = name_list.matching_entries(text, names)
    if entries:
        system += NAME_BLOCK.format(entries="\n".join(f"- {e.word}: {e.note}" for e in entries))
    return {"messages": [{"role": "system", "content": system}, {"role": "user", "content": text}], "format": FORMAT}


def guard(original: str, answer, names: name_list.NameList) -> str | None:
    """None when the answer passes, else the reason (the clip then keeps the Whisper text)."""
    if not isinstance(answer, dict) or not isinstance(answer.get("text"), str) or not answer["text"].strip():
        return "bad JSON"
    new = answer["text"]
    if "[" in new or "]" in new:
        return "brackets left"
    old_words, new_words = wer.words(original), wer.words(new)
    if not old_words or wer.edits(old_words, new_words) / len(old_words) > MAX_CHANGE:
        return "more than 15% of the words changed"
    digits = lambda ws: sorted(w for w in ws if re.search(r"\d", w))
    if digits(old_words) != digits(new_words):
        return "a number or date changed"
    old_set = {w.casefold().strip(".,;:!?\"'()") for w in old_words}
    list_words = names.words()
    for w in new_words:
        bare = w.strip(".,;:!?\"'()")
        if bare[:1].isupper() and bare.casefold() not in old_set and not name_list.present(bare, list_words):
            return "a new capitalised word is not on the Name list"
    return None


def prepare(args) -> int:
    archive = arch.open_archive(Path(args.archive))
    clips = benchmark.prepare_clips(archive, args.ids)
    names = name_list.load(archive.root, notice=print)
    if names is None:
        raise arch.ArchiveError("no Name list file in the Archive root")
    from voice_archive import asr_faster_whisper as fw

    config = fw.load_config()
    print(f"settings: model {config.model}, language {config.language}, languages {config.languages}, "
          f"vad_filter {config.vad_filter}, word_timestamps on (as asr.toml otherwise)")
    backend = fw.FasterWhisperBackend(config, notice=print)
    folder = backup_log.state_root() / "summary-trials" / "cl-m" / datetime.now().strftime("%Y%m%d-%H%M%S")
    folder.mkdir(parents=True, mode=0o700)
    payloads, texts = {}, {}
    for clip in clips:
        segments, _info = backend._model.transcribe(
            str(clip.path), language=backend._language(), multilingual=config.multilingual,
            beam_size=config.beam_size, vad_filter=config.vad_filter,
            condition_on_previous_text=config.condition_on_previous_text, word_timestamps=True)
        segments = list(segments)
        plain = " ".join(s.text.strip() for s in segments if s.text.strip())
        marked = marked_text(segments)
        texts[clip.record_id] = {"A": plain, "B": marked}
        payloads[f"{clip.record_id}:A"] = payload(plain, names, False)
        payloads[f"{clip.record_id}:B"] = payload(marked, names, True)
        n_marked = marked.count("[")
        print(f"{clip.record_id}  words {len(plain.split())}  marked {n_marked}")
    blob = json.dumps([p["messages"] for p in payloads.values()])  # the keys stay local; only messages are sent
    leaks = [c.record_id for c in clips if c.record_id in blob]
    if leaks:
        raise arch.ArchiveError(f"payloads hold a Record id: {leaks}")
    private_json(folder / "input.json", payloads)
    private_json(folder / "whisper.json", texts)
    print(f"payloads (mode 600): {folder / 'input.json'}")
    return 0


def score(args) -> int:
    folder = Path(args.dir)
    archive = arch.open_archive(Path(args.archive))
    names = name_list.load(archive.root, notice=print)
    whisper = json.loads((folder / "whisper.json").read_text(encoding="utf-8"))
    answers = json.loads((folder / "answers.json").read_text(encoding="utf-8"))
    clips = {c.record_id: c for c in benchmark.prepare_clips(archive, list(whisper))}
    cleaned = {"A": {}, "B": {}}
    for arm in ("A", "B"):
        rows, reasons = [], {}
        for rec_id, clip in clips.items():
            original = whisper[rec_id]["A"]  # the baseline for both arms is the plain Whisper text
            answer = answers.get(f"{rec_id}:{arm}")
            reason = guard(original, answer, names) if answer is not None else "no answer"
            final = original if reason else answer["text"]
            cleaned[arm][rec_id] = final
            reasons[rec_id] = reason
            if clip.reference is not None:
                rows.append((rec_id, wer.score(clip.reference, original, normalised=True),
                             wer.score(clip.reference, original), wer.score(clip.reference, final, normalised=True),
                             wer.score(clip.reference, final)))
        print(f"arm {arm}: rec-id  norm before -> after   guard")
        for rec_id, n0, s0, n1, s1 in rows:
            print(f"  {rec_id}  {n0.edits}/{n0.words} -> {n1.edits}  {reasons[rec_id] or 'ok'}")
        t = lambda i: wer.total([r[i] for r in rows])
        n0, s0, n1, s1 = t(1), t(2), t(3), t(4)
        rejected = sum(1 for r in reasons.values() if r)
        verdict = "PASS" if n0.edits - n1.edits >= 10 and s1.edits <= s0.edits else "-"
        print(f"arm {arm} TOTAL normalised {n0.edits} -> {n1.edits} of {n0.words} ({n1.rate:.1%}); strict {s0.edits} -> "
              f"{s1.edits}; guard rejected {rejected}/{len(rows)}; {verdict}")
        private_json(folder / f"cleaned-{arm}.json", cleaned[arm])
    print(f"cleaned texts (mode 600, not read by the agent unless approved): {folder}")
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--archive", default=os.environ.get("VOICE_ARCHIVE_ROOT"))
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("prepare").add_argument("ids", nargs="+")
    sub.add_parser("score").add_argument("dir")
    args = parser.parse_args(argv)
    if not args.archive:
        parser.error("no archive root: use --archive or VOICE_ARCHIVE_ROOT")
    try:
        return prepare(args) if args.cmd == "prepare" else score(args)
    except arch.ArchiveError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
