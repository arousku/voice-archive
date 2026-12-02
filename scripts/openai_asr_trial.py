"""OpenAI gpt-4o-transcribe trial (ADR 0005 amendment 2026-12-01 (h)). SENDS AUDIO to OpenAI: only after the owner's
written approval of that amendment, and only with --send-audio.

    .venv/bin/python scripts/openai_asr_trial.py rec-... [rec-...] --send-audio [--vocab] [--model gpt-4o-transcribe]

Reads the Records and their audio; writes nothing into the Archive. The API key comes from <State root>/openai.key
(mode 600 or stricter, else a hard stop). Host: https://api.openai.com (the default endpoint: the audio is processed in
the US; the EU endpoint needs OpenAI's approval, ADR 0005 (h)). Per clip: one synchronous POST
/v1/audio/transcriptions (language fi; with --vocab the capitalised Name list words go in the `prompt` field). The API
keeps no job to delete. The text goes to a new mode-600 JSON file {rec-id: text} in <State root>/summary-trials/, for
`summary_trial.py --machine-text --text-file F`. The terminal shows ids, numbers and normalised WER only.
"""

from __future__ import annotations

import argparse
import json
import os
import stat
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path

from voice_archive import archive as arch, backup_log, benchmark, name_list, records as rec, wer

HOST = "https://api.openai.com"
KEY_FILE = "openai.key"
DEFAULT_MODEL = "gpt-4o-transcribe"


class TrialError(Exception):
    pass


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


def prompt_text(words: list[str]) -> str:
    return "Nimiä ja sanoja: " + ", ".join(words) + "." if words else ""


def multipart(audio: bytes, filename: str, fields: list[tuple[str, str]]) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    parts = [f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{filename}\"\r\n"
             f"Content-Type: application/octet-stream\r\n\r\n".encode() + audio + b"\r\n"]
    for name, value in fields:
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode())
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def form_fields(model: str, words: list[str]) -> list[tuple[str, str]]:
    fields = [("model", model), ("language", "fi"), ("response_format", "json")]
    if words:
        fields.append(("prompt", prompt_text(words)))
    return fields


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class OpenAIClient:
    """The network seam. Tests replace it with a fake that has the same method."""

    def __init__(self, key: str, host: str = HOST):
        self.key, self.host = key, host
        self.opener = urllib.request.build_opener(_NoRedirect)

    def transcribe(self, audio: bytes, filename: str, fields: list[tuple[str, str]]) -> dict:
        body, ctype = multipart(audio, filename, fields)
        request = urllib.request.Request(
            self.host + "/v1/audio/transcriptions", data=body, method="POST",
            headers={"Authorization": f"Bearer {self.key}", "Content-Type": ctype})
        for wait in (10, 30, 60, None):
            try:
                with self.opener.open(request, timeout=300) as response:
                    return json.loads(response.read())
            except urllib.error.HTTPError as exc:
                if exc.code == 429 and wait is not None:
                    time.sleep(wait)
                    continue
                raise TrialError(f"OpenAI answered HTTP {exc.code}: {exc.read()[:300]!r}") from None
            except urllib.error.URLError as exc:
                raise TrialError(f"cannot reach OpenAI: {exc.reason}") from None
        raise TrialError("OpenAI answered HTTP 429 four times")


def write_private(texts: dict, model: str) -> Path:
    folder = benchmark.report_folder(backup_log.state_root() / "summary-trials")
    path = folder / (model + "-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".json")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(texts, handle, ensure_ascii=False, indent=1)
    return path


def run(argv: list[str], client=None, out=print) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ids", nargs="+")
    parser.add_argument("--archive", default=os.environ.get("VOICE_ARCHIVE_ROOT"))
    parser.add_argument("--send-audio", action="store_true", help="required: the audio leaves this machine")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--vocab", action="store_true", help="send the capitalised Name list words in the prompt")
    args = parser.parse_args(argv)
    try:
        if not args.send_audio:
            raise TrialError("this sends audio to OpenAI: add --send-audio (only after the owner's decision)")
        if not args.archive:
            raise TrialError("no archive root: use --archive or VOICE_ARCHIVE_ROOT")
        archive = arch.open_archive(Path(args.archive))
        words = []
        if args.vocab:
            names = name_list.load(archive.root, notice=out)
            if names is None:
                raise TrialError("--vocab needs a Name list file in the Archive root")
            words = [w for w in names.words() if w[:1].isupper()]
        fields = form_fields(args.model, words)
        client = client or OpenAIClient(read_key(backup_log.state_root() / KEY_FILE))
        out(f"model {args.model}; vocab: {len(words)} words" if words else f"model {args.model}; vocab: off")
        out("rec-id                run s  words  WER openai    WER whisper")
        texts, oa_scores, whisper_scores = {}, [], []
        for rec_id in args.ids:
            path = rec.find_record_path(archive, rec_id)
            if path is None:
                raise TrialError(f"no such Record: {rec_id}")
            record = rec.load_record(path)
            audio_path = archive.root / record["audio"]["relative_path"]
            started = time.monotonic()
            answer = client.transcribe(audio_path.read_bytes(), audio_path.name, fields)
            text = " ".join(str(answer.get("text", "")).split())
            texts[rec_id] = text
            o = w = None
            if record["corrections"] and record["transcriptions"]:
                truth = record["corrections"][-1]["text"]
                o = wer.score(truth, text, normalised=True)
                w = wer.score(truth, record["transcriptions"][-1]["text"], normalised=True)
                oa_scores.append(o)
                whisper_scores.append(w)
            fmt = lambda x: f"{x.edits}/{x.words} {x.rate:.0%}" if x and x.rate is not None else "-"
            out(f"{rec_id}  {time.monotonic() - started:5.1f}  {len(text.split()):5}  {fmt(o):12} {fmt(w)}")
        if oa_scores:
            to, tw = wer.total(oa_scores), wer.total(whisper_scores)
            out(f"total normalised WER: OpenAI {to.edits}/{to.words} {to.rate:.1%}; "
                f"Whisper {tw.edits}/{tw.words} {tw.rate:.1%}")
        out(f"text file (mode 600): {write_private(texts, args.model)}")
        return 0
    except (TrialError, arch.ArchiveError, rec.RecordError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
