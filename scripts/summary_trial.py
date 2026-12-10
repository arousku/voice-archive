"""Trial: ask a local model for items (memory, todo, memo, other) from one Record's text.

This is a trial script, not a product feature. It reads Records and prints the result.

A default run (no --prompt; ADR 0005 amendment 2026-11-30, slice C) works on the newest text:
- A Correction goes to a local Ollama server on this machine with the `notes2` prompt. Each item shows its type,
  the unsure flag and the Span only: no gist, no summary line, no guard message on them.
- A Transcription (machine text) goes to no model and no quality gate. It gets the Listen line with the path of
  the Original. A missing Original gives exit code 2.
- Test option --machine-text (machine-text item test, LOG 2026-12-01): the newest Transcription goes through the
  quality gate and the `notes2` prompt, also when a Correction exists; the output is the same type and span only.
  With one explicit --prompt (--machine-text --prompt notes) it shows the gist and the summary lines instead.

Test options keep the output of before slice C: any explicit --prompt (also --prompt notes) shows the gist and the
summary lines with their guard, and calls the model on a Transcription too. --name-list and --prompt a,b also.

Without --name-list or a list of prompts it writes nothing: no file, no Record, no log. It prints spans, not the
full text. With --name-list, or with --prompt and two or more variants (grouped,notes), it prints counts and ids
only, and writes one private report (mode 600) with the lines to <State root>/summary-trials/. It never writes
into the Archive root (ADR 0005 amendments 2026-11-29).

The owner runs it on the real archive. A coding agent never does. Tests use fictional text and a fake client.

    ollama pull qwen3:14b
    .venv/bin/python scripts/summary_trial.py rec-0123456789abcdef [rec-... ...]  # default run
    .venv/bin/python scripts/summary_trial.py rec-0123456789abcdef --machine-text  # items from machine text (test)
    .venv/bin/python scripts/summary_trial.py rec-0123456789abcdef --machine-text --prompt notes  # with summary lines
    .venv/bin/python scripts/summary_trial.py rec-0123456789abcdef --machine-text --prompt notes --text-file F  # other ASR text
    .venv/bin/python scripts/summary_trial.py rec-0123456789abcdef --think       # thinking on (the thinking text is never printed)
    .venv/bin/python scripts/summary_trial.py rec-0123456789abcdef --prompt a2b  # test option: gist and summary lines
    .venv/bin/python scripts/summary_trial.py rec-0123456789abcdef --prompt grouped  # one topic is one item
    .venv/bin/python scripts/summary_trial.py rec-0123456789abcdef --prompt grouped --name-list on,off  # Name list test
    .venv/bin/python scripts/summary_trial.py rec-0123456789abcdef --prompt grouped,notes  # voice test: both prompts
    .venv/bin/python scripts/summary_trial.py rec-0123456789abcdef --prompt notes,notes_fi  # Finnish line trial
    .venv/bin/python scripts/summary_trial.py rec-0123456789abcdef --machine-text --prompt notes,scenes  # ADR 0005 (o)
    .venv/bin/python scripts/summary_trial.py --numbers rec-0123... rec-4567...  # segment numbers, no model, no text
    .venv/bin/python scripts/summary_trial.py --numbers --all                    # the same for every Record with a Transcription

Rules (ADR 0005 and AGENTS.md):
- Text goes only to 127.0.0.1, localhost or ::1. Any other host is refused. OLLAMA_HOST is not read.
- The model never decides alone. A span that is not in the text, or a summary or gist with a name, a date, a
  number or a family word that is not in its source, is shown with the reason. It is never dropped without a word.
  (Test options only: a default run does not check or show the gist and the summaries, by design.)
- A text the quality gate or the model calls unclear, or an empty text, gives "text unclear, please listen"
  and no summary (a default run on machine text gives the Listen line instead). The gate runs in code before the model and judges only machine text (a Correction is the
  owner's own). Its thresholds come from the owner's table (see GATE); `--numbers --all` shows what it would stop.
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
import unicodedata
import zlib
from datetime import datetime
from pathlib import Path

from voice_archive import archive as arch
from voice_archive import backup_log, benchmark, correct, migrate, name_list, reading, store
from voice_archive import records as rec
from voice_archive import items
# Moved to voice_archive/items.py (ADR 0006 slice 1b, plan Q9). Re-exported: the tests and the options below use them here.
from voice_archive.items import (  # noqa: F401
    _ANSWER_LINE, DEFAULT_PROMPT, GUARD_PREFIX, NAME_BLOCK, PROMPT, PROMPTS, SCHEMA, TYPES, _no_punctuation, _squash,
    _word_key, check_items, family_member, guard_problems, name_in_source, voice_line, written_list_words)

DEFAULT_MODEL = "qwen3:14b"
DEFAULT_HOST = "http://127.0.0.1:11434"
DEFAULT_NUM_CTX = 8192
LOOPBACK = {"127.0.0.1", "localhost", "::1"}
UNCLEAR_LINE = "text unclear, please listen"
LISTEN_LINE = "machine text only, listen to the clip: {path}"  # GLOSSARY: Listen line (slice C)
NOT_FOUND_LINE = "audio NOT FOUND in the Archive root (run verify)"
TIMEOUT_SECONDS = 600  # the first load of a 9 GB model is slow
CONTEXT_WARN_FRACTION = 0.9

# The quality gate (slice A2b). None = that check is off. Values come from the owner's table of 16 clips (2026-11-22):
# the two clips that were silence or child noise had a mean no_speech_prob of 0.47 and 0.58 and all 14 others 0.01 to 0.13; the clips that were
# mostly child speech had 0.4 and 0.5 characters per second and the good clips 2.3 or more. avg_logprob overlapped
# (a good clip had -0.66, a garbled one -0.63), so -1.0 (the level where Whisper itself retries) is only a safety net.
# The repeat ratio and the language did not separate the clips and are not used. The segment numbers are per 30 s
# window: all segments of one window share them.
GATE = {"max_mean_no_speech": 0.30, "min_chars_per_second": 1.0, "min_mean_logprob": -1.0}


ARMS = {"on": ("on",), "off": ("off",), "on,off": ("off", "on")}
REPORT_DIR = "summary-trials"
REPORT_NOTE = "Contains transcript text and names. Private: read it locally; share it only as AGENTS.md allows."


class TrialError(Exception):
    """A clear failure for the owner: bad host, no server, bad answer."""


class ClipError(TrialError):
    """One clip failed. The other ids still run; the exit code is 2."""


class NoSuchRecord(ClipError):
    """One id is unknown."""


class BadAnswer(ClipError):
    """The model's answer for one clip is not usable (cut JSON, wrong schema)."""


# ---- read ---------------------------------------------------------------------------------------------------

def load_record(archive: arch.Archive, rec_id: str) -> dict:
    """Reads only. Takes no lock, because nothing is written."""
    path = rec.find_record_path(archive, rec_id)
    if path is None:
        raise NoSuchRecord(f"no such Record: {rec_id}")
    try:
        return rec.load_record(path)
    except rec.RecordError as exc:
        raise TrialError(str(exc)) from None


def newest_text(record: dict, machine: bool = False) -> tuple[str, str, bool] | None:
    """(label, text, is_correction) of the newest Correction, else the newest Transcription. None = no text.

    `machine` (test option --machine-text): the newest Transcription, also when a Correction exists.
    """
    if machine:
        version = record["transcriptions"][-1] if record["transcriptions"] else None
    else:
        version = correct.current_version(record)
    if version is None or not version["text"].strip():
        return None
    corrected = bool(record["corrections"]) and not machine
    kind = "Correction" if corrected else "Transcription (machine caption)"
    return f"{kind} {version['id']}", version["text"], corrected


def compress_ratio(text: str) -> float | None:
    """Characters per compressed byte. Repeated text gives a high number ("Pääpääpää")."""
    data = text.encode("utf-8")
    return len(data) / len(zlib.compress(data)) if data else None


def segment_numbers(record: dict) -> dict | None:
    """Numbers of the newest Transcription. No text. None = no Transcription."""
    if not record["transcriptions"]:
        return None
    entry = record["transcriptions"][-1]
    segments = entry["segments"]
    logprobs = [s["avg_logprob"] for s in segments if isinstance(s.get("avg_logprob"), (int, float))]
    silence = [s["no_speech_prob"] for s in segments if isinstance(s.get("no_speech_prob"), (int, float))]
    seconds = record["audio"].get("duration_seconds")
    if seconds is None and segments:
        seconds = segments[-1]["end"]
    chars = len(entry["text"])
    return {
        "id": entry["id"], "seconds": seconds, "segments": len(segments), "chars": chars,
        "chars_per_second": chars / seconds if seconds else None, "language": entry.get("language"),
        "mean_no_speech": sum(silence) / len(silence) if silence else None,
        "mean_logprob": sum(logprobs) / len(logprobs) if logprobs else None,
        "min_logprob": min(logprobs) if logprobs else None,
        "low_share": sum(lp < -1.0 for lp in logprobs) / len(logprobs) if logprobs else None,
        "max_no_speech": max(silence) if silence else None,
        "compress": compress_ratio(entry["text"]),
        "corrected": bool(record["corrections"]),  # the gate skips a Correction: the owner's own text
    }


def gate_reason(numbers: dict | None, gate: dict) -> str | None:
    """Why the text is too weak for the model, or None. A threshold that is None is not applied.

    A number that is missing never stops a clip: only a number that is there and weak does.
    """
    if numbers is None:
        return None
    silence, rate, mean = numbers["mean_no_speech"], numbers["chars_per_second"], numbers["mean_logprob"]
    if gate["max_mean_no_speech"] is not None and silence is not None and silence > gate["max_mean_no_speech"]:
        return f"mean no_speech_prob {silence:.2f} is above {gate['max_mean_no_speech']}"
    if gate["min_chars_per_second"] is not None and rate is not None and rate < gate["min_chars_per_second"]:
        return f"{rate:.1f} characters per second is below {gate['min_chars_per_second']}"
    if gate["min_mean_logprob"] is not None and mean is not None and mean < gate["min_mean_logprob"]:
        return f"mean avg_logprob {mean:.2f} is below {gate['min_mean_logprob']}"
    return None


def transcribed_ids(archive: arch.Archive) -> list[str]:
    """Ids of every Record that has a Transcription, sorted. Reads only."""
    ids = []
    for path in rec.record_files(archive):
        try:
            if rec.load_record(path)["transcriptions"]:
                ids.append(path.stem)
        except rec.RecordError:
            continue  # `verify` reports it
    return sorted(ids)


def numbers_table(rows: list[tuple[str, dict | None]], gate: dict) -> list[str]:
    """Header, one row per Record, and a closing line that counts the Records the gate would stop."""
    def f(value, spec):
        return "-" if value is None else format(value, spec)
    lines = ["id                     seconds  segs  chars  c/s   lang  mean_lp  min_lp  lp<-1  mean_nsp  max_nsp  repeat  gate"]
    stopped = judged = skipped = 0
    for rec_id, n in rows:
        if n is None:
            lines.append(f"{rec_id}  no Transcription")
            continue
        if n["corrected"]:  # the real run skips the gate for a Correction, so it is not judged here
            skipped += 1
            mark = "skip"
        else:
            judged += 1
            stop = gate_reason(n, gate) is not None
            stopped += stop
            mark = "STOP" if stop else "-"
        lines.append(f"{rec_id}  {f(n['seconds'], '7.0f')}  {n['segments']:>4}  {n['chars']:>5}  "
                     f"{f(n['chars_per_second'], '4.1f')}  {n['language'] or '-':>4}  "
                     f"{f(n['mean_logprob'], '7.2f')}  {f(n['min_logprob'], '6.2f')}  {f(n['low_share'], '5.2f')}  "
                     f"{f(n['mean_no_speech'], '8.2f')}  {f(n['max_no_speech'], '7.2f')}  "
                     f"{f(n['compress'], '6.2f')}  {mark}")
    if all(v is None for v in gate.values()):
        lines.append("gate off (no thresholds set)")
    else:
        lines.append(f"gate would stop {stopped} of {judged} Record(s) with machine text"
                     + (f"; {skipped} with a Correction skipped" if skipped else ""))
    return lines


# ---- ask ----------------------------------------------------------------------------------------------------

def check_host(host: str) -> str:
    """Refuse every host but this machine: a text sent elsewhere would be a remote LLM call."""
    parsed = urllib.parse.urlparse(host)
    if parsed.scheme != "http" or parsed.hostname not in LOOPBACK:
        raise TrialError(f"refused: {host} is not a local Ollama (only http://127.0.0.1, localhost or [::1]). "
                         "A remote model needs an ADR first (AGENTS.md).")
    return host.rstrip("/")


def build_payload(text: str, model: str, num_ctx: int, think: bool = False, prompt_name: str = DEFAULT_PROMPT,
                  entries: tuple = ()) -> dict:
    payload = {
        "model": model,
        "messages": items.build_messages(text, entries, prompt_name),
        "format": items.SCHEMAS[prompt_name],
        "stream": False,
        "options": {"temperature": 0, "num_ctx": num_ctx},
    }
    if model.lower().startswith(("qwen3", "gemma4")):
        # docs.ollama.com/capabilities/thinking; `ollama show qwen3:14b` lists the levels false, true.
        # Gemma 4 thinks by default: without think false it filled the whole context with thinking (2026-12-01).
        # Gemma 3 has no thinking metadata, so it gets no field.
        payload["think"] = think
    elif think:
        raise TrialError("--think works only with a qwen3 or gemma4 model (the other models have no thinking switch here)")
    return payload


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # a loopback server must not send the text on to another host


def ollama_client(host: str, show_body: bool = True):
    """A function that posts one chat payload to the local Ollama and returns the decoded answer.

    `show_body` False keeps an HTTP error body out of the message: it can repeat the prompt (Name list).
    """
    opener = urllib.request.build_opener(_NoRedirect)

    def client(payload: dict) -> dict:
        request = urllib.request.Request(f"{host}/api/chat", data=json.dumps(payload).encode("utf-8"),
                                         headers={"Content-Type": "application/json"}, method="POST")
        try:
            with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")[:300] if show_body else "(body not shown)"
            raise TrialError(f"Ollama answered HTTP {exc.code}: {body}") from None
        except (urllib.error.URLError, ConnectionError, TimeoutError) as exc:
            raise TrialError(f"cannot reach Ollama at {host} ({exc}). Is it running? Try: ollama serve") from None
        except ValueError as exc:
            raise TrialError(f"Ollama sent an answer that is not JSON: {exc}") from None
    return client


# ---- check --------------------------------------------------------------------------------------------------

def parse_answer(content: str) -> dict:
    """items.parse_answer, with the failure as a BadAnswer of this script (one clip fails, the others run)."""
    try:
        return items.parse_answer(content)
    except items.BadAnswer as exc:
        raise BadAnswer(str(exc)) from None


def capitalise_names(text: str, list_words: list[str]) -> str:
    """Give a capital first letter to each word that is a form of a capitalised Name list word (name_list.present).

    For lowercase ASR text (Aalto trial). A word that only starts with a name (sadeturvaistuin) also gets one.
    """
    names = [w for w in list_words if w[:1].isupper()]
    if not names:
        return text

    def fix(match: re.Match) -> str:
        word = match.group(0)
        return word[:1].upper() + word[1:] if name_list.present(word, names) else word

    return re.sub(r"\w+", fix, text)


def _fold(word: str) -> str:
    """Casefolded, accents removed (Markéta: marketa)."""
    return "".join(c for c in unicodedata.normalize("NFD", word.casefold()) if not unicodedata.combining(c))


def _one_edit(a: str, b: str) -> bool:
    """True when a and b differ by exactly one letter change, added letter or dropped letter."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    short, long = (a, b) if len(a) < len(b) else (b, a)
    return any(long[:i] + long[i + 1:] == short for i in range(len(long)))


def fix_names(text: str, list_words: list[str]) -> tuple[str, list[tuple[str, str]]]:
    """(text, fixes): a capitalised word whose start is one edit away from a capitalised Name list word of 4 or
    more letters gets that name as its start, the ending kept (Zaden: Saden). Lowercase words are not touched.
    """
    names = [w for w in list_words if w[:1].isupper() and len(w) >= 4]
    fixes = []

    def fix(match: re.Match) -> str:
        word = match.group(0)
        if not word[:1].isupper():
            return word
        folded = _fold(word)
        for name in names:
            target = _fold(name)
            if folded.startswith(target):
                return word  # already the name (or a form of it)
        for name in names:
            target = _fold(name)
            for size in (len(target) - 1, len(target), len(target) + 1):
                if 0 < size <= len(word) and _one_edit(folded[:size], target):
                    new = name + word[size:]
                    fixes.append((word, new))
                    return new
        return word

    return re.sub(r"\w+", fix, text), fixes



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


def gate_state(gate: dict) -> str:
    return "off (no thresholds set)" if all(v is None for v in gate.values()) else "passed"


def render(rec_id: str, source: str, model: str, seconds: float, gate: str, data: dict | None,
           gist_problems: list[str], checked: list[dict], merged: int, warnings: list[str],
           tags: tuple[str, ...] = (), show_dropped: bool = False, type_and_span: bool = False) -> list[str]:
    """`type_and_span` (default run, slice C): no gist and no summary line, not even a word about them."""
    lines = [f"{rec_id}  {source}  model {model}  {seconds:.1f} s  gate {gate}" + "".join(f"  {t}" for t in tags)]
    lines += warnings
    if data is None or data["text_quality"] == "unclear":
        lines.append(UNCLEAR_LINE)
        if type_and_span:
            if data is not None and data["items"]:
                lines.append("(the model also returned items; ignored)")
        elif data is not None and (data["items"] or data["gist"]):
            lines.append("(the model also returned a gist or items; ignored)")
        return lines
    if type_and_span:
        pass
    elif not data["gist"].strip():
        lines.append("gist: (none)")
    elif gist_problems:
        lines.append("CHECK: gist line dropped: " + "; ".join(gist_problems))
        if show_dropped:  # the private report only: a name error in a dropped line still counts
            lines.append(f"gist (DROPPED): {data['gist']}")
    else:
        lines.append(f"gist (machine-written): {data['gist']}")
    if not checked:
        lines.append("no items (the model found nothing worth keeping)")
    for n, item in enumerate(checked, 1):
        label = item["type"] + (f": {item['other_name']}" if item["type"] == "other" else "")
        label += ", scene" if item.get("scene") else ""
        if item["question_todo"]:
            label = "NOT a todo: question"
        lines.append(f"{n}. [{label}]" + ("  UNSURE" if item["unsure"] else ""))
        if type_and_span:
            pass
        elif item["show_summary"]:
            lines.append(f"   summary (machine-written): {item['summary']}")
        elif show_dropped:
            lines.append(f"   summary (DROPPED): {item['summary']}")
        lines.append(f"   span: \"{item['span']}\"")
        for problem in item["problems"]:
            lines.append(f"   CHECK: {problem}")
    bad_span = sum(not i["span_ok"] for i in checked)
    dropped = sum(any(p.startswith("summary line dropped") for p in i["problems"]) for i in checked)
    unsure = sum(i["unsure"] for i in checked)
    questions = sum(i["question_todo"] for i in checked)
    lines.append(f"items {len(checked)}; unsure {unsure}; span not in text {bad_span}; "
                 + ("" if type_and_span else f"summary dropped {dropped}; ")
                 + f"merged {merged}" + (f"; todo from a question {questions}" if questions else ""))
    return lines


# ---- run ----------------------------------------------------------------------------------------------------

def ask(client, payload: dict, rec_id: str, num_ctx: int, clock, out) -> tuple[dict, dict, dict, float]:
    """One model call: (answer data, message, response, seconds)."""
    started = clock()
    response = client(payload)
    seconds = clock() - started
    message = response.get("message") if isinstance(response, dict) else None
    if not isinstance(message, dict) or not isinstance(message.get("content"), str):
        raise TrialError("Ollama's answer has no message content")
    try:
        data = parse_answer(message["content"])
    except BadAnswer as exc:
        # A cut answer is likely when thinking fills the context: say why, with no content.
        for line in context_warnings(response, num_ctx):
            out(line)
        raise BadAnswer(f"{rec_id}: {exc}") from None
    return data, message, response, seconds


def answer_lines(rec_id: str, source: str, args, gate: str, text: str, data: dict, message: dict, response: dict,
                 seconds: float, list_words: list[str] | None = None, extra_tags: tuple[str, ...] = (),
                 show_dropped: bool = False, type_and_span: bool = False) -> tuple[list[str], list[dict], list[str]]:
    """Check one answer and render it: (lines, checked items, gist problems).

    `type_and_span` (default run): no guard on the gist or a summary line, and they are not shown.
    """
    tags = ()
    if not args.default_run:  # an explicit --prompt is a test option, also --prompt notes
        tags += (f"prompt {args.prompt}",)
    if args.think:
        # Only the length of the thinking text is shown, never the text itself.
        thinking = message.get("thinking")
        size = len(thinking) if isinstance(thinking, str) else 0
        tags += (f"think on, {size} thinking chars" if size else "think on, NO thinking returned",)
    good = data["text_quality"] == "good"
    resolved, scene_drops = items.resolve_scenes(data["items"], text) if good else ([], {})
    checked, merged = check_items(resolved, text, list_words, guard=not type_and_span,
                                  loose=bool(getattr(args, "texts", None))) if good else ([], 0)
    merged += len(scene_drops.get("scene_overlap", ()))
    gist_problems = guard_problems(data["gist"], text, "text", list_words) \
        if good and data["gist"].strip() and not type_and_span else []
    lines = render(rec_id, source, args.model, seconds, gate, data, gist_problems, checked, merged,
                   context_warnings(response, args.num_ctx), tags + extra_tags, show_dropped, type_and_span)
    return lines + scene_drop_lines(scene_drops), checked, gist_problems


SCENE_DROPS = (("scene_anchor", "DROPPED scene: an anchor is not in the text"),
               ("scene_overlap", "DROPPED scene: it overlaps a longer scene"),
               ("in_scene", "DROPPED inside a scene"))


def scene_drop_lines(drops: dict) -> list[str]:
    """Every item that `resolve_scenes` dropped, with its text (ADR 0005 (o) Q12: the owner judges each one)."""
    lines = []
    for key, label in SCENE_DROPS:
        for item in drops.get(key, ()):
            lines.append(f"{label}: [{item['type']}]  summary: {item['summary']}")
            if item.get("scene"):
                lines.append(f"   span_start: \"{item.get('span_start', '')}\"  span_end: \"{item.get('span_end', '')}\"")
            else:
                lines.append(f"   span: \"{item['span']}\"")
    return lines


def prepare(archive, rec_id: str, machine: bool = False) -> tuple[str, str | None, str, str | None]:
    """(source label, text, gate state, why no model runs). Reads only."""
    record = load_record(archive, rec_id)
    loaded = newest_text(record, machine)
    if loaded is None:
        return "", None, "", "no text yet"
    source, text, corrected = loaded
    gate = gate_state(GATE)
    if corrected:
        gate = "skipped (Correction)"  # a Correction is the owner's own text: the gate judges only machine text
    else:
        numbers = segment_numbers(record)
        reason = gate_reason(numbers, GATE)
        if reason:
            return source, None, gate, f"{source}  quality gate: {reason}"
        if gate != "off (no thresholds set)" and not any(
                numbers and numbers[k] is not None for k in ("mean_no_speech", "chars_per_second", "mean_logprob")):
            gate = "not applied (no numbers)"  # nothing was checked: say so, never "passed"
    return source, text, gate, None


def listen_lines(archive, rec_id: str) -> tuple[list[str], bool] | None:
    """Default run on machine text (slice C, Q7): (header, Listen line and Windows path; audio found).

    None = the newest text is a Correction, or there is no text: the normal path handles it. No gate, no model.
    """
    record = load_record(archive, rec_id)
    loaded = newest_text(record)
    if loaded is None or loaded[2]:
        return None
    lines = [f"{rec_id}  {loaded[0]}"]
    original = store.find_original(archive, record["audio"]["sha256"])
    if original is None:
        return lines + [NOT_FOUND_LINE], False
    lines.append(LISTEN_LINE.format(path=original))
    win = reading.windows_path(original)
    if win:
        lines.append(f"Windows path: {win}")
    return lines, True


def run_one(archive, rec_id: str, args, host: str, client, out, clock) -> bool:
    """One clip in a one-prompt run. False = the clip failed (exit code 2)."""
    if args.default_run and not args.machine_text:
        listen = listen_lines(archive, rec_id)
        if listen is not None:
            for line in listen[0]:
                out(line)
            return listen[1]
    source, text, gate, stop = prepare(archive, rec_id, args.machine_text)
    source, text = swap_text(args, rec_id, source, text, stop)
    if args.fix_names and not stop:
        text, fixes = fix_names(text, args.capital_words)
        out(f"{rec_id}  name fixes {len(fixes)}: " + ", ".join(f"{a} -> {b}" for a, b in fixes))
    if stop:
        out(f"{rec_id}  {stop}")
        out(UNCLEAR_LINE)
        return True
    payload = build_payload(text, args.model, args.num_ctx, args.think, args.prompt)
    data, message, response, seconds = ask(client or ollama_client(host), payload, rec_id, args.num_ctx, clock, out)
    for line in answer_lines(rec_id, source, args, gate, text, data, message, response, seconds,
                             extra_tags=(("machine text test",) if args.machine_text else ())
                             + (("text file test",) if args.texts is not None else ())
                             + (("Name list capitals",) if args.capitalise_names else ())
                             + (("name fix test",) if args.fix_names else ()),
                             type_and_span=args.default_run)[0]:
        out(line)
    return True


# ---- Name list test (ADR 0005 amendment 2026-11-29) ---------------------------------------------------------
# Terminal: counts and ids only. Lines with text go to one private report.

def arm_counts(data: dict, checked: list[dict], gist_problems: list[str], list_words: list[str]) -> dict:
    """Numbers only. `list words written` counts the gist and every summary line, dropped ones too."""
    good = data["text_quality"] == "good"
    lines = ([data["gist"]] if good else []) + [i["summary"] for i in checked]
    problems = gist_problems + [p for i in checked for p in i["summary_problems"]]
    return {
        "unclear": int(not good), "items": len(checked),
        **{kind: sum(i["type"] == kind for i in checked) for kind in TYPES},
        "span not in text": sum(not i["span_ok"] for i in checked),
        "summaries dropped": sum(bool(i["summary_problems"]) for i in checked),
        "gist dropped": int(bool(gist_problems)),
        "list names flagged": sum(p.startswith("list name ") for p in problems),
        "other names flagged": sum(p.startswith("name ") for p in problems),
        "list words written": sum(len(written_list_words(unicodedata.normalize("NFC", line), list_words))
                                  for line in lines),
    }


NAME_LIST_KEYS = ("span not in text", "summaries dropped", "gist dropped", "list names flagged",
                  "other names flagged", "list words written", "unclear")
PROMPTS_KEYS = ("span not in text", "summaries dropped", "gist dropped", "family words flagged",
                "other names flagged", "voice lines", "unclear")
SCENE_KEYS = ("scenes", "in scene", "scene anchor")  # shown when one arm is `scenes`


def counts_text(c: dict, keys: tuple[str, ...] = NAME_LIST_KEYS) -> str:
    kinds = ", ".join(f"{kind} {c[kind]}" for kind in TYPES if c[kind])
    rest = "  ".join(f"{key} {c[key]}" for key in keys)
    return f"items {c['items']}" + (f" ({kinds})" if kinds else "") + f"  {rest}"


def keep_report(report: list[str], head: int, out) -> None:
    """Write the private report when any clip added lines to it."""
    if len(report) > head:
        path = benchmark.write_report("\n".join(report) + "\n", backup_log.state_root() / REPORT_DIR,
                                      prefix="summary")
        out(f"private report (text and names): {path}")


def swap_text(args, rec_id: str, source, text, stop):
    """With --text-file the Record's own gate result stands; only the text is swapped (all three run paths)."""
    if args.texts is None or stop:
        return source, text
    if rec_id not in args.texts:
        raise ClipError(f"{rec_id}: not in the --text-file")
    text = args.texts[rec_id]
    if args.capitalise_names:
        text = capitalise_names(text, args.capital_words)
    return f"text file {args.text_file_name}", text


def run_clip_name_list(archive, rec_id: str, args, names, client, out, report: list[str], clock) -> dict | None:
    """Every arm for one clip: {arm: counts}, or None when no model ran."""
    source, text, gate, stop = prepare(archive, rec_id, args.machine_text)
    source, text = swap_text(args, rec_id, source, text, stop)
    if stop:
        out(f"{rec_id}  no model run ({'quality gate' if source else 'no text'})")
        report.extend(["", f"{rec_id}  {stop}", UNCLEAR_LINE])
        return None
    list_words = names.words()
    matched = tuple(name_list.matching_entries(text, names))
    results, plain = {}, None  # plain: the counts of a run without entries
    for arm in ARMS[args.name_list]:
        entries = matched if arm == "on" else ()
        label = f"{rec_id}  {arm:<3}"
        if not entries and plain is not None:
            results[arm] = plain
            out(f"{label}  same prompt as off (no matching entry)")
            report.extend(["", f"{rec_id}  name list {arm}: same prompt as off (no matching entry)"])
            continue
        payload = build_payload(text, args.model, args.num_ctx, args.think, args.prompt, entries)
        data, message, response, seconds = ask(client, payload, rec_id, args.num_ctx, clock, out)
        lines, checked, gist_problems = answer_lines(
            rec_id, source, args, gate, text, data, message, response, seconds, list_words,
            (f"name list {arm}, entries sent {len(entries)}",) + (("machine text test",) if args.machine_text else ()),
            show_dropped=True)
        report.extend(["", *lines])
        results[arm] = arm_counts(data, checked, gist_problems, list_words)
        if not entries:
            plain = results[arm]
        for warning in context_warnings(response, args.num_ctx):
            out(warning)
        out(f"{label}  entries sent {len(entries)}  {counts_text(results[arm])}")
    return results


def run_name_list(archive, args, host: str, client, out, clock) -> int:
    names = name_list.load(archive.root, notice=out)
    if names is None:
        raise TrialError(f"--name-list needs {name_list.FILE} in the archive root")
    client = client or ollama_client(host, show_body=False)
    header = f"name list: {len(names.words())} words (sha {names.sha256[:8]})"
    out(header)
    report = [f"# Summary trial, Name list {args.name_list}, {datetime.now():%Y-%m-%d %H:%M}", "",
              f"**{REPORT_NOTE}**", "", f"model {args.model}, prompt {args.prompt}, {header}"]
    head = len(report)
    clips, failed = [], False
    try:
        for rec_id in args.ids:
            try:
                results = run_clip_name_list(archive, rec_id, args, names, client, out, report, clock)
            except ClipError as exc:
                print(f"error: {exc}", file=sys.stderr)
                failed = True
                continue
            if results is not None:
                clips.append(results)
        out(f"totals over {len(clips)} of {len(args.ids)} clips")
        for arm in ARMS[args.name_list] if clips else ():
            total = {key: sum(c[arm][key] for c in clips) for key in clips[0][arm]}
            out(f"total  {arm:<3}  {counts_text(total)}")
    finally:  # also after Ctrl-C or a dead server: keep what the model already answered
        keep_report(report, head, out)
    return 2 if failed else 0


# ---- Two or more prompts (ADR 0005 amendment 2026-11-29, voice) ---------------------------------------------
# Terminal: counts and ids only. Lines with text go to one private report.

def prompt_counts(data: dict, checked: list[dict], gist_problems: list[str], scene_drops: dict | None = None) -> dict:
    """Numbers only. `voice lines` counts the gist and every summary line, dropped ones too."""
    good = data["text_quality"] == "good"
    lines = ([data["gist"]] if good else []) + [i["summary"] for i in checked]
    problems = gist_problems + [p for i in checked for p in i["summary_problems"]]
    return {
        "unclear": int(not good), "items": len(checked),
        **{kind: sum(i["type"] == kind for i in checked) for kind in TYPES},
        "span not in text": sum(not i["span_ok"] for i in checked),
        "summaries dropped": sum(bool(i["summary_problems"]) for i in checked),
        "gist dropped": int(bool(gist_problems)),
        "family words flagged": sum(p.startswith("family word ") for p in problems),
        "other names flagged": sum(p.startswith("name ") for p in problems),
        "voice lines": sum(voice_line(line) for line in lines),
        "scenes": sum(bool(i.get("scene")) for i in checked),
        "in scene": len((scene_drops or {}).get("in_scene", ())),
        "scene anchor": len((scene_drops or {}).get("scene_anchor", ())),
    }


def prompt_keys(args) -> tuple[str, ...]:
    return PROMPTS_KEYS + (SCENE_KEYS if "scenes" in args.prompts else ())


def run_clip_prompts(archive, rec_id: str, args, client, out, report: list[str], clock, width: int) -> dict | None:
    """Every prompt for one clip: {prompt: counts}, or None when no model ran."""
    source, text, gate, stop = prepare(archive, rec_id, args.machine_text)
    source, text = swap_text(args, rec_id, source, text, stop)
    if stop:
        out(f"{rec_id}  no model run ({'quality gate' if source else 'no text'})")
        report.extend(["", f"{rec_id}  {stop}", UNCLEAR_LINE])
        return None
    results = {}
    for name in args.prompts:
        arm_args = argparse.Namespace(**{**vars(args), "prompt": name})
        payload = build_payload(text, args.model, args.num_ctx, args.think, name)
        data, message, response, seconds = ask(client, payload, rec_id, args.num_ctx, clock, out)
        lines, checked, gist_problems = answer_lines(rec_id, source, arm_args, gate, text, data, message, response,
                                                     seconds, show_dropped=True)
        report.extend(["", *lines])
        scene_drops = items.resolve_scenes(data["items"], text)[1] if data["text_quality"] == "good" else {}
        results[name] = prompt_counts(data, checked, gist_problems, scene_drops)
        for warning in context_warnings(response, args.num_ctx):
            out(warning)
        out(f"{rec_id}  {name:<{width}}  {counts_text(results[name], prompt_keys(args))}")
    return results


def run_prompts(archive, args, host: str, client, out, clock) -> int:
    client = client or ollama_client(host, show_body=False)  # an error body can repeat the text
    width = max(len(name) for name in args.prompts)
    header = f"prompts {', '.join(args.prompts)}"
    out(header)
    report = [f"# Summary trial, prompts {','.join(args.prompts)}, {datetime.now():%Y-%m-%d %H:%M}", "",
              f"**{REPORT_NOTE}**", "", f"model {args.model}, {header}"]
    head = len(report)
    clips, failed = [], False
    try:
        for rec_id in args.ids:
            try:
                results = run_clip_prompts(archive, rec_id, args, client, out, report, clock, width)
            except ClipError as exc:
                print(f"error: {exc}", file=sys.stderr)
                failed = True
                continue
            if results is not None:
                clips.append(results)
        out(f"totals over {len(clips)} of {len(args.ids)} clips")
        for name in args.prompts if clips else ():
            total = {key: sum(c[name][key] for c in clips) for key in clips[0][name]}
            out(f"total  {name:<{width}}  {counts_text(total, prompt_keys(args))}")
    finally:  # also after Ctrl-C or a dead server: keep what the model already answered
        keep_report(report, head, out)
    return 2 if failed else 0


def run(argv: list[str], client=None, out=print, clock=time.monotonic) -> int:
    parser = argparse.ArgumentParser(description="Trial: items in Records' text, from a local model.")
    parser.add_argument("ids", nargs="*", help="Record ids, for example rec-0123456789abcdef")
    parser.add_argument("--all", action="store_true",
                        help="with --numbers: every Record that has a Transcription, instead of ids")
    parser.add_argument("--archive", default=os.environ.get("VOICE_ARCHIVE_ROOT"),
                        help="archive root (or set VOICE_ARCHIVE_ROOT)")
    parser.add_argument("--numbers", action="store_true",
                        help="print segment numbers per Record (no text, no model) for the quality gate")
    parser.add_argument("--model", default=DEFAULT_MODEL, help=f"Ollama model tag (default {DEFAULT_MODEL})")
    parser.add_argument("--think", action="store_true",
                        help="ask the model to think first (qwen3 only). The thinking text is never printed")
    parser.add_argument("--prompt", default=None,  # None = a default run (slice C)
                        help=f"test option: named prompt variant: {', '.join(sorted(PROMPTS))}. Without it, a default "
                             f"run sends {DEFAULT_PROMPT} on a Correction and shows type and span only, and gives the "
                             "Listen line on a Transcription. Any explicit --prompt shows the gist and summary lines. "
                             "Two or more with commas (grouped,notes): counts here, lines in a private report")
    parser.add_argument("--machine-text", action="store_true",
                        help="test option: run the gate and the model on the newest Transcription, also when a "
                             "Correction exists; type and span only, or summary lines with one explicit --prompt")
    parser.add_argument("--text-file", default=None,
                        help="test option (Aalto ASR trial, LOG 2026-12-01), with --machine-text: a JSON file "
                             "{rec-id: text} whose text replaces the Transcription; the Record's gate result stays; "
                             "the span check also ignores punctuation")
    parser.add_argument("--capitalise-names", action="store_true",
                        help="test option, with --text-file: capital first letter on Name list words before the model")
    parser.add_argument("--fix-names", action="store_true",
                        help="test option, with --machine-text: a capitalised word one edit away from a Name list "
                             "name becomes that name before the model (Zaden: Saden)")
    parser.add_argument("--name-list", choices=sorted(ARMS),
                        help="test the Name list in the prompt: counts here, lines in a private report")
    parser.add_argument("--host", default=DEFAULT_HOST, help="local Ollama URL (loopback only)")
    parser.add_argument("--num-ctx", type=int, default=DEFAULT_NUM_CTX,
                        help=f"context tokens (default {DEFAULT_NUM_CTX}; Ollama's own default is 4k below 24 GiB VRAM)")
    args = parser.parse_args(argv)
    if args.all and (args.ids or not args.numbers):
        parser.error("--all works only with --numbers and no ids")
    if not args.all and not args.ids:
        parser.error("give Record ids (or --numbers --all)")
    if args.name_list and args.numbers:
        parser.error("--name-list does not work with --numbers")
    args.default_run = args.prompt is None
    if args.default_run:
        args.prompt = DEFAULT_PROMPT
    args.prompts = args.prompt.split(",")
    if args.machine_text and args.numbers:  # --name-list: LOG 2026-12-01 Q4
        parser.error("--machine-text does not work with --numbers")
    if args.fix_names and "," in args.prompt:  # the two-prompt path does not apply the fix
        parser.error("--fix-names does not work with two or more prompts")
    args.texts = None
    if args.text_file:
        if not args.machine_text:
            parser.error("--text-file works only with --machine-text")
        try:
            texts = json.loads(Path(args.text_file).read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            parser.error(f"cannot read --text-file: {exc}")
        if not isinstance(texts, dict) or not all(isinstance(v, str) for v in texts.values()):
            parser.error("--text-file must hold a JSON object {rec-id: text}")
        args.texts, args.text_file_name = texts, Path(args.text_file).name
    if args.fix_names and not args.machine_text:
        parser.error("--fix-names works only with --machine-text")
    if args.capitalise_names and not args.text_file:
        parser.error("--capitalise-names works only with --text-file")
    for name in args.prompts:
        if name not in PROMPTS:
            parser.error(f"unknown prompt variant {name!r} (choose from {', '.join(sorted(PROMPTS))})")
    if len(set(args.prompts)) != len(args.prompts):
        parser.error("a prompt variant is named twice")
    if len(args.prompts) > 1 and (args.name_list or args.numbers):
        parser.error("two or more prompts do not work with --name-list or --numbers")
    failed = False
    try:
        host = check_host(args.host)
        if not args.archive:
            raise TrialError("no archive root: use --archive or VOICE_ARCHIVE_ROOT")
        archive = arch.open_archive(Path(args.archive))
        migrate.require_current_schema(archive, "summary_trial")
        if args.numbers:
            rows = []
            ids = transcribed_ids(archive) if args.all else args.ids
            for rec_id in ids:
                try:
                    rows.append((rec_id, segment_numbers(load_record(archive, rec_id))))
                except NoSuchRecord as exc:
                    print(f"error: {exc}", file=sys.stderr)
                    failed = True
            for line in numbers_table(rows, GATE):
                out(line)
            return 2 if failed else 0
        if args.capitalise_names or args.fix_names:  # before the --name-list branch, which needs them too
            names = name_list.load(archive.root, notice=out)
            if names is None:
                raise TrialError("--capitalise-names and --fix-names need a Name list file in the Archive root")
            args.capital_words = names.words()
        if args.name_list:
            return run_name_list(archive, args, host, client, out, clock)
        if len(args.prompts) > 1:
            return run_prompts(archive, args, host, client, out, clock)
        for number, rec_id in enumerate(args.ids):
            if number:
                out("")
            try:
                if not run_one(archive, rec_id, args, host, client, out, clock):
                    failed = True
            except ClipError as exc:
                print(f"error: {exc}", file=sys.stderr)
                failed = True
        return 2 if failed else 0
    except (TrialError, arch.ArchiveError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
