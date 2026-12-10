"""Finnish Whisper fine-tune trial (LOG 2026-12-01): run one local CTranslate2 Whisper model on Records, write the
text privately.

    .venv/bin/python scripts/whisper_ft_trial.py --model FOLDER rec-... [rec-...] [--glossary] [--archive P]

FOLDER is a model folder name under <State root>/models (model.bin, tokenizer.json, preprocessor_config.json).
Setup as the slice B baseline: language auto limited to fi,cs, VAD on, beam 5, CUDA float16, no Name list.
Reads the Records and their audio only; writes nothing into the Archive. The text goes to a new mode-600 JSON file
{rec-id: text} in <State root>/summary-trials/, for `summary_trial.py --machine-text --text-file F` and
`text_score.py`. The terminal shows ids, numbers and normalised WER only. Ollama must hold no model on the GPU.
--glossary (ADR 0005 amendment (y), for GAIK revision `glossary`): "Sanasto: <capitalised Name list words>." goes to
the engine as hotwords, and condition_on_previous_text is off, so each window gets exactly that prompt, the form the
model card names. The file name gets "-glossary". --glossary-skip WORD (repeatable) leaves a Name list word out of the
glossary only (owner 2026-12-10: the owner's own name, which the prompt wrote in for "feature"); the Name list file and
the LLM prompt do not change.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

from voice_archive import archive as arch, asr_faster_whisper as fw, backup_log, benchmark, name_list, records as rec, wer


def write_private(texts: dict, prefix: str) -> Path:
    folder = benchmark.report_folder(backup_log.state_root() / "summary-trials")
    path = folder / (prefix + "-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".json")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(texts, handle, ensure_ascii=False, indent=1)
    return path


def glossary_prompt(words: list[str], skip: tuple[str, ...] = ()) -> str:
    """The GAIK card's form: "Sanasto: " and the words, comma-separated, with a full stop."""
    skipped = {w.casefold() for w in skip}
    capitalised = [w for w in words if w[:1].isupper() and w.casefold() not in skipped]
    if not capitalised:
        raise ValueError("the Name list has no capitalised words")
    return "Sanasto: " + ", ".join(capitalised) + "."


def main(argv: list[str], backend_class=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ids", nargs="+")
    parser.add_argument("--model", required=True)
    parser.add_argument("--glossary", action="store_true",
                        help="send 'Sanasto: <capitalised Name list words>.' as hotwords, condition_on_previous_text off")
    parser.add_argument("--glossary-skip", action="append", default=[], metavar="WORD",
                        help="with --glossary: leave this Name list word out of the glossary (repeatable)")
    parser.add_argument("--archive", default=os.environ.get("VOICE_ARCHIVE_ROOT"))
    args = parser.parse_args(argv)
    if args.glossary_skip and not args.glossary:
        parser.error("--glossary-skip needs --glossary")
    if not args.archive:
        parser.error("no archive root: use --archive or VOICE_ARCHIVE_ROOT")
    archive = arch.open_archive(Path(args.archive))
    hotwords = sha256 = None
    if args.glossary:
        names = name_list.load(archive.root)
        if names is None:
            print("error: --glossary needs a Name list file in the Archive root", file=sys.stderr)
            return 2
        missing = [w for w in args.glossary_skip if w.casefold() not in {n.casefold() for n in names.words()}]
        if missing:
            print(f"error: --glossary-skip: {len(missing)} word(s) not in the Name list", file=sys.stderr)
            return 2
        hotwords, sha256 = glossary_prompt(names.words(), tuple(args.glossary_skip)), names.sha256
        print(f"glossary: {hotwords.count(',') + 1} words ({len(args.glossary_skip)} skipped), "
              f"Name list sha256 {sha256[:8]}")
    config = fw.AsrConfig(model=args.model, device="cuda", language="auto", languages=("fi", "cs"),
                          beam_size=5, vad_filter=True, condition_on_previous_text=not args.glossary)
    start = time.monotonic()
    backend = (backend_class or fw.FasterWhisperBackend)(config, hotwords=hotwords, name_list_sha256=sha256)
    print(f"model {args.model} loaded in {time.monotonic() - start:.0f} s on {backend.device}/{backend.compute_type}")
    texts, ft_scores, whisper_scores = {}, [], []
    print("rec-id                run s  lang  words  WER model   WER whisper")
    for rec_id in args.ids:
        path = rec.find_record_path(archive, rec_id)
        if path is None:
            print(f"error: no such Record: {rec_id}", file=sys.stderr)
            return 2
        record = rec.load_record(path)
        t0 = time.monotonic()
        segments = backend.transcribe(archive.root / record["audio"]["relative_path"])
        text = benchmark.run_text(segments)
        texts[rec_id] = text
        a = w = None
        if record["corrections"] and record["transcriptions"]:
            truth = record["corrections"][-1]["text"]
            a = wer.score(truth, text, normalised=True)
            w = wer.score(truth, record["transcriptions"][-1]["text"], normalised=True)
            ft_scores.append(a)
            whisper_scores.append(w)
        fmt = lambda s: f"{s.edits}/{s.words} {s.rate:.0%}" if s and s.rate is not None else "-"
        print(f"{rec_id}  {time.monotonic() - t0:5.1f}  {backend.last_language[0] or '-':4}  {len(text.split()):5}  "
              f"{fmt(a):10} {fmt(w)}")
    if ft_scores:
        ta, tw = wer.total(ft_scores), wer.total(whisper_scores)
        print(f"total normalised WER: {args.model} {ta.edits}/{ta.words} {ta.rate:.1%}; "
              f"Whisper {tw.edits}/{tw.words} {tw.rate:.1%}")
    print(f"text file (mode 600): {write_private(texts, args.model + ('-glossary' if args.glossary else '') + ('-skip' if args.glossary_skip else ''))}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
