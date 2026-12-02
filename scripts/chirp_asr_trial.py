"""Google Cloud Speech-to-Text V2 Chirp 3 trial (ADR 0005 amendment 2026-12-01 (g)). SENDS AUDIO to Google: only after
the owner's written approval of that amendment, and only with --send-audio.

    .venv/bin/python scripts/chirp_asr_trial.py rec-... [rec-...] --send-audio [--vocab]

Reads the Records and their audio; writes nothing into the Archive. Credentials: <State root>/google.key (mode 600 or
stricter, else a hard stop): line 1 = an OAuth access token (valid about 1 hour; make it in Cloud Shell with
`gcloud auth print-access-token`), line 2 = the Google Cloud project id. Endpoint: https://eu-speech.googleapis.com,
location `eu`, implicit recognizer `_`, model `chirp_3`, language fi-FI. Synchronous recognize takes under 60 s, so
ffmpeg turns each clip into 16 kHz mono FLAC pieces of 55 s at most; the texts are joined with a space. With --vocab the
capitalised Name list words go in as an inline phrase set (Chirp 3 ignores boost). Google does not log audio by default;
the script never opts in. The text goes to a new mode-600 JSON file {rec-id: text} in <State root>/summary-trials/, for
`summary_trial.py --machine-text --text-file F`. The terminal shows ids, numbers and normalised WER only.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

from voice_archive import archive as arch, backup_log, benchmark, name_list, records as rec, wer

HOST = "https://eu-speech.googleapis.com"
LOCATION = "eu"
KEY_FILE = "google.key"
CHUNK_SECONDS = 55


class TrialError(Exception):
    pass


def read_credentials(path: Path) -> tuple[str, str]:
    try:
        info = path.stat()
    except OSError:
        raise TrialError(f"no key file: {path} (line 1 access token, line 2 project id; chmod 600)") from None
    if info.st_mode & (stat.S_IRWXG | stat.S_IRWXO):
        raise TrialError(f"{path} is readable by others: chmod 600 it")
    lines = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if len(lines) != 2:
        raise TrialError(f"{path} must hold two lines: the access token, then the project id")
    return lines[0], lines[1]


def split_audio(audio_path: Path) -> list[bytes]:
    """16 kHz mono FLAC pieces of CHUNK_SECONDS at most (ffmpeg). Each piece fits one synchronous request."""
    with tempfile.TemporaryDirectory() as tmp:
        pattern = str(Path(tmp) / "piece-%03d.flac")
        result = subprocess.run(
            ["ffmpeg", "-nostdin", "-v", "error", "-i", str(audio_path), "-ac", "1", "-ar", "16000",
             "-f", "segment", "-segment_time", str(CHUNK_SECONDS), "-c:a", "flac", pattern],
            capture_output=True, text=True)
        if result.returncode != 0:
            raise TrialError(f"ffmpeg failed: {result.stderr[:200]}")
        pieces = sorted(Path(tmp).glob("piece-*.flac"))
        if not pieces:
            raise TrialError("ffmpeg made no audio")
        return [piece.read_bytes() for piece in pieces]


def request_body(audio: bytes, words: list[str]) -> dict:
    config = {"autoDecodingConfig": {}, "languageCodes": ["fi-FI"], "model": "chirp_3",
              "features": {"enableAutomaticPunctuation": True}}
    if words:
        config["adaptation"] = {"phraseSets": [{"inlinePhraseSet": {"phrases": [{"value": w} for w in words]}}]}
    return {"config": config, "content": base64.b64encode(audio).decode("ascii")}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class ChirpClient:
    """The network seam. Tests replace it with a fake that has the same method."""

    def __init__(self, token: str, project: str, host: str = HOST):
        self.token, self.project, self.host = token, project, host
        self.opener = urllib.request.build_opener(_NoRedirect)

    def recognize(self, audio: bytes, words: list[str]) -> str:
        url = f"{self.host}/v2/projects/{self.project}/locations/{LOCATION}/recognizers/_:recognize"
        request = urllib.request.Request(
            url, data=json.dumps(request_body(audio, words)).encode(), method="POST",
            headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"})
        for wait in (10, 30, 60, None):
            try:
                with self.opener.open(request, timeout=300) as response:
                    answer = json.loads(response.read())
                break
            except urllib.error.HTTPError as exc:
                if exc.code == 429 and wait is not None:
                    time.sleep(wait)
                    continue
                raise TrialError(f"Google answered HTTP {exc.code}: {exc.read()[:300]!r}") from None
            except urllib.error.URLError as exc:
                raise TrialError(f"cannot reach Google: {exc.reason}") from None
        else:
            raise TrialError("Google answered HTTP 429 four times")
        parts = [r["alternatives"][0]["transcript"] for r in answer.get("results", []) if r.get("alternatives")]
        return " ".join(" ".join(parts).split())


def write_private(texts: dict) -> Path:
    folder = benchmark.report_folder(backup_log.state_root() / "summary-trials")
    path = folder / ("chirp3-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".json")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(texts, handle, ensure_ascii=False, indent=1)
    return path


def run(argv: list[str], client=None, out=print) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ids", nargs="+")
    parser.add_argument("--archive", default=os.environ.get("VOICE_ARCHIVE_ROOT"))
    parser.add_argument("--send-audio", action="store_true", help="required: the audio leaves this machine")
    parser.add_argument("--vocab", action="store_true", help="send the capitalised Name list words as phrases")
    args = parser.parse_args(argv)
    try:
        if not args.send_audio:
            raise TrialError("this sends audio to Google: add --send-audio (only after the owner's decision)")
        if not args.archive:
            raise TrialError("no archive root: use --archive or VOICE_ARCHIVE_ROOT")
        archive = arch.open_archive(Path(args.archive))
        words = []
        if args.vocab:
            names = name_list.load(archive.root, notice=out)
            if names is None:
                raise TrialError("--vocab needs a Name list file in the Archive root")
            words = [w for w in names.words() if w[:1].isupper()]
        if client is None:
            token, project = read_credentials(backup_log.state_root() / KEY_FILE)
            client = ChirpClient(token, project)
        out(f"chirp_3, location {LOCATION}; vocab: {len(words)} words" if words else f"chirp_3, location {LOCATION}; vocab: off")
        out("rec-id                pieces  run s  words  WER chirp    WER whisper")
        texts, ch_scores, whisper_scores = {}, [], []
        for rec_id in args.ids:
            path = rec.find_record_path(archive, rec_id)
            if path is None:
                raise TrialError(f"no such Record: {rec_id}")
            record = rec.load_record(path)
            audio_path = archive.root / record["audio"]["relative_path"]
            started = time.monotonic()
            pieces = split_audio(audio_path)
            text = " ".join(client.recognize(piece, words) for piece in pieces).strip()
            texts[rec_id] = text
            c = w = None
            if record["corrections"] and record["transcriptions"]:
                truth = record["corrections"][-1]["text"]
                c = wer.score(truth, text, normalised=True)
                w = wer.score(truth, record["transcriptions"][-1]["text"], normalised=True)
                ch_scores.append(c)
                whisper_scores.append(w)
            fmt = lambda x: f"{x.edits}/{x.words} {x.rate:.0%}" if x and x.rate is not None else "-"
            out(f"{rec_id}  {len(pieces):6}  {time.monotonic() - started:5.1f}  {len(text.split()):5}  {fmt(c):11} {fmt(w)}")
        if ch_scores:
            tc, tw = wer.total(ch_scores), wer.total(whisper_scores)
            out(f"total normalised WER: Chirp 3 {tc.edits}/{tc.words} {tc.rate:.1%}; "
                f"Whisper {tw.edits}/{tw.words} {tw.rate:.1%}")
        out(f"text file (mode 600): {write_private(texts)}")
        return 0
    except (TrialError, arch.ArchiveError, rec.RecordError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
