"""Score trial text files against the Corrections (LOG 2026-12-01): normalised WER and name hits, no text shown.

    .venv/bin/python scripts/text_score.py FILE.json [FILE.json ...] --names Sade,Markéta,Kasper,Maya [--archive P]

Each FILE is a {rec-id: text} JSON from a trial script. The newest Transcription of each Record (Whisper) is
scored as the first column. Name hits: per name, occurrences in the Correction that the text also has (a word
that starts with the name, case-sensitive, accents ignored), as found/total; "+n" = extra occurrences.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

from voice_archive import archive as arch, records as rec, wer


def fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def name_count(text: str, name: str) -> int:
    key = fold(name)
    return sum(1 for word in re.findall(r"\w+", fold(text)) if word.startswith(key))


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("files", nargs="+")
    parser.add_argument("--names", required=True)
    parser.add_argument("--archive", default=os.environ.get("VOICE_ARCHIVE_ROOT"))
    args = parser.parse_args(argv)
    if not args.archive:
        parser.error("no archive root: use --archive or VOICE_ARCHIVE_ROOT")
    archive = arch.open_archive(Path(args.archive))
    names = [n.strip() for n in args.names.split(",") if n.strip()]
    sources = {"whisper": None} | {Path(f).stem: json.loads(Path(f).read_text(encoding="utf-8")) for f in args.files}
    ids = list(next(iter(v for v in sources.values() if v is not None)))
    scores = {s: [] for s in sources}
    hits = {s: {n: [0, 0, 0] for n in names} for s in sources}
    for rec_id in ids:
        record = rec.load_record(rec.find_record_path(archive, rec_id))
        if not record["corrections"]:
            continue
        truth = record["corrections"][-1]["text"]
        for source, texts in sources.items():
            text = record["transcriptions"][-1]["text"] if texts is None else texts.get(rec_id, "")
            scores[source].append(wer.score(truth, text, normalised=True))
            for n in names:
                r, h = name_count(truth, n), name_count(text, n)
                hits[source][n][0] += min(r, h)
                hits[source][n][1] += r
                hits[source][n][2] += max(0, h - r)
    width = max(len(s) for s in sources)
    print(f"{'source':{width}}  WER norm          " + "  ".join(f"{n:10}" for n in names))
    for source in sources:
        t = wer.total(scores[source])
        cells = [f"{f}/{tot}" + (f" +{x}" if x else "") for f, tot, x in hits[source].values()]
        print(f"{source:{width}}  {t.edits}/{t.words} {t.rate:6.1%}    " + "  ".join(f"{c:10}" for c in cells))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
