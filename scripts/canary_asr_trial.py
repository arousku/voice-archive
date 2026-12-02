"""Canary-1B-v2 local trial (LOG 2026-12-02): transcribe Records with onnx-asr, write the text privately. Local only.

    PYTHONPATH=src ~/.cache/va-canary-venv/bin/python scripts/canary_asr_trial.py rec-... [rec-...] [--archive P]

Own venv (onnx-asr[gpu,hub], outside the repo). Reads the Records and their audio only; writes nothing into the
Archive. The text goes to a new mode-600 JSON file {rec-id: text} in <State root>/summary-trials/, for
`summary_trial.py --machine-text --text-file F`. The terminal shows ids, numbers and normalised WER only (against the
newest Correction, next to the newest Transcription), never text. Model `nemo-canary-1b-v2`, language fi,
punctuation and capitals on, Silero VAD splits long audio into pieces of at most 30 s. Ollama must hold no model on
the GPU (check `ollama ps`).
"""

from __future__ import annotations

import argparse
import json
import os
import resource
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np

from voice_archive import archive as arch, backup_log, benchmark, records as rec, wer

MODEL = "nemo-canary-1b-v2"
MODEL_DIR = Path.home() / ".cache" / "va-canary-model"  # istupakov/canary-1b-v2-onnx in a plain folder (the HF cache symlinks break onnxruntime)


def decode(path: Path) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32)


def write_private(texts: dict) -> Path:
    folder = benchmark.report_folder(backup_log.state_root() / "summary-trials")
    path = folder / ("canary-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".json")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(texts, handle, ensure_ascii=False, indent=1)
    return path


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ids", nargs="+")
    parser.add_argument("--archive", default=os.environ.get("VOICE_ARCHIVE_ROOT"))
    parser.add_argument("--gpu", action="store_true", help="CUDA provider (needs CUDA 13 and cuDNN 9 libraries; else onnxruntime falls back to CPU without notice)")
    args = parser.parse_args(argv)
    if not args.archive:
        parser.error("no archive root: use --archive or VOICE_ARCHIVE_ROOT")
    archive = arch.open_archive(Path(args.archive))

    import onnx_asr

    providers = ["CUDAExecutionProvider", "CPUExecutionProvider"] if args.gpu else ["CPUExecutionProvider"]
    start = time.monotonic()
    model = onnx_asr.load_model(MODEL, MODEL_DIR, providers=providers)
    vad = onnx_asr.load_vad("silero", providers=["CPUExecutionProvider"])
    asr = model.with_vad(vad, max_speech_duration_s=30)
    print(f"model loaded in {time.monotonic() - start:.0f} s; providers {providers[0]}")

    texts, canary_scores, whisper_scores = {}, [], []
    print("rec-id                seconds  run s  words  WER canary  WER whisper")
    for rec_id in args.ids:
        path = rec.find_record_path(archive, rec_id)
        if path is None:
            print(f"error: no such Record: {rec_id}", file=sys.stderr)
            return 2
        record = rec.load_record(path)
        audio = decode(archive.root / record["audio"]["relative_path"])
        t0 = time.monotonic()
        pieces = asr.recognize(audio, language="fi", target_language="fi", pnc="pnc")
        text = " ".join(" ".join(p.text.split()) for p in pieces if p.text.strip())
        texts[rec_id] = text
        c = w = None
        if record["corrections"] and record["transcriptions"]:
            truth = record["corrections"][-1]["text"]
            c = wer.score(truth, text, normalised=True)
            w = wer.score(truth, record["transcriptions"][-1]["text"], normalised=True)
            canary_scores.append(c)
            whisper_scores.append(w)
        fmt = lambda s: f"{s.edits}/{s.words} {s.rate:.0%}" if s and s.rate is not None else "-"
        print(f"{rec_id}  {len(audio) / 16000:7.1f}  {time.monotonic() - t0:5.1f}  {len(text.split()):5}  "
              f"{fmt(c):10} {fmt(w)}")
    if canary_scores:
        tc, tw = wer.total(canary_scores), wer.total(whisper_scores)
        print(f"total normalised WER: Canary {tc.edits}/{tc.words} {tc.rate:.1%}; "
              f"Whisper {tw.edits}/{tw.words} {tw.rate:.1%}")
    print(f"peak RSS {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20:.2f} GiB")
    print(f"text file (mode 600, not read by the agent unless approved): {write_private(texts)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
