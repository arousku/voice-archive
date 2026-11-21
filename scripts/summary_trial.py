"""Trial: ask a local model which items (memory, todo, memo, other) one Record's text holds.

This is a trial script, not a product feature. It reads one Record, sends the newest text (Correction, else
Transcription) to a local Ollama server on this machine, checks the answer in code and prints the result.
It writes nothing: no file, no Record, no log. It prints the quoted spans, not the full text.

The owner runs it on the real archive. A coding agent never does. Tests use fictional text and a fake client.

    ollama pull gemma3:12b-it-qat
    ollama pull qwen3:14b
    .venv/bin/python scripts/summary_trial.py rec-0123456789abcdef
    .venv/bin/python scripts/summary_trial.py rec-0123456789abcdef --model qwen3:14b --lang same

Rules (ADR 0005 and AGENTS.md):
- Text goes only to 127.0.0.1, localhost or ::1. Any other host is refused. OLLAMA_HOST is not read.
- The model never decides alone. A quote that is not in the text, or a summary with a name, date or number
  that is not in its quote, is shown with the reason. It is never dropped without a word.
- A text the model calls unclear, or an empty text, gives "text unclear, please listen" and no summary.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from voice_archive import archive as arch
from voice_archive import correct, migrate
from voice_archive import records as rec

DEFAULT_MODEL = "gemma3:12b-it-qat"
DEFAULT_HOST = "http://127.0.0.1:11434"
DEFAULT_NUM_CTX = 8192
LOOPBACK = {"127.0.0.1", "localhost", "::1"}
TYPES = ("memory", "todo", "memo", "other")
UNCLEAR_LINE = "text unclear, please listen"
TIMEOUT_SECONDS = 600  # the first load of an 8 GB model is slow
CONTEXT_WARN_FRACTION = 0.9
GUARD_PREFIX = 5  # names are compared on their first 5 letters (ADR 0005)

SCHEMA = {
    "type": "object",
    "properties": {
        "text_quality": {"type": "string", "enum": ["good", "unclear"]},
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "type": {"type": "string", "enum": list(TYPES)},
                    "other_label": {"type": "string"},
                    "quote": {"type": "string"},
                    "summary": {"type": "string"},
                    "unsure": {"type": "boolean"},
                },
                "required": ["type", "other_label", "quote", "summary", "unsure"],
            },
        },
    },
    "required": ["text_quality", "items"],
}

LANGUAGES = {"fi": "Finnish", "same": "the language of the quote"}

PROMPT = """You read one machine-made transcript (speech recognition) of a voice recording made by a Finnish family.
The text may be in Finnish, in Czech or in both. It may contain recognition errors.

List the items the speaker said. Item types:
- memory: a short account of something that happened.
- todo: something the speaker must do or wants to do.
- memo: a thought, an idea or a note to keep.
- other: anything else worth keeping. Put a short label in other_label. For the other types, other_label is "".

Rules:
1. "quote" is copied exactly from the transcript, character by character, as one continuous span.
2. "summary" is one line in {language}. It holds only facts that are in the quote. Do not add a name, a date,
   a number or a deadline that is not in the quote.
3. If a part is garbled or you are not sure, set "unsure" to true for that item.
4. If the whole text is garbled or has no clear meaning, set "text_quality" to "unclear" and return no items.
   Do not guess.
5. If nothing is worth keeping, set "text_quality" to "good" and return no items.
6. One recording can hold several items. Return one item for each.

Answer with JSON only. It must match this JSON schema:
{schema}
"""


class TrialError(Exception):
    """A clear failure for the owner: bad host, no server, bad answer."""


# ---- read ---------------------------------------------------------------------------------------------------

def load_text(archive: arch.Archive, rec_id: str) -> tuple[str, str] | None:
    """(kind, text) of the newest Correction, else the newest Transcription. None if there is no text.

    Reads only. Takes no lock, because nothing is written.
    """
    migrate.require_current_schema(archive, "summary_trial")
    path = rec.find_record_path(archive, rec_id)
    if path is None:
        raise TrialError(f"no such Record: {rec_id}")
    try:
        record = rec.load_record(path)
    except rec.RecordError as exc:
        raise TrialError(str(exc)) from None
    version = correct.current_version(record)
    if version is None or not version["text"].strip():
        return None
    kind = "Correction" if record["corrections"] else "Transcription (machine caption)"
    return f"{kind} {version['id']}", version["text"]


# ---- ask ----------------------------------------------------------------------------------------------------

def check_host(host: str) -> str:
    """Refuse every host but this machine: a text sent elsewhere would be a remote LLM call."""
    parsed = urllib.parse.urlparse(host)
    if parsed.scheme != "http" or parsed.hostname not in LOOPBACK:
        raise TrialError(f"refused: {host} is not a local Ollama (only http://127.0.0.1, localhost or [::1]). "
                         "A remote model needs an ADR first (AGENTS.md).")
    return host.rstrip("/")


def build_payload(text: str, model: str, lang: str, num_ctx: int) -> dict:
    prompt = PROMPT.format(language=LANGUAGES[lang], schema=json.dumps(SCHEMA))
    payload = {
        "model": model,
        "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": text}],
        "format": SCHEMA,
        "stream": False,
        "options": {"temperature": 0, "num_ctx": num_ctx},
    }
    if model.lower().startswith("qwen3"):
        payload["think"] = False  # docs.ollama.com/capabilities/thinking; Gemma has no thinking metadata, so it gets no field
    return payload


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # a loopback server must not send the text on to another host


def ollama_client(host: str):
    """A function that posts one chat payload to the local Ollama and returns the decoded answer."""
    opener = urllib.request.build_opener(_NoRedirect)

    def client(payload: dict) -> dict:
        request = urllib.request.Request(f"{host}/api/chat", data=json.dumps(payload).encode("utf-8"),
                                         headers={"Content-Type": "application/json"}, method="POST")
        try:
            with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")[:300]
            raise TrialError(f"Ollama answered HTTP {exc.code}: {body}") from None
        except (urllib.error.URLError, ConnectionError, TimeoutError) as exc:
            raise TrialError(f"cannot reach Ollama at {host} ({exc}). Is it running? Try: ollama serve") from None
        except ValueError as exc:
            raise TrialError(f"Ollama sent an answer that is not JSON: {exc}") from None
    return client


# ---- check --------------------------------------------------------------------------------------------------

def parse_answer(content: str) -> dict:
    """The model's JSON, checked against the schema in code. Raises TrialError, prints no items."""
    try:
        data = json.loads(content)
    except ValueError as exc:
        raise TrialError(f"the model's answer is not JSON ({exc}); no items shown") from None
    if not isinstance(data, dict) or data.get("text_quality") not in ("good", "unclear") \
            or not isinstance(data.get("items"), list):
        raise TrialError("the model's answer does not match the schema (text_quality, items); no items shown")
    for i, item in enumerate(data["items"], 1):
        ok = isinstance(item, dict) and item.get("type") in TYPES \
            and all(isinstance(item.get(k), str) for k in ("other_label", "quote", "summary")) \
            and isinstance(item.get("unsure"), bool)
        if not ok:
            raise TrialError(f"item {i} does not match the schema; no items shown")
    return data


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _words(text: str) -> list[str]:
    return re.findall(r"[^\W\d_]+|\d+", text)


def guard_problems(summary: str, quote: str) -> list[str]:
    """Numbers and names in the summary that are not in the quote. Empty list = the line passes.

    A number is a run of digits. A name is a word with a capital first letter that is not the first word of the
    line; it counts as found when its first 5 letters start a word of the quote. Spelled-out numbers and dates
    (kolme, maanantaina) are not checked: a known gap.
    """
    quote_words = [w.lower() for w in _words(quote)]
    problems = []
    for number in re.findall(r"\d+", summary):
        if number not in re.findall(r"\d+", quote):
            problems.append(f"number {number} is not in the quote")
    summary_words = _words(summary)
    for word in summary_words[1:]:
        if word[0].isupper() and word[0].isalpha():
            prefix = word.lower()[:GUARD_PREFIX]
            if not any(q.startswith(prefix) for q in quote_words):
                problems.append(f"name {word} is not in the quote")
    return problems


def check_items(items: list[dict], text: str) -> list[dict]:
    """Add `problems` and `show_summary` to each item. Nothing is dropped."""
    haystack = _squash(text)
    checked = []
    for item in items:
        problems = []
        quote = _squash(item["quote"])
        if not quote:
            problems.append("quote is empty")
        elif quote not in haystack:
            problems.append("quote is NOT in the text (invented?)")
        quote_ok = not problems
        summary_problems = guard_problems(item["summary"], item["quote"]) if quote_ok else []
        show_summary = quote_ok and not summary_problems
        if summary_problems:
            problems.append("summary line dropped: " + "; ".join(summary_problems))
        checked.append({**item, "problems": problems, "show_summary": show_summary, "quote_ok": quote_ok})
    return checked


# ---- print --------------------------------------------------------------------------------------------------

def context_warnings(response: dict, num_ctx: int) -> list[str]:
    """Loud warnings when the text may not have fitted. A silent cut would hide points."""
    warnings = []
    used = response.get("prompt_eval_count")
    if not isinstance(used, int):
        warnings.append("WARNING: Ollama gave no prompt_eval_count, so I cannot tell whether the text was cut.")
    elif used >= num_ctx * CONTEXT_WARN_FRACTION:
        warnings.append(f"WARNING: the prompt used {used} of {num_ctx} tokens. The text may be CUT. "
                        "Points may be missing. Raise --num-ctx (needs more VRAM) and run again.")
    if response.get("done_reason") == "length":
        warnings.append("WARNING: the answer stopped at the length limit. Items may be missing.")
    return warnings


def render(rec_id: str, source: str, model: str, lang: str, seconds: float, data: dict | None,
           checked: list[dict], warnings: list[str]) -> list[str]:
    lines = [f"{rec_id}  {source}  model {model}  summary language {lang}  {seconds:.1f} s"]
    lines += warnings
    if data is None or data["text_quality"] == "unclear":
        lines.append(UNCLEAR_LINE)
        if data is not None and data["items"]:
            lines.append(f"(the model also returned {len(data['items'])} item(s); ignored)")
        return lines
    if not checked:
        lines.append("no items (the model found nothing worth keeping)")
    for n, item in enumerate(checked, 1):
        label = item["type"] + (f": {item['other_label']}" if item["type"] == "other" else "")
        lines.append(f"{n}. [{label}]" + ("  UNSURE" if item["unsure"] else ""))
        if item["show_summary"]:
            lines.append(f"   summary (machine-written): {item['summary']}")
        lines.append(f"   quote: \"{item['quote']}\"")
        for problem in item["problems"]:
            lines.append(f"   CHECK: {problem}")
    bad_quote = sum(not i["quote_ok"] for i in checked)
    dropped = sum(any(p.startswith("summary line dropped") for p in i["problems"]) for i in checked)
    unsure = sum(i["unsure"] for i in checked)
    lines.append(f"items {len(checked)}; unsure {unsure}; quote not in text {bad_quote}; summary dropped {dropped}")
    return lines


# ---- run ----------------------------------------------------------------------------------------------------

def run(argv: list[str], client=None, out=print, clock=time.monotonic) -> int:
    parser = argparse.ArgumentParser(description="Trial: items in one Record's text, from a local model.")
    parser.add_argument("id", help="Record id, for example rec-0123456789abcdef")
    parser.add_argument("--archive", default=os.environ.get("VOICE_ARCHIVE_ROOT"),
                        help="archive root (or set VOICE_ARCHIVE_ROOT)")
    parser.add_argument("--model", default=DEFAULT_MODEL, help=f"Ollama model tag (default {DEFAULT_MODEL})")
    parser.add_argument("--lang", choices=sorted(LANGUAGES), default="fi",
                        help="summary language: fi, or same as the quote (default fi)")
    parser.add_argument("--host", default=DEFAULT_HOST, help="local Ollama URL (loopback only)")
    parser.add_argument("--num-ctx", type=int, default=DEFAULT_NUM_CTX,
                        help=f"context tokens (default {DEFAULT_NUM_CTX}; Ollama's own default is 4k below 24 GiB VRAM)")
    args = parser.parse_args(argv)
    try:
        host = check_host(args.host)
        if not args.archive:
            raise TrialError("no archive root: use --archive or VOICE_ARCHIVE_ROOT")
        archive = arch.open_archive(Path(args.archive))
        loaded = load_text(archive, args.id)
        if loaded is None:
            out(f"{args.id}  no text yet")
            out(UNCLEAR_LINE)
            return 0
        source, text = loaded
        payload = build_payload(text, args.model, args.lang, args.num_ctx)
        started = clock()
        response = (client or ollama_client(host))(payload)
        seconds = clock() - started
        message = response.get("message") if isinstance(response, dict) else None
        if not isinstance(message, dict) or not isinstance(message.get("content"), str):
            raise TrialError("Ollama's answer has no message content")
        data = parse_answer(message["content"])
        checked = check_items(data["items"], text) if data["text_quality"] == "good" else []
        for line in render(args.id, source, args.model, args.lang, seconds, data, checked,
                           context_warnings(response, args.num_ctx)):
            out(line)
        return 0
    except (TrialError, arch.ArchiveError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
