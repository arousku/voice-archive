"""OpenRouter ASR trial, arms M and O of ADR 0005 amendment 2026-12-10 (aa). SENDS AUDIO to OpenRouter (OpenRouter,
Inc., New York) and on to Google Vertex (M) or OpenAI (O): only under that amendment, and only with --send-audio.

    .venv/bin/python scripts/openrouter_asr_trial.py --arm M|O rec-... [rec-...] --send-audio
    .venv/bin/python scripts/openrouter_asr_trial.py --arm M --probe-file FILE.mp3 --send-audio

Reads the Records and their original MP3 files (no conversion); writes nothing into the Archive. The API key comes from
<State root>/openrouter.key (mode 600 or stricter, else a hard stop). Redirects are refused.
- Arm O: POST /api/v1/audio/transcriptions, model openai/gpt-transcribe, JSON body with base64 `input_audio`,
  no provider object (account privacy settings govern; owner 2026-12-11), language unset (automatic).
- Arm M: POST /api/v1/responses, model google/gemini-3.5-flash, one user message with a fixed instruction and the
  base64 `input_audio`, provider {"only": ["google-vertex"]}, temperature 0, store false.
No Name list, prompt words or terms go to either arm. The text goes to a new mode-600 JSON file {rec-id: text} in
<State root>/summary-trials/, for `replay_trial.py --text-file F`. The terminal shows ids, numbers and normalised WER
only; a clip that fails is listed, not retried, and the texts so far are always saved (exit
3 when a clip failed). --probe-file sends one synthetic file (no Record) and prints the answer text: use it only with fictional audio.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import stat
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

from voice_archive import archive as arch, backup_log, benchmark, records as rec, wer

HOST = "https://openrouter.ai"
KEY_FILE = "openrouter.key"
INSTRUCTION = ("Transcribe this audio word for word into standard written Finnish. Write Czech speech in Czech. "
               "Do not summarise, do not translate and do not add any words. Return only the transcript text.")
ARMS = {
    # O: no per-request zdr (owner 2026-12-11: OpenRouter has no ZDR endpoint for gpt-transcribe; the account
    # privacy settings allow OpenAI Safety Retention, and they govern routing).
    "O": {"model": "openai/gpt-transcribe", "path": "/api/v1/audio/transcriptions", "provider": None},
    "M": {"model": "google/gemini-3.5-flash", "path": "/api/v1/responses", "provider": {"only": ["google-vertex"]}},
}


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


def request_body(arm: str, audio: bytes) -> dict:
    spec = ARMS[arm]
    data = base64.b64encode(audio).decode("ascii")
    if arm == "O":
        return {"model": spec["model"], "input_audio": {"data": data, "format": "mp3"}, "response_format": "json"}
    return {"model": spec["model"], "stream": False, "store": False, "temperature": 0,
            "provider": spec["provider"],
            "input": [{"role": "user", "content": [
                {"type": "input_text", "text": INSTRUCTION},
                {"type": "input_audio", "input_audio": {"data": data, "format": "mp3"}}]}]}


def answer_text(arm: str, answer: dict) -> str:
    """The transcript of one answer, spaces collapsed. M: output_text parts of the message outputs."""
    if arm == "O":
        text = answer.get("text")
    else:
        if answer.get("status") != "completed":
            raise TrialError(f"arm M: the answer status is {answer.get('status')!r}, not 'completed'")
        parts = [part.get("text", "") for item in answer.get("output") or [] if item.get("type") == "message"
                 for part in item.get("content") or [] if part.get("type") == "output_text"]
        text = "".join(parts) if parts else answer.get("output_text")
    if not isinstance(text, str) or not text.strip():
        raise TrialError(f"arm {arm}: the answer holds no text (keys: {sorted(answer)})")
    return " ".join(text.split())


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class OpenRouterClient:
    """The network seam. Tests replace it with a fake that has the same method."""

    def __init__(self, key: str, host: str = HOST):
        self.key, self.host = key, host
        self.opener = urllib.request.build_opener(_NoRedirect)

    def post(self, path: str, body: dict) -> dict:
        request = urllib.request.Request(
            self.host + path, data=json.dumps(body).encode("utf-8"), method="POST",
            headers={"Authorization": f"Bearer {self.key}", "Content-Type": "application/json"})
        for wait in (10, 30, 60, None):
            try:
                with self.opener.open(request, timeout=300) as response:
                    if response.status != 200:
                        raise TrialError(f"OpenRouter answered HTTP {response.status}")
                    return json.loads(response.read())
            except urllib.error.HTTPError as exc:
                if exc.code == 429 and wait is not None:
                    time.sleep(wait)
                    continue
                kind = FatalError if exc.code in (401, 403, 404) else TrialError
                raise kind(f"OpenRouter answered HTTP {exc.code}: {exc.read()[:300]!r}") from None
            except urllib.error.URLError as exc:
                raise TrialError(f"cannot reach OpenRouter: {exc.reason}") from None
        raise TrialError("OpenRouter answered HTTP 429 four times")

    def generation(self, generation_id: str) -> dict:
        """GET /api/v1/generation: the provider that served one request (metadata only)."""
        request = urllib.request.Request(
            self.host + "/api/v1/generation?" + urllib.parse.urlencode({"id": generation_id}),
            headers={"Authorization": f"Bearer {self.key}"})
        try:
            with self.opener.open(request, timeout=60) as response:
                return json.loads(response.read()).get("data") or {}
        except (urllib.error.HTTPError, urllib.error.URLError) as exc:
            raise TrialError(f"generation lookup failed: {exc}") from None


def write_private(texts: dict, model: str) -> Path:
    folder = benchmark.report_folder(backup_log.state_root() / "summary-trials")
    name = "openrouter-" + model.split("/")[-1] + "-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".json"
    fd = os.open(folder / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(texts, handle, ensure_ascii=False, indent=1)
    return folder / name


def transcribe(client, arm: str, audio: bytes) -> tuple[str, dict]:
    answer = client.post(ARMS[arm]["path"], request_body(arm, audio))
    return answer_text(arm, answer), answer


def run(argv: list[str], client=None, out=print) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ids", nargs="*")
    parser.add_argument("--arm", required=True, choices=sorted(ARMS))
    parser.add_argument("--archive", default=os.environ.get("VOICE_ARCHIVE_ROOT"))
    parser.add_argument("--send-audio", action="store_true", help="required: the audio leaves this machine")
    parser.add_argument("--probe-file", type=Path, help="one synthetic MP3 with fictional speech; prints the answer")
    args = parser.parse_args(argv)
    try:
        if not args.send_audio:
            raise TrialError("this sends audio to OpenRouter: add --send-audio (only under ADR 0005 (aa))")
        if bool(args.probe_file) == bool(args.ids):
            raise TrialError("give Record ids or --probe-file, not both and not neither")
        if args.probe_file and args.probe_file.suffix.lower() != ".mp3":
            raise TrialError("--probe-file must be an MP3 file")
        if args.ids and not args.archive:
            raise TrialError("no archive root: use --archive or VOICE_ARCHIVE_ROOT")
        client = client or OpenRouterClient(read_key(backup_log.state_root() / KEY_FILE))
        model = ARMS[args.arm]["model"]
        out(f"arm {args.arm}; model {model}; provider {json.dumps(ARMS[args.arm]['provider'])}")
        if args.probe_file:
            text, answer = transcribe(client, args.arm, args.probe_file.read_bytes())
            out(f"probe answer keys: {sorted(answer)}; model {answer.get('model')}; provider "
                f"{answer.get('provider')}; status {answer.get('status')}")
            out(f"probe text: {text}")
            if answer.get("id"):
                for wait in (3, 10, 30, None):
                    try:
                        info = client.generation(answer["id"])
                        break
                    except TrialError as exc:
                        if wait is None:
                            raise
                        time.sleep(wait)
                out(f"probe served by: {info.get('provider_name')}; model {info.get('model')}")
            return 0
        archive = arch.open_archive(Path(args.archive))
        out("rec-id                run s  words  WER arm       WER whisper")
        texts, arm_scores, whisper_scores, failed = {}, [], [], []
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
                    text, _ = transcribe(client, args.arm, audio_path.read_bytes())
                except FatalError:
                    raise
                except TrialError as exc:
                    failed.append(rec_id)
                    out(f"{rec_id}  error (no retry): {str(exc)[:200]}")
                    continue
                texts[rec_id] = text
                a = w = None
                if record["corrections"] and record["transcriptions"]:
                    truth = record["corrections"][-1]["text"]
                    a = wer.score(truth, text, normalised=True)
                    w = wer.score(truth, record["transcriptions"][-1]["text"], normalised=True)
                    arm_scores.append(a)
                    whisper_scores.append(w)
                fmt = lambda x: f"{x.edits}/{x.words} {x.rate:.0%}" if x and x.rate is not None else "-"
                out(f"{rec_id}  {time.monotonic() - started:5.1f}  {len(text.split()):5}  {fmt(a):12} {fmt(w)}")
            if arm_scores:
                ta, tw = wer.total(arm_scores), wer.total(whisper_scores)
                out(f"total normalised WER: arm {args.arm} {ta.edits}/{ta.words} {ta.rate:.1%}; "
                    f"Whisper {tw.edits}/{tw.words} {tw.rate:.1%}")
            if failed:
                out(f"failed clips ({len(failed)}): {' '.join(failed)}")
        finally:
            if texts:
                out(f"text file (mode 600): {write_private(texts, model)}")
        return 3 if failed else 0
    except (TrialError, arch.ArchiveError, rec.RecordError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
