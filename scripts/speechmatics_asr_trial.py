"""Speechmatics batch transcription trial (LOG 2026-12-01). SENDS AUDIO to Speechmatics: only after the owner's
written privacy decision (ADR 0005 amendment 2026-12-01 (c)), and only with --send-audio.

    .venv/bin/python scripts/speechmatics_asr_trial.py rec-... [rec-...] --send-audio [--vocab] \
        [--sounds-like Name=form1,form2 ...]

Reads the Records and their audio; writes nothing into the Archive. The API key comes from
<State root>/speechmatics.key (mode 600 or stricter, else a hard stop). Host: https://eu1.asr.api.speechmatics.com
(EU1 only). Per clip: POST /v2/jobs (language fi, operating point enhanced; with --vocab the capitalised Name list
words go in `additional_vocab`, with `sounds_like` from --sounds-like), poll until done, GET the transcript as txt,
then DELETE the job (force) at once, also after an error. The text goes to a new mode-600 JSON file {rec-id: text}
in <State root>/summary-trials/, for `summary_trial.py --machine-text --text-file F`. The terminal shows ids,
numbers and normalised WER only (against the newest Correction, next to the newest Transcription).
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

HOST = "https://eu1.asr.api.speechmatics.com"
KEY_FILE = "speechmatics.key"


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


def parse_sounds_like(items: list[str]) -> dict[str, list[str]]:
    out = {}
    for item in items:
        name, sep, forms = item.partition("=")
        forms_list = [f.strip() for f in forms.split(",") if f.strip()]
        if not sep or not name.strip() or not forms_list:
            raise TrialError("--sounds-like takes Name=form1,form2")
        out[name.strip()] = forms_list
    return out


def config(words: list[str], sounds_like: dict[str, list[str]]) -> dict:
    unknown = sorted(set(sounds_like) - set(words))
    if unknown:
        raise TrialError(f"--sounds-like names not in the vocab: {len(unknown)}")
    tc = {"language": "fi", "operating_point": "enhanced"}
    if words:
        vocab = []
        for w in words:
            entry = {"content": w}
            if w in sounds_like:
                entry["sounds_like"] = sounds_like[w]
            vocab.append(entry)
        tc["additional_vocab"] = vocab
    return {"type": "transcription", "transcription_config": tc}


def multipart(audio: bytes, filename: str, config_json: str) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    parts = [
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"data_file\"; filename=\"{filename}\"\r\n"
        f"Content-Type: application/octet-stream\r\n\r\n".encode() + audio + b"\r\n",
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"config\"\r\n\r\n{config_json}\r\n".encode(),
        f"--{boundary}--\r\n".encode(),
    ]
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class SpeechmaticsClient:
    """The network seam. Tests replace it with a fake that has the same four methods."""

    def __init__(self, key: str, host: str = HOST, poll_seconds: float = 3.0):
        self.key, self.host, self.poll_seconds = key, host, poll_seconds
        self.opener = urllib.request.build_opener(_NoRedirect)

    def _call(self, method: str, path: str, body: bytes | None = None, ctype: str | None = None) -> bytes:
        headers = {"Authorization": f"Bearer {self.key}"}
        if ctype:
            headers["Content-Type"] = ctype
        request = urllib.request.Request(self.host + path, data=body, method=method, headers=headers)
        for wait in (10, 30, 60, None):
            try:
                with self.opener.open(request, timeout=300) as response:
                    return response.read()
            except urllib.error.HTTPError as exc:
                if exc.code == 429 and wait is not None:
                    time.sleep(wait)
                    continue
                raise TrialError(f"Speechmatics answered HTTP {exc.code} to {method}: {exc.read()[:300]!r}") from None
            except urllib.error.URLError as exc:
                raise TrialError(f"cannot reach Speechmatics: {exc.reason}") from None
        raise TrialError("Speechmatics answered HTTP 429 four times")

    def submit(self, audio: bytes, filename: str, config_json: str) -> str:
        body, ctype = multipart(audio, filename, config_json)
        answer = json.loads(self._call("POST", "/v2/jobs", body, ctype))
        job_id = answer.get("id")
        if not isinstance(job_id, str) or not job_id.isalnum():
            raise TrialError("Speechmatics gave no usable job id")
        return job_id

    def wait(self, job_id: str, limit_seconds: float = 600) -> dict:
        deadline = time.monotonic() + limit_seconds
        while True:
            job = json.loads(self._call("GET", f"/v2/jobs/{job_id}")).get("job", {})
            if job.get("status") != "running":
                return job
            if time.monotonic() > deadline:
                raise TrialError(f"job {job_id} still running after {limit_seconds:.0f} s")
            time.sleep(self.poll_seconds)

    def transcript(self, job_id: str) -> str:
        return self._call("GET", f"/v2/jobs/{job_id}/transcript?format=txt").decode("utf-8")

    def delete(self, job_id: str) -> str:
        answer = json.loads(self._call("DELETE", f"/v2/jobs/{job_id}?force=true"))
        return answer.get("job", {}).get("status", "")


def transcribe(client, audio: bytes, filename: str, config_json: str) -> tuple[str, float]:
    """Submit, wait, read, and always delete the job. Returns (text, audio seconds)."""
    job_id = client.submit(audio, filename, config_json)
    try:
        job = client.wait(job_id)
        if job.get("status") != "done":
            raise TrialError(f"job {job_id} ended as {job.get('status')!r}")
        text = " ".join(client.transcript(job_id).split())
        return text, float(job.get("duration") or 0)
    finally:
        status = client.delete(job_id)
        if status != "deleted":
            print(f"warning: job {job_id} delete answered {status!r}: delete it in the portal", file=sys.stderr)


def write_private(texts: dict) -> Path:
    folder = benchmark.report_folder(backup_log.state_root() / "summary-trials")
    path = folder / ("speechmatics-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".json")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(texts, handle, ensure_ascii=False, indent=1)
    return path


def run(argv: list[str], client=None, out=print) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ids", nargs="+")
    parser.add_argument("--archive", default=os.environ.get("VOICE_ARCHIVE_ROOT"))
    parser.add_argument("--send-audio", action="store_true", help="required: the audio leaves this machine")
    parser.add_argument("--vocab", action="store_true", help="send the capitalised Name list words")
    parser.add_argument("--sounds-like", action="append", default=[], metavar="NAME=FORM,FORM",
                        help="sounds_like forms for one vocab word (repeat)")
    args = parser.parse_args(argv)
    try:
        if not args.send_audio:
            raise TrialError("this sends audio to Speechmatics: add --send-audio (only after the owner's decision)")
        if not args.archive:
            raise TrialError("no archive root: use --archive or VOICE_ARCHIVE_ROOT")
        sounds_like = parse_sounds_like(args.sounds_like)
        if sounds_like and not args.vocab:
            raise TrialError("--sounds-like needs --vocab")
        archive = arch.open_archive(Path(args.archive))
        words = []
        if args.vocab:
            names = name_list.load(archive.root, notice=out)
            if names is None:
                raise TrialError("--vocab needs a Name list file in the Archive root")
            words = [w for w in names.words() if w[:1].isupper()]
        config_json = json.dumps(config(words, sounds_like), ensure_ascii=False)
        client = client or SpeechmaticsClient(read_key(backup_log.state_root() / KEY_FILE))
        out(f"vocab: {len(words)} words, {len(sounds_like)} with sounds_like" if words else "vocab: off")
        out("rec-id                seconds  run s  words  WER sm       WER whisper")
        texts, sm_scores, whisper_scores = {}, [], []
        for rec_id in args.ids:
            path = rec.find_record_path(archive, rec_id)
            if path is None:
                raise TrialError(f"no such Record: {rec_id}")
            record = rec.load_record(path)
            audio_path = archive.root / record["audio"]["relative_path"]
            started = time.monotonic()
            text, seconds = transcribe(client, audio_path.read_bytes(), audio_path.name, config_json)
            texts[rec_id] = text
            s = w = None
            if record["corrections"] and record["transcriptions"]:
                truth = record["corrections"][-1]["text"]
                s = wer.score(truth, text, normalised=True)
                w = wer.score(truth, record["transcriptions"][-1]["text"], normalised=True)
                sm_scores.append(s)
                whisper_scores.append(w)
            fmt = lambda x: f"{x.edits}/{x.words} {x.rate:.0%}" if x and x.rate is not None else "-"
            out(f"{rec_id}  {seconds:7.1f}  {time.monotonic() - started:5.1f}  {len(text.split()):5}  "
                f"{fmt(s):10} {fmt(w)}")
        if sm_scores:
            ts, tw = wer.total(sm_scores), wer.total(whisper_scores)
            out(f"total normalised WER: Speechmatics {ts.edits}/{ts.words} {ts.rate:.1%}; "
                f"Whisper {tw.edits}/{tw.words} {tw.rate:.1%}")
        out(f"text file (mode 600): {write_private(texts)}")
        return 0
    except (TrialError, arch.ArchiveError, rec.RecordError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
