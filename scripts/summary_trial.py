"""Trial: ask a local model for items (memory, todo, memo, other) from one Record's text.

This is a trial script, not a product feature. It reads Records and prints the result.

A default run (no --prompt; ADR 0005 amendment 2026-11-30, slice C) works on the newest text:
- A Correction goes to a local Ollama server on this machine with the `notes` prompt. Each item shows its type,
  the unsure flag and the Span only: no gist, no summary line, no guard message on them.
- A Transcription (machine text) goes to no model and no quality gate. It gets the Listen line with the path of
  the Original. A missing Original gives exit code 2.
- Test option --machine-text (machine-text item test, LOG 2026-12-01): the newest Transcription goes through the
  quality gate and the `notes` prompt, also when a Correction exists; the output is the same type and span only.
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

DEFAULT_MODEL = "qwen3:14b"
DEFAULT_HOST = "http://127.0.0.1:11434"
DEFAULT_NUM_CTX = 8192
LOOPBACK = {"127.0.0.1", "localhost", "::1"}
TYPES = ("memory", "todo", "memo", "other")
UNCLEAR_LINE = "text unclear, please listen"
LISTEN_LINE = "machine text only, listen to the clip: {path}"  # GLOSSARY: Listen line (slice C)
NOT_FOUND_LINE = "audio NOT FOUND in the Archive root (run verify)"
TIMEOUT_SECONDS = 600  # the first load of a 9 GB model is slow
CONTEXT_WARN_FRACTION = 0.9
GUARD_PREFIX = 5  # names are compared on their first 5 letters (ADR 0005)

# The quality gate (slice A2b). None = that check is off. Values come from the owner's table of 16 clips (2026-11-22):
# the two clips that were silence or child noise had a mean no_speech_prob of 0.47 and 0.58 and all 14 others 0.01 to 0.13; the clips that were
# mostly child speech had 0.4 and 0.5 characters per second and the good clips 2.3 or more. avg_logprob overlapped
# (a good clip had -0.66, a garbled one -0.63), so -1.0 (the level where Whisper itself retries) is only a safety net.
# The repeat ratio and the language did not separate the clips and are not used. The segment numbers are per 30 s
# window: all segments of one window share them.
GATE = {"max_mean_no_speech": 0.30, "min_chars_per_second": 1.0, "min_mean_logprob": -1.0}

SCHEMA = {
    "type": "object",
    "properties": {
        "text_quality": {"type": "string", "enum": ["good", "unclear"]},
        "gist": {"type": "string"},
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "type": {"type": "string", "enum": list(TYPES)},
                    "other_name": {"type": "string"},
                    "span": {"type": "string"},
                    "summary": {"type": "string"},
                    "unsure": {"type": "boolean"},
                },
                "required": ["type", "other_name", "span", "summary", "unsure"],
            },
        },
    },
    "required": ["text_quality", "gist", "items"],
}

PROMPT = """You read one machine-made transcript (speech recognition) of a voice recording made by a Finnish family.
The text may be in Finnish, in Czech or in both. It may contain recognition errors.

First write "gist": one line in English that says what the recording is about. Use only what the text says.
Then list the items worth keeping. Item types:
- memory: a short account of something that happened.
- todo: something the speaker intends or must do LATER (a future intention or an obligation). A present action
  ("I am going there") is not a todo. A wish about the moment ("let us have a drink") is not a todo.
- memo: a thought, an idea or a note the speaker would want to keep.
- other: anything else worth keeping. Put a short label in other_name. For the other types, other_name is "".

Rules:
1. "span" is copied exactly from the transcript, character by character, as one continuous span.
2. "summary" is one line in English. It holds only facts that are in the span. Write names as they are in the
   span. Do not add a name, a date, a number, a time or a deadline that is not in the span.
3. Add an item only if the speaker would still care about it in a week. Skip small talk and trivia. Missing an
   item is better than inventing one. Do not repeat an item.
4. If a part is garbled or you are not sure, set "unsure" to true for that item.
5. If the whole text is garbled or has no clear meaning, set "text_quality" to "unclear", "gist" to "" and
   return no items. Do not guess.
6. If nothing is worth keeping, set "text_quality" to "good", write the gist and return no items.

Answer with JSON only. It must match this JSON schema:
{schema}
"""

# A variant is a named whole prompt, never a patch on one clip. "a2b" was the default until slice C. "grouped" adds one rule in
# positive wording only (owner rule 2026-11-22: one account is one Memory): the A3 negative rules did not hold.
_GROUP_OLD = '1. "span" is copied exactly from the transcript, character by character, as one continuous span.\n'
_GROUP_NEW = (_GROUP_OLD + "   One story or one topic is one item: put all its sentences in one item, with one span that holds\n"
              "   them all.\n")
assert _GROUP_OLD in PROMPT
_GROUPED = PROMPT.replace(_GROUP_OLD, _GROUP_NEW)
# "notes" is grouped with two blocks replaced (ADR 0005 amendment 2026-11-29, voice): the gist is a topic list,
# and a summary line has no subject. The last sentence of rule 2 keeps its old negative wording on purpose.
_GIST_OLD = 'First write "gist": one line in English that says what the recording is about. Use only what the text says.\n'
_GIST_NEW = ('First write "gist": one line in English that lists one to five topics of the recording, separated by commas. A topic\n'
             'is a thing, a place, an activity or a person, in one to three words. Write the topics in lower case; a name keeps\n'
             'its capital. Use only topics that the text mentions.\n')
_RULE2_OLD = ('2. "summary" is one line in English. It holds only facts that are in the span. Write names as they are in the\n'
              '   span. Do not add a name, a date, a number, a time or a deadline that is not in the span.\n')
_RULE2_NEW = ('2. "summary" is one short note in English with no subject, like a diary entry: begin with the verb or the thing.\n'
              '   When the text says that another person did something, begin with that person. Refer to a person with the text\'s\n'
              '   own word for them: a name exactly as it is in the span, a family word in English. Where you would write "he" or\n'
              '   "she", repeat that word. With no such word, leave the person out. Say who did something only when the text says\n'
              '   who. Join a place or a reason to an event only when the text joins them. It holds only facts that are in the\n'
              '   span. Write names as they are in the span. Do not add a name, a date, a number, a time or a deadline that is\n'
              '   not in the span.\n')
assert _GIST_OLD in _GROUPED and _RULE2_OLD in _GROUPED
_NOTES = _GROUPED.replace(_GIST_OLD, _GIST_NEW).replace(_RULE2_OLD, _RULE2_NEW)
# "notes_fi" is notes with the summary line in Finnish (owner grilling 2026-11-30, after the holdout: one trial run,
# then Finnish lines or type and span only). The gist stays English: slice C removes it. The family-word guard
# checks English words only, so it never drops a Finnish line (known gap).
_FI = (("one short note in English with no subject", "one short note in Finnish with no subject"),
       ("a family word in English", "a family word in Finnish"))
assert all(_NOTES.count(old) == 1 for old, _ in _FI)
_NOTES_FI = _NOTES
for _old, _new in _FI:
    _NOTES_FI = _NOTES_FI.replace(_old, _new)
# "fewshot" is notes plus three fictional examples before the answer line (ADR 0005 amendment 2026-12-02 (n)). The text
# of the examples is in that amendment; it is invented, so no real clip leaves the machine. Braces are doubled
# because PROMPTS entries go through str.format.
_EXAMPLES = (
    ("No niin, pitää muistaa soittaa huomenna hammaslääkärille ja varata aika Ollille. Ja sitten se pesukone, se vuotaa "
     "taas, pitäis kutsua huoltomies ennen perjantaita.",
     {"text_quality": "good", "gist": "dentist, washing machine, Olli", "items": [
         {"type": "todo", "other_name": "", "span": "pitää muistaa soittaa huomenna hammaslääkärille ja varata aika Ollille",
          "summary": "Call the dentist tomorrow and book an appointment for Olli", "unsure": False},
         {"type": "todo", "other_name": "", "span": "se pesukone, se vuotaa taas, pitäis kutsua huoltomies ennen perjantaita",
          "summary": "Call a repairman before Friday because the washing machine leaks again", "unsure": False}]}),
    ("Tänään käytiin Tiinan kanssa uimahallissa. Se oli ensimmäinen kerta kun Tiina uskalsi hypätä syvään päähän, ja se "
     "oli tosi ylpeä itsestään. Sitten syötiin makkaraa ja mentiin kotiin.",
     {"text_quality": "good", "gist": "swimming hall, Tiina", "items": [
         {"type": "memory", "other_name": "",
          "span": "Se oli ensimmäinen kerta kun Tiina uskalsi hypätä syvään päähän, ja se oli tosi ylpeä itsestään",
          "summary": "Tiina dared to jump into the deep end for the first time and was proud", "unsure": False}]}),
    ("Joo no ihan hyvin. Mitäs sulle kuuluu. Joo kyllä, kyllä se sieltä. Okei moi moi.",
     {"text_quality": "good", "gist": "small talk", "items": []}),
)
_EXAMPLES_BLOCK = "\nExamples. They show the format and what to keep and skip. Do not copy their content.\n" + "".join(
    f"\nExample {n} text: {text}\nExample {n} answer: {json.dumps(answer, ensure_ascii=False)}\n"
    for n, (text, answer) in enumerate(_EXAMPLES, 1))
_ANSWER_MARK = "\nAnswer with JSON only."
assert _NOTES.count(_ANSWER_MARK) == 1
_FEWSHOT = _NOTES.replace(_ANSWER_MARK, _EXAMPLES_BLOCK.replace("{", "{{").replace("}", "}}") + _ANSWER_MARK)
PROMPTS = {"a2b": PROMPT, "grouped": _GROUPED, "notes": _NOTES, "notes_fi": _NOTES_FI, "fewshot": _FEWSHOT}
DEFAULT_PROMPT = "notes"  # slice C (ADR 0005 amendment 2026-11-30); a run without --prompt is a default run


# Added to the prompt only when an entry's word occurs in the text. Fixed before the test run (ADR 0005 2026-11-29).
NAME_BLOCK = """Name list. Each word below names one specific person, place or thing in this transcript.
{entries}
For these words:
- Write the word exactly as the list spells it, also when the transcript has an inflected form. Never translate it.
- Use the note only to understand who or what it is. Do not copy facts from the note into the gist or a summary.
- Do not write a name that is not in the span (for the gist: not in the transcript).
- Never replace another word with a name from the list.
"""
_ANSWER_LINE = "\nAnswer with JSON only."
assert PROMPT.count(_ANSWER_LINE) == 1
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
    prompt = PROMPTS[prompt_name].format(schema=json.dumps(SCHEMA))
    if entries:  # inserted after format(): a note may hold braces
        block = NAME_BLOCK.format(entries="\n".join(f"- {e.word}: {e.note}" for e in entries))
        prompt = prompt.replace(_ANSWER_LINE, "\n" + block + _ANSWER_LINE)
    payload = {
        "model": model,
        "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": text}],
        "format": SCHEMA,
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
    """The model's JSON, checked against the schema in code. Raises TrialError, prints no items."""
    try:
        data = json.loads(content)
    except ValueError as exc:
        raise BadAnswer(f"the model's answer is not JSON ({exc}); no items shown") from None
    if not isinstance(data, dict) or data.get("text_quality") not in ("good", "unclear") \
            or not isinstance(data.get("gist"), str) or not isinstance(data.get("items"), list):
        raise BadAnswer("the model's answer does not match the schema (text_quality, gist, items); no items shown")
    for i, item in enumerate(data["items"], 1):
        ok = isinstance(item, dict) and item.get("type") in TYPES \
            and all(isinstance(item.get(k), str) for k in ("other_name", "span", "summary")) \
            and isinstance(item.get("unsure"), bool)
        if not ok:
            raise BadAnswer(f"item {i} does not match the schema; no items shown")
    return data


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


# Words that carry a checkable fact, as keys: ("number", 8), ("date", "mon"), ("time", "tomorrow"). A key in the
# summary must also be in the source, in either language. Finnish words are stems (prefix match, including the
# slang kasi, ysi, seiska); English words are whole words, days and months only when capitalised ("may" is a verb).
# "one" is left out: too common in English ("no one"). Known gaps: other times in words ("next week", "tonight")
# and a name at the start of a sentence.
_NUMBER_STEMS = {
    1: ("yksi", "yhden", "yhtä", "ykkö"), 2: ("kaksi", "kahden", "kahta", "kahte", "kahdel", "kakko"),
    3: ("kolme", "kolmo"), 4: ("neljä", "neljän", "nelon"), 5: ("viisi", "viiden", "viite", "viitt", "vitonen"),
    6: ("kuusi", "kuuden", "kuute", "kuutt", "kutonen"), 7: ("seitsemä", "seiska"), 8: ("kahdeksa", "kahdeks", "kasi"),
    9: ("yhdeksä", "yhdeks", "ysi"), 10: ("kymmen", "kymppi"), 100: ("sadan",),
}
_DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_FI_DAYS = ("maanantai", "tiistai", "keskiviikko", "torstai", "perjantai", "lauantai", "sunnuntai")
_EN_DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_FI_MONTHS = ("tammikuu", "helmikuu", "maaliskuu", "huhtikuu", "toukokuu", "kesäkuu", "heinäkuu", "elokuu",
              "syyskuu", "lokakuu", "marraskuu", "joulukuu")
_EN_MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
              "november", "december")
_FI_TIME = {"huomen": "tomorrow", "huomis": "tomorrow", "tänään": "today", "eilen": "yesterday",
            "eilis": "yesterday", "kello": "clock"}
_EN_TIME = {"tomorrow": "tomorrow", "today": "today", "yesterday": "yesterday", "clock": "clock"}

# Holiday names are written with a capital letter in English and without one in Finnish: compared by meaning, so a
# right translation passes and an invented holiday is still flagged. Known gap: "Eve" (jouluaatto) is read as a name.
_FI_HOLIDAYS = {"joulu": "christmas", "pääsiäi": "easter", "juhannu": "midsummer", "halloween": "halloween"}
_EN_HOLIDAYS = {"christmas": "christmas", "easter": "easter", "midsummer": "midsummer", "halloween": "halloween"}

EN_WORDS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
            "eleven": 11, "twelve": 12, "hundred": 100}
FI_EXACT = {"sata": 100, "sataa": 100, "yhteen": 1}  # whole words only: "satama" (harbour), "yhteinen" (common)
EN_DATES = {**dict(zip(_EN_DAYS, _DAYS)), **dict(zip(_EN_MONTHS, _MONTHS))}
_STEMS = sorted(
    [(stem, ("number", value)) for value, stems in _NUMBER_STEMS.items() for stem in stems]
    + [(stem, ("date", key)) for stem, key in zip(_FI_DAYS, _DAYS)]
    + [(stem, ("date", key)) for stem, key in zip(_FI_MONTHS, _MONTHS)]
    + [(stem, ("time", key)) for stem, key in _FI_TIME.items()]
    + [(stem, ("holiday", key)) for stem, key in _FI_HOLIDAYS.items()],
    key=lambda pair: -len(pair[0]))
LABELS = {"number": "number", "date": "date", "time": "time word", "holiday": "holiday name"}
# Capitalised words that are not names: the language adjectives the prompt itself uses, and the short English
# holiday words (guard fix, LOG 2026-12-01 Q3: "Father's Day", "New Year's Eve"). Days, months and the holiday names
# themselves (Christmas ...) are not here: they are compared by meaning above, which is stricter.
NOT_NAMES = {"finnish", "czech", "english", "day", "eve", "new", "year", "valentine", "independence"}
# An all-capital word of 2-4 letters is an acronym (AI, HR, NATO), not a name (Q3).
_ACRONYM = re.compile(r"[A-ZÅÄÖ]{2,4}")

# Family words (ADR 0005 amendment 2026-11-29, voice; table in docs/plans/2026-11-29-voice-slice.md). An English
# family word in a line needs a Finnish or Czech form of the same family member in the source. Stems match the
# start of a source word; the longest stem wins, so "manželka" (wife) is not "manžel" (husband) and "bratranec"
# (cousin) is not "bratr" (brother). A leading "pikku" or "iso" is taken off only when the whole word matches no
# stem, so "isoäiti" stays grandmother and is not mother. Short Czech words match only as exact forms. Left out on
# purpose, because they also mean any man or woman: mies, ukko, muija, eukko, žena.
# member: (English words, stems, exact forms)
FAMILY = {
    "wife": (("wife", "wives"), ("vaimo", "manželk"), ()),
    "husband": (("husband", "husbands"), ("aviomie", "manžel"), ()),
    "child": (("child", "children", "kid", "kids"),
              ("lapsi", "lapse", "lapsu", "lasta", "lasten", "laps", "muksu", "tenav", "penska", "kakara",
               "dítě", "dítět", "dět"), ()),
    "baby": (("baby", "babies"), ("vauva", "mimin"), ()),
    "son": (("son", "sons", "boy", "boys"), ("poika", "poja", "poiki", "poji", "kluk", "klouč"), ("syn",)),
    "daughter": (("daughter", "daughters", "girl", "girls"),
                 ("tytär", "tyttär", "tytt", "tytö", "likka", "likan", "dcer", "holk", "holčič"), ()),
    "mother": (("mother", "mothers", "mom", "mum", "mommy"),
               ("äiti", "äidi", "äite", "mutsi", "mami", "mamin", "matk", "matce"), ("máma",)),
    "father": (("father", "fathers", "dad", "daddy"), ("isä", "isi", "iskä", "faija", "tatín", "otec", "otc"),
               ("táta",)),
    "parent": (("parent", "parents"), ("vanhem", "rodič"), ()),
    "grandmother": (("grandmother", "grandmothers", "grandma", "granny"),
                    ("mummi", "mummo", "mumm", "isoäi", "isoäid", "mamma", "babič"), ()),
    "grandfather": (("grandfather", "grandfathers", "grandpa"),
                    ("vaari", "ukki", "ukin", "pappa", "papa", "paappa", "isois", "děd"), ()),
    "grandparent": (("grandparent", "grandparents"), ("isovanhem", "prarodič"), ()),
    "brother": (("brother", "brothers"), ("veli", "velje", "velji", "broidi", "bratr", "brách"), ()),
    "sister": (("sister", "sisters"), ("sisko", "sisar", "systeri", "sestr", "ségr"), ()),
    "sibling": (("sibling", "siblings"), ("sisaru", "sourozen"), ()),
    "aunt": (("aunt", "aunts"), ("täti", "tädi", "teta", "tety", "tetu", "tetě"), ()),
    "uncle": (("uncle", "uncles"), ("setä", "sedä", "eno", "strýc", "strejd"), ()),
    "cousin": (("cousin", "cousins"), ("serkku", "serku", "bratranec", "sestřenic"), ()),
    "family": (("family", "families"), ("perhe", "rodin"), ()),
}
# A wider word also accepts the source words of the members it covers ("child" passes for a son).
FAMILY_COVERS = {"child": ("son", "daughter", "baby"), "parent": ("mother", "father"),
                 "grandparent": ("grandmother", "grandfather"), "sibling": ("brother", "sister")}
EN_FAMILY = {word: member for member, (words, _, _) in FAMILY.items() for word in words}
FAMILY_ACCEPTS = {member: {member, *FAMILY_COVERS.get(member, ())} for member in FAMILY}
_FAMILY_STEMS = sorted(((stem, member) for member, (_, stems, _) in FAMILY.items() for stem in stems),
                       key=lambda pair: -len(pair[0]))
_FAMILY_EXACT = {form: member for member, (_, _, forms) in FAMILY.items() for form in forms}
_FAMILY_PREFIXES = ("pikku", "iso")


def _family_stem(word: str) -> str | None:
    if word in _FAMILY_EXACT:
        return _FAMILY_EXACT[word]
    for stem, member in _FAMILY_STEMS:
        if word.startswith(stem):
            return member
    return None


def family_member(word: str) -> str | None:
    """The family member that a Finnish or Czech source word names, or None. `word` is lower case."""
    member = _family_stem(word)
    if member is None:
        for prefix in _FAMILY_PREFIXES:
            if word.startswith(prefix) and len(word) > len(prefix):
                member = _family_stem(word[len(prefix):])
                break
    return member


# A voice line (ADR 0005 amendment 2026-11-29, voice): the whole word "I", or "we" or "the speaker" in any case.
# "my", "our" and "us" do not count: the rule names only these three.
_VOICE_I = re.compile(r"(?<![\w-])I(?![\w-])")
_VOICE_OTHER = re.compile(r"(?<![\w-])(?:we|the\s+speaker)(?![\w-])", re.IGNORECASE)


def voice_line(line: str) -> bool:
    return bool(_VOICE_I.search(line) or _VOICE_OTHER.search(line))


def _tokens(text: str) -> list[tuple[str, int]]:
    return [(m.group(), m.start()) for m in re.finditer(r"[^\W\d_]+|\d+", text)]


def _word_key(word: str) -> tuple[str, object] | None:
    if word.isdigit():
        return ("number", int(word))
    lower = word.lower()
    if lower in EN_WORDS:
        return ("number", EN_WORDS[lower])
    if lower in FI_EXACT:
        return ("number", FI_EXACT[lower])
    if word[0].isupper() and lower in EN_DATES:
        return ("date", EN_DATES[lower])
    if lower in _EN_TIME:
        return ("time", _EN_TIME[lower])
    if lower in _EN_HOLIDAYS:
        return ("holiday", _EN_HOLIDAYS[lower])
    for stem, key in _STEMS:
        if lower.startswith(stem):
            return key
    return None


def _keys(text: str) -> set:
    return {key for word, _ in _tokens(text) if (key := _word_key(word)) is not None}


def _sentence_start(text: str, position: int) -> bool:
    before = text[:position].rstrip(" \t\n\"'“”(«")
    return not before or before[-1] in ".!?:"


def written_list_words(line: str, list_words: list[str]) -> list[tuple[str, int, int]]:
    """(word as written, start, end) of every list word that stands in `line` as a whole word, case ignored.

    Stricter than the match on the Span side: on English text a prefix match would catch common words
    ("Ann" in "announced").
    """
    out = []
    for word in list_words:
        pattern = rf"(?<![\w-]){re.escape(word)}(?![\w-])"
        out += [(m.group(), m.start(), m.end()) for m in re.finditer(pattern, line, re.IGNORECASE)]
    return sorted(out, key=lambda hit: hit[1])


def guard_problems(summary: str, source: str, where: str = "span", list_words: list[str] | None = None) -> list[str]:
    """Numbers, dates, time words and names in the summary that are not in the source. Empty list = it passes.

    A family word (wife, child, Grandma ...) needs a Finnish or Czech form of the same member in the source.
    A number, a date (day or month), a time word (tomorrow, today, yesterday, clock) or a holiday name is compared by meaning
    across Finnish and English. A name is a capitalised word that does not start a sentence, is not a language
    adjective, holiday word or acronym (2-4 capitals) and has more than one letter; it counts as found as
    name_in_source says. A name at the start of a sentence is not checked: a known gap. `where` names the source in the
    message: "span" for an Item, "text" for the gist (a Span belongs to an Item).

    With `list_words` (the Name list), a list word anywhere in the summary, in any case, must have a form in the
    source (name_list.present); the other checks skip it.
    """
    source_words = [w.lower() for w, _ in _tokens(source)]
    source_members = {m for w in source_words if (m := family_member(unicodedata.normalize("NFC", w))) is not None}
    source_keys = _keys(source)
    problems = []
    covered = []
    if list_words:
        summary = unicodedata.normalize("NFC", summary)
        found = name_list.present(source, list_words)
        for word, start, end in written_list_words(summary, list_words):
            covered.append(range(start, end))
            if word.casefold() not in found:
                problems.append(f"list name {word} is not in the {where}")
    for word, position in _tokens(summary):
        if any(position in span for span in covered):
            continue
        member = EN_FAMILY.get(word.lower())
        if member is not None:  # checked by meaning, also with a capital ("Grandma"): never as a name
            if not FAMILY_ACCEPTS[member] & source_members:
                problems.append(f"family word {word} is not in the {where}")
            continue
        key = _word_key(word)
        if key is not None:
            if key not in source_keys:
                problems.append(f"{LABELS[key[0]]} {word} is not in the {where}")
        elif len(word) > 1 and word[0].isupper() and word.lower() not in NOT_NAMES \
                and not _ACRONYM.fullmatch(word) and not _sentence_start(summary, position):
            if not name_in_source(word, source, source_words):
                problems.append(f"name {word} is not in the {where}")
    return problems


def name_in_source(word: str, source: str, source_words: list[str]) -> bool:
    """A name counts as found when its first 5 letters start a source word, or when a source word is a form of it
    as in Name list matching (name_list.present: case ignored, Pekka: Pekan), or of its d-to-t form (Kide: Kiteen).
    Guard fix, LOG 2026-12-01 Q3. The d-to-t form is the guard's own: the Name list matching does not use it.
    """
    prefix = word.lower()[:GUARD_PREFIX]
    if any(w.startswith(prefix) for w in source_words):
        return True
    forms = [word]
    at = word.lower().rfind("d")
    if at > 0:
        forms.append(word[:at] + "t" + word[at + 1:])
    return bool(name_list.present(source, forms))


def _no_punctuation(text: str) -> str:
    """Punctuation (Unicode P*) becomes a space, then white space is squashed: for ASR text with no punctuation."""
    return _squash("".join(" " if unicodedata.category(c).startswith("P") else c for c in text))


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


def check_items(items: list[dict], text: str, list_words: list[str] | None = None,
                guard: bool = True, loose: bool = False) -> tuple[list[dict], int]:
    """Add `problems` and `show_summary` to each item, then merge duplicates. Returns (items, merged count).

    Nothing is dropped without a word. The span check ignores case: a model often capitalises the first word of a
    span (slice C). A duplicate has the same type and label and a span that equals, or is inside, the span of
    another item; the item with the longer span stays. `guard` False (default run) skips the summary-line guard.
    `loose` (--text-file): the span check also ignores punctuation, for ASR text that has none (Aalto trial).
    """
    flat = _no_punctuation if loose else _squash
    haystack = flat(text).casefold()
    checked = []
    for item in items:
        problems = []
        span = _squash(item["span"])
        if not span:
            problems.append("span is empty")
        elif flat(span).casefold() not in haystack:
            problems.append("span is NOT in the text (invented?)")
        span_ok = not problems
        # The model ignored the prompt rule "a question is never a todo" (A3 re-run), so code enforces it.
        question_todo = item["type"] == "todo" and ("?" in item["span"] or "？" in item["span"])
        if question_todo:
            problems.append("todo from a question: a question is not a todo")
        summary_problems = guard_problems(item["summary"], item["span"], list_words=list_words) \
            if span_ok and guard else []
        show_summary = span_ok and not summary_problems
        if summary_problems:
            problems.append("summary line dropped: " + "; ".join(summary_problems))
        checked.append({**item, "problems": problems, "show_summary": show_summary, "span_ok": span_ok,
                        "question_todo": question_todo, "squashed": span, "summary_problems": summary_problems})
    kept, merged = [], 0
    for i, item in enumerate(checked):
        duplicate = False
        for j, other in enumerate(checked):
            if i == j or not item["span_ok"] or not other["span_ok"]:
                continue
            if (item["type"], item["other_name"]) != (other["type"], other["other_name"]):
                continue
            if item["squashed"] in other["squashed"] and \
                    (item["squashed"] != other["squashed"] or i > j):
                duplicate = True
                break
        if duplicate:
            merged += 1
        else:
            kept.append(item)
    return kept, merged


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
    checked, merged = check_items(data["items"], text, list_words, guard=not type_and_span,
                                  loose=bool(getattr(args, "texts", None))) if good else ([], 0)
    gist_problems = guard_problems(data["gist"], text, "text", list_words) \
        if good and data["gist"].strip() and not type_and_span else []
    lines = render(rec_id, source, args.model, seconds, gate, data, gist_problems, checked, merged,
                   context_warnings(response, args.num_ctx), tags + extra_tags, show_dropped, type_and_span)
    return lines, checked, gist_problems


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

def prompt_counts(data: dict, checked: list[dict], gist_problems: list[str]) -> dict:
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
    }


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
        results[name] = prompt_counts(data, checked, gist_problems)
        for warning in context_warnings(response, args.num_ctx):
            out(warning)
        out(f"{rec_id}  {name:<{width}}  {counts_text(results[name], PROMPTS_KEYS)}")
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
            out(f"total  {name:<{width}}  {counts_text(total, PROMPTS_KEYS)}")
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
    if args.machine_text and (args.numbers or "," in args.prompt):  # --name-list: LOG 2026-12-01 Q4
        parser.error("--machine-text does not work with --numbers or two or more prompts")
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
        if args.name_list:
            return run_name_list(archive, args, host, client, out, clock)
        if args.capitalise_names or args.fix_names:
            names = name_list.load(archive.root, notice=out)
            if names is None:
                raise TrialError("--capitalise-names and --fix-names need a Name list file in the Archive root")
            args.capital_words = names.words()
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
