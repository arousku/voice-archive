"""Privatemode Voxtral Mini 3B trial (ADR 0005 amendment 2026-12-02 (l)). SENDS AUDIO to Privatemode: only after the
owner's written approval of that amendment, and only with --send-audio.

    .venv/bin/python scripts/privatemode_asr_trial.py rec-... [rec-...] --send-audio [--model voxtral-mini-3b]

Reads the Records and their audio; writes nothing into the Archive. Builds a manifest {rec-id: audio path}, runs
scripts/privatemode/asr.mjs (JS SDK, attestation, key <State root>/privatemode.key), then prints the normalised WER
against the newest Correction next to the newest Transcription. Text goes to a mode-600 JSON {rec-id: text} in
<State root>/summary-trials/pm-l/, for `summary_trial.py --machine-text --text-file F`. The terminal shows ids,
numbers and WER only. Also prints the total audio minutes first (price: EUR 0.004 per minute).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

from voice_archive import archive as arch, backup_log, records as rec, wer

HELPER = Path(__file__).resolve().parent / "privatemode" / "asr.mjs"
PRICE_PER_MINUTE = 0.004


class TrialError(Exception):
    pass


def node_send(model: str, manifest: Path, output: Path) -> None:
    """The network seam. Tests replace it with a fake that writes the output file."""
    result = subprocess.run(["node", str(HELPER), model, str(manifest), str(output), "--send-audio"],
                            cwd=HELPER.parent, check=False)
    if result.returncode != 0:
        raise TrialError(f"asr.mjs failed with exit code {result.returncode}")


def audio_seconds(path: Path) -> float:
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                             capture_output=True, text=True, check=True).stdout
        return float(out.strip())
    except (OSError, subprocess.CalledProcessError, ValueError):
        return 0.0


def run(argv: list[str], send=node_send, out=print) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ids", nargs="+")
    parser.add_argument("--archive", default=os.environ.get("VOICE_ARCHIVE_ROOT"))
    parser.add_argument("--send-audio", action="store_true", help="required: the audio leaves this machine")
    parser.add_argument("--model", default="voxtral-mini-3b")
    args = parser.parse_args(argv)
    try:
        if not args.send_audio:
            raise TrialError("this sends audio to Privatemode: add --send-audio (only after the owner's decision)")
        if not args.archive:
            raise TrialError("no archive root: use --archive or VOICE_ARCHIVE_ROOT")
        archive = arch.open_archive(Path(args.archive))
        records, manifest, seconds = {}, {}, 0.0
        for rec_id in args.ids:
            path = rec.find_record_path(archive, rec_id)
            if path is None:
                raise TrialError(f"no such Record: {rec_id}")
            records[rec_id] = rec.load_record(path)
            audio = archive.root / records[rec_id]["audio"]["relative_path"]
            manifest[rec_id] = str(audio)
            seconds += audio_seconds(audio)
        out(f"{len(args.ids)} clips, {seconds / 60:.1f} audio minutes, about EUR {seconds / 60 * PRICE_PER_MINUTE:.3f}")
        folder = backup_log.state_root() / "summary-trials" / "pm-l"
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        target = folder / f"{args.model}-{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            manifest_path = Path(tmp) / "manifest.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            send(args.model, manifest_path, target)
        texts = json.loads(target.read_text(encoding="utf-8"))
        out("rec-id                words  WER voxtral   WER whisper")
        vx_scores, whisper_scores = [], []
        fmt = lambda x: f"{x.edits}/{x.words} {x.rate:.0%}" if x and x.rate is not None else "-"
        for rec_id in args.ids:
            text, record, v, w = texts.get(rec_id, ""), records[rec_id], None, None
            if record["corrections"] and record["transcriptions"]:
                truth = record["corrections"][-1]["text"]
                v = wer.score(truth, text, normalised=True)
                w = wer.score(truth, record["transcriptions"][-1]["text"], normalised=True)
                vx_scores.append(v)
                whisper_scores.append(w)
            out(f"{rec_id}  {len(text.split()):5}  {fmt(v):12} {fmt(w)}")
        if vx_scores:
            tv, tw = wer.total(vx_scores), wer.total(whisper_scores)
            out(f"total normalised WER: Voxtral {tv.edits}/{tv.words} {tv.rate:.1%}; "
                f"Whisper {tw.edits}/{tw.words} {tw.rate:.1%}")
        out(f"text file (mode 600): {target}")
        return 0
    except (TrialError, arch.ArchiveError, rec.RecordError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
