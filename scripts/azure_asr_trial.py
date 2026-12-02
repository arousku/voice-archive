"""Azure AI Speech fast transcription trial (LOG 2026-12-01). SENDS AUDIO to Azure: only after the owner's written
privacy decision (ADR 0005 amendment), and only with --send-audio.

    .venv/bin/python scripts/azure_asr_trial.py rec-... [rec-...] --resource NAME --send-audio [--phrase-list]

Reads the Records and their audio; writes nothing into the Archive. The API key comes from
<State root>/azure-speech.key (mode 600 or stricter, else a hard stop). The host is
https://NAME.cognitiveservices.azure.com, or with --region the regional host of an EU region (the owner created it in
swedencentral). Request: fast transcription, api-version 2025-10-15, locale fi-FI, profanity filter off; with
--phrase-list, the capitalised Name list words go in `phraseList`. The text goes to a new mode-600 JSON file
{rec-id: text} in <State root>/summary-trials/, for `summary_trial.py --machine-text --text-file F`. The terminal
shows ids, numbers and normalised WER only (against the newest Correction, next to the newest Transcription).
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

from voice_archive import archive as arch, backup_log, benchmark, name_list, records as rec, wer

API_VERSION = "2025-10-15"
KEY_FILE = "azure-speech.key"
EU_REGIONS = ("swedencentral", "northeurope", "westeurope", "francecentral", "germanywestcentral", "italynorth")
_PATH = f"/speechtotext/transcriptions:transcribe?api-version={API_VERSION}"
_RESOURCE = re.compile(r"[a-z0-9][a-z0-9-]{1,62}[a-z0-9]")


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


def endpoint(resource: str) -> str:
    if not _RESOURCE.fullmatch(resource):
        raise TrialError("--resource must be the Speech resource name (lowercase letters, digits, hyphens)")
    return f"https://{resource}.cognitiveservices.azure.com{_PATH}"


def region_endpoint(region: str) -> str:
    """A resource with no custom name uses the regional host. EU regions with fast transcription only."""
    if region not in EU_REGIONS:
        raise TrialError(f"--region must be one of {', '.join(EU_REGIONS)} (EU, fast transcription)")
    return f"https://{region}.api.cognitive.microsoft.com{_PATH}"


def definition(phrases: list[str]) -> dict:
    out = {"locales": ["fi-FI"], "profanityFilterMode": "None"}
    if phrases:
        out["phraseList"] = {"phrases": phrases}
    return out


def multipart(audio: bytes, filename: str, definition_json: str) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    parts = [
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"audio\"; filename=\"{filename}\"\r\n"
        f"Content-Type: application/octet-stream\r\n\r\n".encode() + audio + b"\r\n",
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"definition\"\r\n"
        f"Content-Type: application/json\r\n\r\n{definition_json}\r\n".encode(),
        f"--{boundary}--\r\n".encode(),
    ]
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def azure_sender(url: str, key: str):
    opener = urllib.request.build_opener(_NoRedirect)

    def send(audio: bytes, filename: str, definition_json: str) -> dict:
        body, ctype = multipart(audio, filename, definition_json)
        request = urllib.request.Request(url, data=body, method="POST",
                                         headers={"Ocp-Apim-Subscription-Key": key, "Content-Type": ctype})
        for wait in (10, 30, 60, None):  # the free tier answers 429 when calls come too fast
            try:
                with opener.open(request, timeout=300) as response:
                    return json.loads(response.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                if exc.code == 429 and wait is not None:
                    time.sleep(wait)
                    continue
                raise TrialError(f"Azure answered HTTP {exc.code}: {exc.read()[:300]!r}") from None
            except urllib.error.URLError as exc:
                raise TrialError(f"cannot reach Azure: {exc.reason}") from None
        raise TrialError("Azure answered HTTP 429 four times")

    return send


def response_text(response: dict) -> str:
    phrases = response.get("combinedPhrases")
    if not isinstance(phrases, list):
        raise TrialError("Azure's answer has no combinedPhrases")
    return " ".join(p.get("text", "").strip() for p in phrases if isinstance(p, dict)).strip()


def write_private(texts: dict) -> Path:
    folder = benchmark.report_folder(backup_log.state_root() / "summary-trials")
    path = folder / ("azure-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".json")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(texts, handle, ensure_ascii=False, indent=1)
    return path


def run(argv: list[str], sender=None, out=print) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ids", nargs="+")
    parser.add_argument("--archive", default=os.environ.get("VOICE_ARCHIVE_ROOT"))
    where = parser.add_mutually_exclusive_group(required=True)
    where.add_argument("--resource", help="Azure Speech resource name (custom domain; resource in an EU region)")
    where.add_argument("--region", help="regional endpoint, for a resource with no custom domain: "
                                        + ", ".join(EU_REGIONS))
    parser.add_argument("--send-audio", action="store_true", help="required: the audio leaves this machine")
    parser.add_argument("--phrase-list", action="store_true", help="send the capitalised Name list words")
    args = parser.parse_args(argv)
    try:
        if not args.send_audio:
            raise TrialError("this sends audio to Azure: add --send-audio (only after the owner's written decision)")
        if not args.archive:
            raise TrialError("no archive root: use --archive or VOICE_ARCHIVE_ROOT")
        url = endpoint(args.resource) if args.resource else region_endpoint(args.region)
        archive = arch.open_archive(Path(args.archive))
        phrases = []
        if args.phrase_list:
            names = name_list.load(archive.root, notice=out)
            if names is None:
                raise TrialError("--phrase-list needs a Name list file in the Archive root")
            phrases = [w for w in names.words() if w[:1].isupper()]
        send = sender or azure_sender(url, read_key(backup_log.state_root() / KEY_FILE))
        definition_json = json.dumps(definition(phrases), ensure_ascii=False)
        out(f"phrase list: {len(phrases)} words" if phrases else "phrase list: off")
        out("rec-id                seconds  run s  words  WER azure   WER whisper")
        texts, azure_scores, whisper_scores = {}, [], []
        for rec_id in args.ids:
            path = rec.find_record_path(archive, rec_id)
            if path is None:
                raise TrialError(f"no such Record: {rec_id}")
            record = rec.load_record(path)
            audio_path = archive.root / record["audio"]["relative_path"]
            started = time.monotonic()
            response = send(audio_path.read_bytes(), audio_path.name, definition_json)
            text = response_text(response)
            texts[rec_id] = text
            a = w = None
            if record["corrections"] and record["transcriptions"]:
                truth = record["corrections"][-1]["text"]
                a = wer.score(truth, text, normalised=True)
                w = wer.score(truth, record["transcriptions"][-1]["text"], normalised=True)
                azure_scores.append(a)
                whisper_scores.append(w)
            fmt = lambda s: f"{s.edits}/{s.words} {s.rate:.0%}" if s and s.rate is not None else "-"
            seconds = response.get("durationMilliseconds", 0) / 1000
            out(f"{rec_id}  {seconds:7.1f}  {time.monotonic() - started:5.1f}  {len(text.split()):5}  "
                f"{fmt(a):10} {fmt(w)}")
        if azure_scores:
            ta, tw = wer.total(azure_scores), wer.total(whisper_scores)
            out(f"total normalised WER: Azure {ta.edits}/{ta.words} {ta.rate:.1%}; "
                f"Whisper {tw.edits}/{tw.words} {tw.rate:.1%}")
        out(f"text file (mode 600): {write_private(texts)}")
        return 0
    except (TrialError, arch.ArchiveError, rec.RecordError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
