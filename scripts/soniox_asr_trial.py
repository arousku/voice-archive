"""Soniox async ASR trial, arm S of ADR 0005 amendment 2026-12-10 (aa). SENDS AUDIO to Soniox (EU region project):
only under that amendment, and only with --send-audio.

    .venv/bin/python scripts/soniox_asr_trial.py rec-... [rec-...] --send-audio

Reads the Records and their original MP3 files (no conversion); writes nothing into the Archive. The API key comes from
<State root>/soniox.key (an EU project key; mode 600 or stricter, else a hard stop). Host: https://api.eu.soniox.com
only (EU processing and storage). Redirects are refused. Per clip: upload the file (sent as "clip.mp3", not its real
name), create a transcription (model stt-async-v6, language hints fi and cs, no context or terms), poll, read the text,
then always delete the transcription and the file, also after an error; a failed delete is a warning with the id. The
text goes to a new mode-600 JSON file {rec-id: text} in <State root>/summary-trials/. The terminal shows ids, numbers
and normalised WER only; a clip that fails is listed, not retried, and the texts so far are always
saved (exit 3 when a clip failed). --probe-file sends one synthetic file (no Record) and prints the answer text: use it
only with fictional audio.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import stat
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path

from voice_archive import archive as arch, backup_log, benchmark, records as rec, wer

HOST = "https://api.eu.soniox.com"
KEY_FILE = "soniox.key"
MODEL = "stt-async-v6"
LANGUAGE_HINTS = ["fi", "cs"]
_ID = re.compile(r"^[0-9a-fA-F-]{8,64}$")


class TrialError(Exception):
    pass


class FatalError(TrialError):
    """An answer that every later clip would get too (bad key, no route): the run stops."""


def read_key(path: Path) -> str:
    try:
        info = path.stat()
    except OSError:
        raise TrialError(f"no key file: {path} (write the key there, then chmod 600)") from None
    if info.st_mode & (stat.S_IRWXG | stat.S_IRWXO):
        raise TrialError(f"{path} is readable by others: chmod 600 it")
    key = path.read_text(encoding="utf-8").strip()
    if not key:
        raise TrialError(f"{path} is empty")
    return key


def transcription_body(file_id: str) -> dict:
    return {"model": MODEL, "file_id": file_id, "language_hints": LANGUAGE_HINTS}


def multipart(audio: bytes, filename: str) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{filename}\"\r\n"
            f"Content-Type: audio/mpeg\r\n\r\n".encode() + audio + f"\r\n--{boundary}--\r\n".encode())
    return body, f"multipart/form-data; boundary={boundary}"


def _checked_id(answer: dict, what: str) -> str:
    value = answer.get("id")
    if not isinstance(value, str) or not _ID.match(value):
        raise TrialError(f"Soniox gave no usable {what} id")
    return value


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class SonioxClient:
    """The network seam. Tests replace it with a fake that has the same six methods."""

    def __init__(self, key: str, host: str = HOST, poll_seconds: float = 2.0):
        self.key, self.host, self.poll_seconds = key, host, poll_seconds
        self.opener = urllib.request.build_opener(_NoRedirect)

    def _call(self, method: str, path: str, body: bytes | None = None, ctype: str | None = None) -> tuple[int, bytes]:
        headers = {"Authorization": f"Bearer {self.key}"}
        if ctype:
            headers["Content-Type"] = ctype
        request = urllib.request.Request(self.host + path, data=body, method=method, headers=headers)
        for wait in (10, 30, 60, None):
            try:
                with self.opener.open(request, timeout=300) as response:
                    return response.status, response.read()
            except urllib.error.HTTPError as exc:
                if exc.code == 429 and wait is not None:
                    time.sleep(wait)
                    continue
                kind = FatalError if exc.code in (401, 403, 404) else TrialError
                raise kind(f"Soniox answered HTTP {exc.code} to {method}: {exc.read()[:300]!r}") from None
            except urllib.error.URLError as exc:
                raise TrialError(f"cannot reach Soniox: {exc.reason}") from None
        raise TrialError("Soniox answered HTTP 429 four times")

    def upload(self, audio: bytes) -> str:
        body, ctype = multipart(audio, "clip.mp3")
        return _checked_id(json.loads(self._call("POST", "/v1/files", body, ctype)[1]), "file")

    def create(self, file_id: str) -> str:
        body = json.dumps(transcription_body(file_id)).encode("utf-8")
        return _checked_id(json.loads(self._call("POST", "/v1/transcriptions", body, "application/json")[1]),
                           "transcription")

    def wait(self, transcription_id: str, limit_seconds: float = 600) -> dict:
        deadline = time.monotonic() + limit_seconds
        while True:
            job = json.loads(self._call("GET", f"/v1/transcriptions/{transcription_id}")[1])
            if job.get("status") in ("completed", "error"):
                return job
            if time.monotonic() > deadline:
                raise TrialError(f"transcription {transcription_id} not done after {limit_seconds:.0f} s")
            time.sleep(self.poll_seconds)

    def transcript(self, transcription_id: str) -> str:
        return str(json.loads(self._call("GET", f"/v1/transcriptions/{transcription_id}/transcript")[1])
                   .get("text", ""))

    def delete_transcription(self, transcription_id: str) -> bool:
        return self._call("DELETE", f"/v1/transcriptions/{transcription_id}")[0] == 204

    def delete_file(self, file_id: str) -> bool:
        return self._call("DELETE", f"/v1/files/{file_id}")[0] == 204


def _try_delete(action, kind: str, ident: str) -> None:
    try:
        ok = action(ident)
    except TrialError as exc:
        ok = False
        print(f"warning: {exc}", file=sys.stderr)
    if not ok:
        print(f"warning: {kind} {ident} not deleted: delete it in the Soniox Console", file=sys.stderr)


def transcribe(client, audio: bytes) -> tuple[str, float]:
    """Upload, transcribe, read, and always delete the transcription and the file. Returns (text, audio seconds)."""
    file_id = client.upload(audio)
    transcription_id = None
    try:
        transcription_id = client.create(file_id)
        job = client.wait(transcription_id)
        if job.get("status") != "completed":
            raise TrialError(f"transcription {transcription_id} ended as {job.get('status')!r} "
                             f"({job.get('error_type')})")
        text = " ".join(client.transcript(transcription_id).split())
        if not text:
            raise TrialError(f"transcription {transcription_id} holds no text")
        return text, float(job.get("audio_duration_ms") or 0) / 1000
    finally:
        if transcription_id:
            _try_delete(client.delete_transcription, "transcription", transcription_id)
        _try_delete(client.delete_file, "file", file_id)


def write_private(texts: dict) -> Path:
    folder = benchmark.report_folder(backup_log.state_root() / "summary-trials")
    path = folder / ("soniox-" + MODEL + "-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".json")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(texts, handle, ensure_ascii=False, indent=1)
    return path


def run(argv: list[str], client=None, out=print) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ids", nargs="*")
    parser.add_argument("--archive", default=os.environ.get("VOICE_ARCHIVE_ROOT"))
    parser.add_argument("--send-audio", action="store_true", help="required: the audio leaves this machine")
    parser.add_argument("--probe-file", type=Path, help="one synthetic MP3 with fictional speech; prints the answer")
    args = parser.parse_args(argv)
    try:
        if not args.send_audio:
            raise TrialError("this sends audio to Soniox: add --send-audio (only under ADR 0005 (aa))")
        if bool(args.probe_file) == bool(args.ids):
            raise TrialError("give Record ids or --probe-file, not both and not neither")
        if args.probe_file and args.probe_file.suffix.lower() != ".mp3":
            raise TrialError("--probe-file must be an MP3 file")
        if args.ids and not args.archive:
            raise TrialError("no archive root: use --archive or VOICE_ARCHIVE_ROOT")
        client = client or SonioxClient(read_key(backup_log.state_root() / KEY_FILE))
        out(f"model {MODEL}; host {HOST}; language hints {','.join(LANGUAGE_HINTS)}; no context")
        if args.probe_file:
            text, seconds = transcribe(client, args.probe_file.read_bytes())
            out(f"probe audio s {seconds:.1f}; probe text: {text}")
            return 0
        archive = arch.open_archive(Path(args.archive))
        out("rec-id                run s  audio s  words  WER soniox    WER whisper")
        texts, s_scores, whisper_scores, failed = {}, [], [], []
        try:
            for rec_id in args.ids:
                path = rec.find_record_path(archive, rec_id)
                if path is None:
                    raise TrialError(f"no such Record: {rec_id}")
                record = rec.load_record(path)
                audio_path = archive.root / record["audio"]["relative_path"]
                if audio_path.suffix.lower() != ".mp3":
                    raise TrialError(f"{rec_id}: the audio is not MP3 (no conversion in this trial)")
                started = time.monotonic()
                try:
                    text, seconds = transcribe(client, audio_path.read_bytes())
                except FatalError:
                    raise
                except TrialError as exc:
                    failed.append(rec_id)
                    out(f"{rec_id}  error (no retry): {str(exc)[:200]}")
                    continue
                texts[rec_id] = text
                s = w = None
                if record["corrections"] and record["transcriptions"]:
                    truth = record["corrections"][-1]["text"]
                    s = wer.score(truth, text, normalised=True)
                    w = wer.score(truth, record["transcriptions"][-1]["text"], normalised=True)
                    s_scores.append(s)
                    whisper_scores.append(w)
                fmt = lambda x: f"{x.edits}/{x.words} {x.rate:.0%}" if x and x.rate is not None else "-"
                out(f"{rec_id}  {time.monotonic() - started:5.1f}  {seconds:7.1f}  {len(text.split()):5}  "
                    f"{fmt(s):12} {fmt(w)}")
            if s_scores:
                ts, tw = wer.total(s_scores), wer.total(whisper_scores)
                out(f"total normalised WER: Soniox {ts.edits}/{ts.words} {ts.rate:.1%}; "
                    f"Whisper {tw.edits}/{tw.words} {tw.rate:.1%}")
            if failed:
                out(f"failed clips ({len(failed)}): {' '.join(failed)}")
        finally:
            if texts:
                out(f"text file (mode 600): {write_private(texts)}")
        return 3 if failed else 0
    except (TrialError, arch.ArchiveError, rec.RecordError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
