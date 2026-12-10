"""Aalto Finnish ASR trial (LOG 2026-12-01): transcribe Records with a wav2vec2 CTC model, write the text privately.

    .venv/bin/python scripts/aalto_asr_trial.py rec-0123456789abcdef [rec-... ...] [--model REPO] [--archive P]

--model (ADR 0005 amendment (y)): another Aalto CTC model with no remote code, for example
GetmanY1/wav2vec2-large-ebranch-36l-fi-471k-finetuned; the default stays the 48-layer Transformer of 2026-12-01.
--trust-remote-code runs the model repo's own Python (owner OK per model, after the agent read the code); it needs
--revision, a commit hash, so only the code that was read can run.

Reads the Records and their audio only; writes nothing into the Archive. The text goes to a new mode-600 JSON file
{rec-id: text} in <State root>/summary-trials/, for `summary_trial.py --machine-text --text-file F`.
The terminal shows ids, numbers and normalised WER only (wer.py; against the newest Correction, next to the newest
Transcription), never text. Greedy CTC, no language model, fp16 on CUDA. Needs torch and transformers.
Ollama must hold no model on the GPU (check `ollama ps`).
"""

from __future__ import annotations

import argparse
import json
import os
import resource
import sys
import time
from datetime import datetime
from pathlib import Path

from voice_archive import archive as arch, backup_log, benchmark, records as rec, wer

MODEL = "GetmanY1/wav2vec2-xlarge-48l-fi-471k-finetuned"
CHUNK_S, STRIDE_S = 30, 5  # transformers CTC chunking; the stride overlap is dropped on each side


def file_prefix(model: str) -> str:
    """"aalto" for the default model (as on 2026-12-01), else "aalto-" and the repo name."""
    return "aalto" if model == MODEL else "aalto-" + model.rsplit("/", 1)[-1]


def write_private(texts: dict, prefix: str = "aalto") -> Path:
    folder = benchmark.report_folder(backup_log.state_root() / "summary-trials")
    path = folder / (prefix + "-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".json")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(texts, handle, ensure_ascii=False, indent=1)
    return path


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ids", nargs="+")
    parser.add_argument("--model", default=MODEL, help=f"HF repo of a CTC model (default {MODEL})")
    parser.add_argument("--revision", default=None, help="model repo commit hash")
    parser.add_argument("--trust-remote-code", action="store_true",
                        help="run the repo's own model code (needs --revision)")
    parser.add_argument("--archive", default=os.environ.get("VOICE_ARCHIVE_ROOT"))
    args = parser.parse_args(argv)
    if args.trust_remote_code and not args.revision:
        parser.error("--trust-remote-code needs --revision (the commit hash of the code that was read)")
    if not args.archive:
        parser.error("no archive root: use --archive or VOICE_ARCHIVE_ROOT")
    archive = arch.open_archive(Path(args.archive))

    import torch
    from faster_whisper.audio import decode_audio
    from transformers import AutoModelForCTC, AutoProcessor, pipeline

    start = time.monotonic()
    load = dict(revision=args.revision, trust_remote_code=args.trust_remote_code)
    processor = AutoProcessor.from_pretrained(args.model, **load)
    model = AutoModelForCTC.from_pretrained(args.model, dtype=torch.float16, use_safetensors=True, **load).to("cuda").eval()
    asr = pipeline("automatic-speech-recognition", model=model, tokenizer=processor.tokenizer,
                   feature_extractor=processor.feature_extractor, device="cuda", dtype=torch.float16)
    print(f"model loaded in {time.monotonic() - start:.0f} s; VRAM {torch.cuda.memory_allocated() / 2**30:.2f} GiB")

    texts, aalto_scores, whisper_scores = {}, [], []
    print("rec-id                seconds  run s  lang  words  WER aalto  WER whisper")
    for rec_id in args.ids:
        path = rec.find_record_path(archive, rec_id)
        if path is None:
            print(f"error: no such Record: {rec_id}", file=sys.stderr)
            return 2
        record = rec.load_record(path)
        audio = decode_audio(str(archive.root / record["audio"]["relative_path"]), sampling_rate=16000)
        t0 = time.monotonic()
        with torch.inference_mode():
            text = asr(audio, chunk_length_s=CHUNK_S, stride_length_s=STRIDE_S)["text"].strip()
        texts[rec_id] = text
        lang = record["transcriptions"][-1].get("language") if record["transcriptions"] else None
        a = w = None
        if record["corrections"] and record["transcriptions"]:
            truth = record["corrections"][-1]["text"]
            a = wer.score(truth, text, normalised=True)
            w = wer.score(truth, record["transcriptions"][-1]["text"], normalised=True)
            aalto_scores.append(a)
            whisper_scores.append(w)
        fmt = lambda s: f"{s.edits}/{s.words} {s.rate:.0%}" if s and s.rate is not None else "-"
        print(f"{rec_id}  {len(audio) / 16000:7.1f}  {time.monotonic() - t0:5.1f}  {lang or '-':4}  "
              f"{len(text.split()):5}  {fmt(a):10} {fmt(w)}")
    ta, tw = wer.total(aalto_scores), wer.total(whisper_scores)
    print(f"total normalised WER: Aalto {ta.edits}/{ta.words} {ta.rate:.1%}; Whisper {tw.edits}/{tw.words} {tw.rate:.1%}")
    print(f"peak VRAM {torch.cuda.max_memory_allocated() / 2**30:.2f} GiB; "
          f"peak RSS {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20:.2f} GiB")
    print(f"text file (mode 600, not read by the agent unless approved): {write_private(texts, file_prefix(args.model))}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
