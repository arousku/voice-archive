"""Audio preprocessing sweep (plan docs/plans/2026-12-02-audio-preprocessing-sweep.md). Local only: no audio leaves.

    PYTHONPATH=src .venv/bin/python scripts/preprocess_sweep.py rec-... [rec-...] [--variants base,loud] [--archive P]

For each clip and variant: ffmpeg filter into a temporary 16 kHz mono wav (in $TMPDIR, deleted after), then the
production faster-whisper path (`asr.toml`, no per-call overrides), scored against the newest Correction. The terminal
shows ids, counts and WER only, never text. Text goes to one mode-600 JSON {rec-id: text} per variant in
<State root>/summary-trials/sweep-<time>/, for `summary_trial.py --machine-text --text-file F`.
Ollama must hold no model on the GPU (check `ollama ps`).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

from voice_archive import archive as arch, backup_log, benchmark, records as rec, wer

LOUD = "loudnorm=I=-16:TP=-1.5:LRA=11"
FILTERS = {
    "base": None,
    "loud": LOUD,
    "hp": "highpass=f=80," + LOUD,
    "dn": "afftdn=nr=12," + LOUD,
    "hp-dn": "highpass=f=80,afftdn=nr=12," + LOUD,
    "speech": "highpass=f=100,lowpass=f=7000," + LOUD,
}


def ffmpeg_args(src: Path, dst: Path, variant: str) -> list[str]:
    args = ["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vn"]
    if FILTERS[variant]:
        args += ["-af", FILTERS[variant]]
    return args + ["-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(dst)]


def private_json(folder: Path, name: str, data: dict) -> Path:
    path = folder / name
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=1)
    return path


def main(argv: list[str], backend=None, out=print) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ids", nargs="+")
    parser.add_argument("--archive", default=os.environ.get("VOICE_ARCHIVE_ROOT"))
    parser.add_argument("--variants", default=",".join(FILTERS))
    args = parser.parse_args(argv)
    variants = benchmark.parse_list(args.variants, "variants")
    unknown = [v for v in variants if v not in FILTERS]
    if unknown:
        parser.error(f"unknown variant: {', '.join(unknown)} (known: {', '.join(FILTERS)})")
    if not args.archive:
        parser.error("no archive root: use --archive or VOICE_ARCHIVE_ROOT")
    archive = arch.open_archive(Path(args.archive))
    clips = benchmark.prepare_clips(archive, args.ids)
    if backend is None:
        from voice_archive import asr_faster_whisper as fw

        config = fw.load_config()
        out(f"settings: model {config.model}, language {config.language}, languages {config.languages}, "
            f"vad_filter {config.vad_filter}, name_list {config.name_list} (as in asr.toml; no per-call overrides)")
        backend = fw.FasterWhisperBackend(config, notice=out)
    folder = backup_log.state_root() / "summary-trials" / ("sweep-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    folder.mkdir(parents=True, mode=0o700)
    totals = {}
    with tempfile.TemporaryDirectory() as tmp:
        for variant in variants:
            texts, norm_scores, strict_scores, per_clip = {}, [], [], {}
            for clip in clips:
                wav = Path(tmp) / f"{variant}.wav"
                subprocess.run(ffmpeg_args(clip.path, wav, variant), check=True)
                t0 = time.monotonic()
                text = benchmark.run_text(backend.transcribe(wav))
                wav.unlink()
                texts[clip.record_id] = text
                if clip.reference is not None:
                    n = wer.score(clip.reference, text, normalised=True)
                    s = wer.score(clip.reference, text)
                    norm_scores.append(n)
                    strict_scores.append(s)
                    per_clip[clip.record_id] = n.edits
                    out(f"{variant:6} {clip.record_id}  {time.monotonic() - t0:5.1f} s  {n.edits}/{n.words} {n.rate:.0%}")
            tn, ts = wer.total(norm_scores), wer.total(strict_scores)
            totals[variant] = (tn, ts, per_clip)
            out(f"{variant:6} TOTAL normalised {tn.edits}/{tn.words} {tn.rate:.1%}; strict {ts.edits}/{ts.words} {ts.rate:.1%}")
            private_json(folder, f"{variant}.json", texts)
    if "base" in totals:
        base_n, base_s, base_clips = totals["base"]
        out("variant  norm edits  vs base  strict vs base  clips worse by 3+  verdict")
        for variant, (tn, ts, per_clip) in totals.items():
            worse = sum(1 for r, e in per_clip.items() if e - base_clips.get(r, e) >= 3)
            gain, sgain = base_n.edits - tn.edits, base_s.edits - ts.edits
            passed = variant != "base" and gain >= 10 and ts.edits <= base_s.edits and worse <= 3
            out(f"{variant:7} {tn.edits:10}  {-gain:+7}  {-sgain:+13}  {worse:17}  {'PASS' if passed else '-'}")
    out(f"texts (mode 600, not read by the agent unless approved): {folder}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
