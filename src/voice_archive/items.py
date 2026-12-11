"""Items from machine text (ADR 0006, slice 1b): the `notes2` prompt, the answer parser, the span check and the guard.

Moved from scripts/summary_trial.py (plan Q9); the script imports them from here. `run_items` is the product path:
the newest Transcription goes to Privatemode (when the switch in items.toml is on, slice 1c) or to a local Ollama,
and the checked Items are stored in the Record. Nothing here prints or logs transcript text. A Correction never
goes to a model (ADR 0006 Q8).
"""

from __future__ import annotations

import json
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime
from typing import Callable

from . import cloud as cloud_mod
from . import due, migrate, name_list, store
from . import todo_pass as todo_pass_mod
from . import records as rec
from .archive import Archive, ArchiveError, append_change, atomic_write_bytes, dumps_json, lock_with_wait
from .scoring_dates import references, spoken_window


TYPES = ("memory", "todo", "memo", "other")
GUARD_PREFIX = 5  # names are compared on their first 5 letters (ADR 0005)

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
# "scenes" is notes with the two type lines of ADR 0005 amendment (o) Q5 and the scene rules 7 and 8 (Q3). A scene is
# a passage of speech to a child: the model gives two short anchors, the code builds the span (`resolve_scenes`).
# The prompt does not tell the model to skip other items inside a scene: the code drops them, so a trial can list them.
_SCENE_TYPES = (("- memory: a short account of something that happened.\n",
                 "- memory: something that happened, or a family moment recorded as it happens (for example what a child\n"
                 "  says or does).\n"),
                ("- memo: a thought, an idea or a note the speaker would want to keep.\n",
                 "- memo: the speaker's own thought, idea or note to self.\n"))
_RULE6 = '6. If nothing is worth keeping, set "text_quality" to "good", write the gist and return no items.\n'
_SCENE_RULES = ('7. A scene is a passage where an adult mostly speaks to a child. Make one item for each scene: "scene"\n'
                '   true, type "memory", "span" "", "span_start" the first words of the scene and "span_end" its last words,\n'
                '   each copied exactly from the transcript (three to eight words). The summary says what happens in the\n'
                '   scene. A whole recording can be one scene. A scene is always worth keeping.\n'
                '8. For every other item, "scene" is false and "span_start" and "span_end" are "".\n')
assert all(_NOTES.count(old) == 1 for old, _ in _SCENE_TYPES) and _NOTES.count(_RULE6) == 1
_SCENES = _NOTES.replace(_RULE6, _RULE6 + _SCENE_RULES)
for _old, _new in _SCENE_TYPES:
    _SCENES = _SCENES.replace(_old, _new)
# "notes2" is notes with two rules (ADR 0005 amendment (r)): a short command to yourself is a todo, and sharper
# memory and memo lines (child talk is a memory).
_NOTES2_EDITS = _SCENE_TYPES[:1] + (
    (_SCENE_TYPES[1][0], "- memo: the speaker's own thought, idea or note.\n"),
    ('is not a todo. A wish about the moment ("let us have a drink") is not a todo.\n',
     'is not a todo. A wish about the moment ("let us have a drink") is not a todo. A short command or reminder\n'
     '  to yourself is a todo.\n'),
    (_RULE6, _RULE6 + '7. Do not set "unclear" only because the text is short.\n'))
assert all(_NOTES.count(old) == 1 for old, _ in _NOTES2_EDITS)
_NOTES2 = _NOTES
for _old, _new in _NOTES2_EDITS:
    _NOTES2 = _NOTES2.replace(_old, _new)
# "notes3" is notes2 with new memory and memo lines (ADR 0005 amendment (s)): the test is "did it happen?". On trial.
_NOTES3_EDITS = (
    (_SCENE_TYPES[0][1], "- memory: something that happened, including what a child says or does, even with the speaker's comment\n"
                         "  on it.\n"),
    (_NOTES2_EDITS[1][1], "- memo: an idea, opinion, plan idea or fact to keep that is not an account of something that happened.\n"))
assert all(_NOTES2.count(old) == 1 for old, _ in _NOTES3_EDITS)
_NOTES3 = _NOTES2
for _old, _new in _NOTES3_EDITS:
    _NOTES3 = _NOTES3.replace(_old, _new)
PROMPTS = {"a2b": PROMPT, "grouped": _GROUPED, "notes": _NOTES, "notes_fi": _NOTES_FI, "fewshot": _FEWSHOT,
           "scenes": _SCENES, "notes2": _NOTES2, "notes3": _NOTES3}
_SCENE_ITEM = json.loads(json.dumps(SCHEMA["properties"]["items"]["items"]))
_SCENE_ITEM["properties"].update({"scene": {"type": "boolean"}, "span_start": {"type": "string"},
                                  "span_end": {"type": "string"}})
_SCENE_ITEM["required"] += ["scene", "span_start", "span_end"]
SCENES_SCHEMA = json.loads(json.dumps(SCHEMA))
SCENES_SCHEMA["properties"]["items"]["items"] = _SCENE_ITEM
SCHEMAS = {name: SCENES_SCHEMA if name == "scenes" else SCHEMA for name in PROMPTS}
DEFAULT_PROMPT = "notes2"  # ADR 0005 amendment (r), judged 2026-12-03; a run without --prompt is a default run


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


class BadAnswer(ValueError):
    """The model's answer is not usable (cut JSON, wrong schema)."""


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
        if ok and "scene" in item:  # scenes prompt: a scene needs two string anchors
            ok = isinstance(item["scene"], bool) and \
                (not item["scene"] or all(isinstance(item.get(k), str) for k in ("span_start", "span_end")))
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

def _scene_range(item: dict, folded: str) -> tuple[int, int] | None:
    """(start, end) of a scene in the squashed, case-folded text: the first start anchor, then the first end anchor
    at or after it. None when an anchor is empty or not found (also an end anchor only before the start)."""
    start = _squash(item.get("span_start", "")).casefold()
    end = _squash(item.get("span_end", "")).casefold()
    if not start or not end:
        return None
    at = folded.find(start)
    if at < 0:
        return None
    to = folded.find(end, at)
    if to < 0:
        return None
    return at, max(to + len(end), at + len(start))


def resolve_scenes(items: list[dict], text: str) -> tuple[list[dict], dict[str, list[dict]]]:
    """Scenes (ADR 0005 amendment (o)): build each scene's span from its anchors, then drop what a scene covers.

    Returns (items, drops). Every returned item has `scene`. A scene item becomes a `memory` whose span is the
    squashed text from its start anchor to its end anchor. Drops: `scene_anchor` (an anchor not found, or the text
    changes length when case-folded, so positions would shift), `scene_overlap` (of two overlapping scenes the
    longer stays; the first on a tie) and `in_scene` (an item whose span lies fully inside a kept scene).
    """
    squashed = _squash(text)
    folded = squashed.casefold()
    same_length = len(folded) == len(squashed)
    drops = {"scene_anchor": [], "scene_overlap": [], "in_scene": []}
    found = []
    for i, item in enumerate(items):
        if item.get("scene"):
            where = _scene_range(item, folded) if same_length else None
            if where is None:
                drops["scene_anchor"].append(item)
            else:
                found.append((i, *where))
    kept: dict[int, tuple[int, int]] = {}
    for i, a, b in sorted(found, key=lambda f: f[1] - f[2]):  # longest first; sorted() is stable
        if any(a < y and x < b for x, y in kept.values()):
            drops["scene_overlap"].append(items[i])
        else:
            kept[i] = (a, b)
    result = []
    for i, item in enumerate(items):
        if item.get("scene"):
            if i in kept:
                a, b = kept[i]
                result.append({**item, "type": "memory", "other_name": "", "span": squashed[a:b], "scene": True})
            continue
        item = {**item, "scene": False}
        needle = _squash(item["span"]).casefold()
        at = folded.find(needle) if needle and same_length else -1
        if at >= 0 and any(a <= at and at + len(needle) <= b for a, b in kept.values()):
            drops["in_scene"].append(item)
            continue
        result.append(item)
    return result, drops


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


# ---- product path (slice 1b): the local model --------------------------------------------------------------

DEFAULT_MODEL = "qwen3:14b"
DEFAULT_HOST = "http://127.0.0.1:11434"
NUM_CTX = 8192
TEMPERATURE = 0
TIMEOUT_SECONDS = 600  # the first load of a 9 GB model is slow
CONTEXT_FRACTION = 0.9  # a prompt this full may have been cut: the Record stays pending
LOCK_WAIT_SECONDS = 1800.0  # a backup can hold the lock for a long time; the model run is costly to drop
LOOPBACK = {"127.0.0.1", "localhost", "::1"}


class ItemsError(Exception):
    """One Record could not get Items. It stays as it was. The message never holds text or an answer body."""


def build_messages(text: str, entries: tuple = (), prompt_name: str | None = None) -> list[dict]:
    """The chat messages: the prompt (with the Name list block when `entries` is not empty) and the text.

    Nothing else goes in: no Record id, no date, no file name (ADR 0006 Q2).
    """
    prompt_name = prompt_name or DEFAULT_PROMPT  # read at call time
    return _messages(PROMPTS[prompt_name], SCHEMAS[prompt_name], text, entries)


def pass_messages(text: str, entries: tuple = ()) -> list[dict]:
    """The Todo-pass chat (ADR 0008 Q7): the frozen prompt with the notes2 schema and the Name list block, as the
    trial built it. Nothing else goes in: no Record id, no date, no file name (ADR 0006 Q2)."""
    return _messages(todo_pass_mod.PROMPTS[todo_pass_mod.PROMPT_NAME], SCHEMAS[DEFAULT_PROMPT], text, entries)


def _messages(template: str, schema: dict, text: str, entries: tuple) -> list[dict]:
    prompt = template.format(schema=json.dumps(schema))
    if entries:  # inserted after format(): a note may hold braces
        block = NAME_BLOCK.format(entries="\n".join(f"- {e.word}: {e.note}" for e in entries))
        prompt = prompt.replace(_ANSWER_LINE, "\n" + block + _ANSWER_LINE)
    return [{"role": "system", "content": prompt}, {"role": "user", "content": text}]


def local_payload(text: str, entries: tuple, model: str, num_ctx: int = NUM_CTX) -> dict:
    payload = {"model": model, "messages": build_messages(text, entries), "format": SCHEMAS[DEFAULT_PROMPT],
               "stream": False,
               "options": {"temperature": TEMPERATURE, "num_ctx": num_ctx}}
    if model.lower().startswith(("qwen3", "gemma4")):
        payload["think"] = False  # thinking would fill the context (trial, 2026-12-01)
    return payload


def check_host(host: str) -> str:
    """Refuse every host but this machine: a text sent elsewhere would be a remote LLM call (AGENTS.md)."""
    parsed = urllib.parse.urlparse(host)
    if parsed.scheme != "http" or parsed.hostname not in LOOPBACK:
        raise ItemsError(f"refused: {host} is not a local Ollama (only http://127.0.0.1, localhost or [::1])")
    return host.rstrip("/")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # a loopback server must not send the text on to another host


def ollama_client(host: str = DEFAULT_HOST, timeout: float = TIMEOUT_SECONDS):
    """A function that posts one chat payload to the local Ollama and returns the decoded answer.

    An HTTP error body is never shown: it can repeat the prompt.
    """
    host = check_host(host)
    opener = urllib.request.build_opener(_NoRedirect)

    def client(payload: dict) -> dict:
        request = urllib.request.Request(f"{host}/api/chat", data=json.dumps(payload).encode("utf-8"),
                                         headers={"Content-Type": "application/json"}, method="POST")
        try:
            with opener.open(request, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise ItemsError(f"Ollama answered HTTP {exc.code}") from None
        except (urllib.error.URLError, ConnectionError, TimeoutError, OSError):
            raise ItemsError(f"cannot reach Ollama at {host}. Is it running? Try: ollama serve") from None
        except ValueError:
            raise ItemsError("Ollama sent an answer that is not JSON") from None
    return client


@dataclass
class Outcome:
    record_id: str
    status: str  # done | pending | skipped | error
    detail: str = ""
    model: str = ""
    items: int = 0
    dropped: dict | None = None
    tokens: tuple[int, int] | None = None
    where: str = "local"
    retry_cloud: bool = False  # a local answer while the switch is on: the next run with the cloud replaces it
    todo_pass: str = ""  # "" (no pass), "added", "failed" or "waits" (retry mark set, no pass sent)
    pass_added: int = 0
    pass_dropped: dict | None = None
    pass_tokens: tuple[int, int] | None = None


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def newest_transcription(record: dict) -> dict | None:
    """The newest Transcription with its text. Never a Correction (ADR 0006 Q8)."""
    return record["transcriptions"][-1] if record["transcriptions"] else None


def select_pending(archive: Archive, limit: int | None = None, cloud_on: bool = False, *,
                   keep_unread_before: date | None = None, label_excluded: frozenset[str] = frozenset(),
                   held_test: frozenset[str] = frozenset(), todo_pass_on: bool = False) -> list[str]:
    """Ids of Records with a `done` Transcription and `processing.items` pending, in file order.

    With the switch on, `retry_cloud` Records count too (plan Q2), but not one with a decided Item:
    `run_items` would skip it on every run (ADR 0007 Q5), so `--pending` must not select it.
    With the cloud and the Todo pass both on, a `done` Record with the Todo-pass retry mark counts too, when the
    pass-only retry can run on it (`pass_only_blocker`; T1 grilling Q10).
    A cutoff preserves older unread Records that may still serve as a holdout.
    """
    wanted = ("pending", "retry_cloud") if cloud_on else ("pending",)
    ids = []
    for path in rec.record_files(archive):
        try:
            record = rec.load_record(path)
        except rec.RecordError:
            if keep_unread_before is not None:
                raise ArchiveError(f"{path.stem}: cannot check holdout eligibility") from None
            ids.append(path.stem)  # reported as an error per Record, so the run cannot look clean
            continue
        processing = record["processing"]
        state = processing.get("items")
        if processing.get("transcription") == "done" and cloud_on and todo_pass_on and state == "done" \
                and processing.get("todo_pass") == "retry" and record["id"] not in held_test \
                and pass_only_blocker(record) is None:
            ids.append(record["id"])
            continue
        if processing.get("transcription") == "done" and state in wanted:
            if record["id"] in held_test:
                continue
            if state == "retry_cloud" and _decided(record):
                continue
            if keep_unread_before is not None and record["id"] not in label_excluded and not record.get("items_run"):
                try:
                    first_import = datetime.fromisoformat(record["sources"][0]["imported_at"])
                    if first_import.utcoffset() is None:
                        raise ValueError
                except (TypeError, ValueError):
                    raise ArchiveError(f"{record['id']}: cannot check first Import occurrence") from None
                if first_import.date() < keep_unread_before:
                    continue
            ids.append(record["id"])
    return ids[:limit] if limit is not None else ids


def select_all(archive: Archive) -> list[str]:
    return [path.stem for path in rec.record_files(archive)]


def _segment_ranges(entry: dict, haystack: str) -> list[tuple[int, int, dict]] | None:
    """(start, end, segment) of each non-empty segment inside `haystack` (the squashed, case-folded text).

    None when the segments do not add up to the text (a text that was not built from them).
    """
    ranges, position, pieces = [], 0, []
    for segment in entry["segments"]:
        piece = _squash(segment["text"]).casefold()
        if not piece:
            continue
        if pieces:
            position += 1  # the joining space
        ranges.append((position, position + len(piece), segment))
        pieces.append(piece)
        position += len(piece)
    return ranges if " ".join(pieces) == haystack else None


def item_times(entry: dict, span: str) -> tuple[float | None, float | None]:
    """(start, end) in seconds: the first and the last segment that holds a part of the Span.

    The segments are the only time source. When they do not add up to the text, the Span gets the edges of
    the whole text; with no segments both are None.
    """
    segments = [s for s in entry["segments"] if s["text"].strip()]
    if not segments:
        return None, None
    haystack = _squash(entry["text"]).casefold()
    needle = _squash(span).casefold()
    ranges = _segment_ranges(entry, haystack)
    at = haystack.find(needle) if needle else -1
    if ranges is None or at < 0:
        return segments[0]["start"], segments[-1]["end"]
    hit = [seg for a, b, seg in ranges if a < at + len(needle) and b > at]
    return (hit[0]["start"], hit[-1]["end"]) if hit else (segments[0]["start"], segments[-1]["end"])


def build_result(data: dict, entry: dict, list_words: list[str] | None) -> tuple[list[dict], str | None, dict]:
    """(stored Items, gist or None, drop counts) from one parsed answer, after the span check and the guard.

    A Span that is not in the text drops the whole Item. A guard failure drops only the Summary line (summary is
    None). A todo from a question and a duplicate Item are dropped too (as in the trial). Counts only, never text.
    """
    text = entry["text"]
    dropped = {"items_span": 0, "summary_lines": 0, "gist": 0, "todo_questions": 0, "duplicates": 0,
               "scene_anchor": 0, "in_scene": 0}
    if data["text_quality"] != "good":
        return [], None, dropped
    resolved, scene_drops = resolve_scenes(data["items"], text)
    checked, merged = check_items(resolved, text, list_words)
    dropped["duplicates"] = merged + len(scene_drops["scene_overlap"])
    dropped["scene_anchor"] = len(scene_drops["scene_anchor"])
    dropped["in_scene"] = len(scene_drops["in_scene"])
    stored = []
    for item in checked:
        if not item["span_ok"]:
            dropped["items_span"] += 1
            continue
        if item["question_todo"]:
            dropped["todo_questions"] += 1
            continue
        summary = item["summary"] if item["show_summary"] else None
        if summary is not None and references(summary) - references(item["span"]):
            summary = None
        if summary is None:
            dropped["summary_lines"] += 1
        start, end = item_times(entry, item["span"])
        result = {"id": f"it-{len(stored) + 1}", "type": item["type"], "other_name": item["other_name"],
                  "span": item["span"], "summary": summary, "unsure": item["unsure"], "start": start,
                  "end": end, "decision": "open", "scene": item["scene"]}
        if item["type"] == "todo" and not item["unsure"]:
            phrase = spoken_window(item["span"])
            if phrase is not None:
                result["due"] = phrase
        stored.append(result)
    gist = data["gist"].strip() or None
    if gist and guard_problems(gist, text, "text", list_words):
        gist = None
        dropped["gist"] = 1
    return stored, gist, dropped


def _answer(client, payload: dict) -> tuple[dict, tuple[int, int] | None]:
    """One model call: (parsed answer, tokens in/out). Raises ItemsError."""
    response = client(payload)
    message = response.get("message") if isinstance(response, dict) else None
    if not isinstance(message, dict) or not isinstance(message.get("content"), str):
        raise ItemsError("Ollama's answer has no message content")
    used = response.get("prompt_eval_count")
    window = payload["options"]["num_ctx"]
    if response.get("done_reason") == "length":
        raise ItemsError("the answer stopped at the length limit; Items may be missing")
    if isinstance(used, int) and used >= window * CONTEXT_FRACTION:
        raise ItemsError(f"the prompt used {used} of {window} tokens: the text may be cut")
    try:
        data = parse_answer(message["content"])
    except BadAnswer as exc:
        raise ItemsError(str(exc)) from None
    out = response.get("eval_count")
    tokens = (used, out) if isinstance(used, int) and isinstance(out, int) else None
    return data, tokens


def _decided(record: dict) -> bool:
    return any(item.get("decision", "open") != "open" for item in record["derived_items"])


def _eligible(record: dict, again: bool, cloud_on: bool = False) -> str | None:
    """Why a Record is skipped, or None. A rerun (--again, or retry_cloud) never replaces a decided Item (Q10)."""
    processing = record["processing"]
    if processing.get("transcription") != "done" or newest_transcription(record) is None:
        return "no Transcription yet"
    state = processing.get("items")
    rerun = again or (cloud_on and state == "retry_cloud")
    if not rerun and state != "pending":
        return "Items already done"
    if rerun and _decided(record):
        return "an Item has a decision; Items kept"
    return None


@dataclass
class _Run:
    """What stays the same for one run, and the one thing that changes: the cloud is down for the rest of it."""

    again: bool
    client: Callable
    notice: Callable[[str], None]
    model: str
    names: object
    list_words: list[str] | None
    lock_wait: float
    sleep: Callable[[float], None]
    cloud: cloud_mod.CloudRoute | None
    cloud_only: bool = False
    cloud_down: bool = False
    pass_route: cloud_mod.CloudRoute | None = None  # set only with the cloud and the Todo pass both on
    pass_skip: frozenset[str] = frozenset()  # labelled clips: never in the Todo pass (ADR 0008 Q13, T1 Q2)
    rerun: bool = False  # the Todo-pass re-run (T2): cloud notes2 only, no local fallback, the pass on every Record


def run_items(archive: Archive, ids: list[str], again: bool, client, notice: Callable[[str], None] = print,
              model: str = DEFAULT_MODEL, lock_wait: float = LOCK_WAIT_SECONDS,
              sleep: Callable[[float], None] = time.sleep,
              cloud: cloud_mod.CloudRoute | None = None, *,
              name_list_sha256: str | None = None, cloud_only: bool = False,
              todo_pass: bool = False, pass_skip: frozenset[str] = frozenset()) -> list[Outcome]:
    """Items for the Records in `ids`. With again=False only `pending` (with the cloud also `retry_cloud`) Records.

    `cloud` None means the switch is off: every Record goes to the local model `model`. With a route, a Record
    without the `local` flag goes to the cloud first. After an offline, attestation, timeout, API or setup failure
    later Records skip cloud for the rest of the run. A failed cloud attempt keeps a current local result.
    A cloud-only rerun requires an existing local run and uses no local fallback.
    The model runs without the archive lock. Each write takes the lock and reads the Record again.
    KeyboardInterrupt propagates; the Record being worked on is left as it was.

    `todo_pass` (ADR 0008) adds the Todo pass after a cloud notes2 answer, on a Record in its scope
    (`_in_scope`). It needs the cloud route too; with both on, a wrong prompt SHA-256 stops the run before any send.
    """
    if cloud_only and (cloud is None or not again or len(ids) != 1):
        raise ArchiveError("cloud-only requires cloud enabled and one explicit Record to rerun")
    pass_route = None
    if todo_pass and cloud is not None:
        todo_pass_mod.check_prompt()  # before the first Record: no notes2 send either
        pass_route = cloud_mod.todo_pass_route(cloud)
    migrate.require_current_schema(archive, "items")
    names = name_list.load(archive.root, notice=notice)  # a broken list stops the run before the first call
    if name_list_sha256 is not None and (names is None or names.sha256 != name_list_sha256):
        raise ArchiveError("Name list is missing or differs from the gate digest")
    run = _Run(again, client, notice, model, names, names.words() if names else None, lock_wait, sleep, cloud,
               cloud_only=cloud_only, pass_route=pass_route, pass_skip=pass_skip)
    outcomes = []
    for rec_id in ids:
        try:
            outcome = _one(archive, rec_id, run)
        except OSError as exc:  # atomic writes: the Record file is old or new, never half
            outcome = Outcome(rec_id, "error", f"write failed: {exc}")
        outcomes.append(outcome)
        notice(outcome_line(outcome))
    return outcomes


def outcome_line(o: Outcome) -> str:
    """Counts only. Never text."""
    if o.status == "done":
        d = o.dropped or {}
        where = f"{o.where} {o.model}" + (" (retry cloud)" if o.retry_cloud else "")
        parts = [o.record_id, where, f"items {o.items}",
                 f"dropped span {d.get('items_span', 0)} line {d.get('summary_lines', 0)}"]
        extra = {"gist": d.get("gist", 0), "question": d.get("todo_questions", 0), "duplicate": d.get("duplicates", 0),
                 "scene anchor": d.get("scene_anchor", 0), "in scene": d.get("in_scene", 0)}
        shown = [f"{name} {n}" for name, n in extra.items() if n]
        if shown:
            parts[-1] += "; " + ", ".join(shown)
        if o.tokens:
            parts.append(f"tokens {o.tokens[0]}/{o.tokens[1]}")
        parts += _pass_parts(o)
        if o.detail:
            parts.append(f"({o.detail})")
        return "  ".join(parts)
    return f"{o.record_id}  {o.status}" + (f"  ({o.detail})" if o.detail else "") \
        + "".join("  " + part for part in _pass_parts(o))


_PASS_DROPS = {"non-todo": "non_todo_or_inexact", "span": "items_span", "question": "todo_questions",
               "duplicate": "duplicates", "present": "already_present", "line": "summary_lines"}


def _pass_parts(o: Outcome) -> list[str]:
    """The Todo-pass part of an output line (T1 Q11). Counts only. Never text."""
    if o.todo_pass == "added":
        d = o.pass_dropped or {}
        shown = [f"{name} {d[key]}" for name, key in _PASS_DROPS.items() if d.get(key)]
        part = f"todo pass +{o.pass_added}" + (f" (dropped {', '.join(shown)})" if shown else "")
        return [part] + ([f"tokens {o.pass_tokens[0]}/{o.pass_tokens[1]}"] if o.pass_tokens else [])
    if o.todo_pass == "failed":
        return ["todo pass failed: retry mark set"]
    if o.todo_pass == "waits":
        return ["todo pass not run: retry mark set"]
    return []


_CLOUD_FAILURE = {
    "attestation": "WARNING: Privatemode attestation failed; not retried.",
    "setup": f"the cloud helper could not run (check Node and dependencies: {cloud_mod.INSTALL_HINT})",
}


def _ask_cloud(run: _Run, rec_id: str, messages: list[dict], route: cloud_mod.CloudRoute | None = None,
               what: str = "Cloud") -> tuple[dict, tuple[int, int] | None] | None:
    """The cloud answer, or None on failure. Sets `cloud_down` for run-wide failures, also from the Todo pass
    (T1 Q5): the pass shares the helper, the key and the attestation with notes2."""
    try:
        return (route or run.cloud).call(rec_id, messages, SCHEMAS[DEFAULT_PROMPT], parse_answer)
    except cloud_mod.CloudError as exc:
        if exc.kind == "bad_answer":
            run.notice(f"{what} answer not usable for {rec_id}.")
        else:
            run.cloud_down = True
            run.notice(_CLOUD_FAILURE.get(exc.kind, f"Cloud {exc.kind}; no more cloud attempts in this run."))
        return None


# ---- the Todo pass (ADR 0008, slice T1) ------------------------------------------------------------------------

def _in_scope(record: dict, run: _Run) -> bool:
    """Whether the Todo pass covers this Record (ADR 0008 Q6, H6, H10, Q13; T1 grilling Q1, Q2).

    In scope: a Record that already has a pass result or the retry mark, or a Record with no Items run yet while
    the cloud and the pass are both on (its first `va items` run). Never an `items_local` Record or a labelled clip.
    Every other Record (one with a run from before the switch) gets the pass only from the re-run command (T2).
    """
    processing = record["processing"]
    if processing.get("items_local") or record["id"] in run.pass_skip:
        return False
    if processing.get("todo_pass") == "retry" or "todo_pass" in (record.get("items_run") or {}):
        return True
    return run.pass_route is not None and (processing.get("items") == "pending" or run.rerun)


def pass_only_blocker(record: dict, pass_skip: frozenset[str] = frozenset()) -> str | None:
    """Why the pass-only retry cannot run on a marked `done` Record, or None (T1 grilling Q3, Q10)."""
    entry = newest_transcription(record)
    run = record.get("items_run") or {}
    if record["processing"].get("transcription") != "done" or entry is None:
        return "no Transcription yet"
    if _decided(record):
        return "an Item has a decision; Items kept"
    if record["processing"].get("items_local") or record["id"] in pass_skip:
        return "not in the Todo pass"
    no_model = run.get("text_quality") == "empty" and not entry["text"].strip()  # nothing to read (T2 Q14)
    if run.get("where") != "cloud" and not no_model:
        return "Items are from the local model; retry mark kept"
    if run.get("transcription_id") != entry["id"]:
        return "a newer Transcription; run --again; retry mark kept"
    return None


def _merge_pass(baseline: list[dict], data: dict, entry: dict, list_words: list[str] | None,
                name_list_used: bool, route: cloud_mod.CloudRoute, created_at: str) -> tuple[list[dict], dict]:
    """(merged Items, items_run.todo_pass) from one pass answer, exactly as the trial (`run_clip`) did it.

    The literal-Span rule, then the notes2 Items checks (`build_result`: Span check, question Todos, duplicates,
    Summary line guard, `references`, `due`), then the tested merge. The pass gist is never used.
    """
    returned = data["items"]
    candidates = todo_pass_mod.keep_todos(returned, entry["text"])
    stored, _, dropped = build_result(dict(data, items=candidates), entry, list_words)
    provenance = {"prompt": todo_pass_mod.PROMPT_NAME, "model": route.model, "reasoning": route.reasoning}
    merged = todo_pass_mod.merge_todos(baseline, [dict(item, todo_pass=dict(provenance)) for item in stored])
    added = len(merged) - len(baseline)
    dropped["non_todo_or_inexact"] = len(returned) - len(candidates)
    dropped["already_present"] = len(stored) - added
    info = {"created_at": created_at, "prompt": todo_pass_mod.PROMPT_NAME,
            "prompt_sha256": todo_pass_mod.PROMPT_SHA256, "model": route.model, "reasoning": route.reasoning,
            "temperature": cloud_mod.TEMPERATURE, "name_list": name_list_used, "text_quality": data["text_quality"],
            "added": added, "dropped": dropped}
    return merged, info


_EMPTY = {"text_quality": "empty", "gist": "", "items": []}


def _pass_only(archive: Archive, path, record: dict, run: _Run, add_only: bool = False) -> Outcome:
    """The pass chat only, added to the stored Items of a `done` cloud notes2 Record.

    Two uses: the retry of a failed pass on a marked Record (T1 grilling Q3), and the add-only re-run (T2,
    `add_only`) of a Record from before the switch, which has no mark and no pass result. Every stored Item
    stays as it is. A failed add-only pass sets the retry mark (ADR 0008 Q10, T2 Q13); a failed retry keeps it.
    """
    rec_id = record["id"]
    if run.pass_route is None:
        return Outcome(rec_id, "skipped", "Todo pass is off; retry mark kept")
    why = pass_only_blocker(record, run.pass_skip)
    if why:
        return Outcome(rec_id, "skipped", why)
    if run.cloud_down:
        return Outcome(rec_id, "pending", "cloud down in this run; retry mark kept")
    entry = newest_transcription(record)
    text = entry["text"]
    entries = tuple(name_list.matching_entries(text, run.names)) if run.names and text.strip() else ()
    tokens = None
    data = _EMPTY
    failed = False
    if text.strip():
        reply = _ask_cloud(run, rec_id, pass_messages(text, entries), run.pass_route, "Todo-pass")
        if reply is None and not add_only:
            return Outcome(rec_id, "pending", "Items kept", todo_pass="failed")
        if reply is None:
            failed = True
        else:
            data, tokens = reply
    created_at = _now()
    kept = "Record unchanged" if add_only else "retry mark kept"
    try:
        lock = lock_with_wait(archive, run.lock_wait, run.sleep, run.notice)
    except ArchiveError as exc:
        return Outcome(rec_id, "pending", f"{exc}; Todo-pass answer dropped, {kept}")
    try:
        current = rec.load_record(path)
        why = pass_only_blocker(current, run.pass_skip)
        if add_only:
            same = rerun_group(current, run.pass_skip) == RERUN_ADD
        else:
            same = current["processing"].get("items") == "done" and current["processing"].get("todo_pass") == "retry"
        if why is None and (not same or current.get("items_run") != record.get("items_run")):
            why = "Items run changed meanwhile; run again"
        if why:
            return Outcome(rec_id, "pending", f"{why} (changed meanwhile)")
        change = {"at": created_at, "command": "items", "record": rec_id, "transcription": entry["id"]}
        if failed:
            current["processing"]["todo_pass"] = "retry"
            change["todo_pass"] = "retry"
        else:
            merged, info = _merge_pass(current["derived_items"], data, entry, run.list_words, bool(entries),
                                       run.pass_route, created_at)
            current["derived_items"] = merged
            current["items_run"]["todo_pass"] = info
            current["processing"].pop("todo_pass", None)
            change["todo_pass"] = {"added": info["added"], "dropped": info["dropped"]}
        if add_only:
            change["todo_rerun"] = RERUN_ADD
        rec.validate_record(current)
        append_change(archive, change)
        atomic_write_bytes(path, dumps_json(current))
    except rec.RecordError as exc:
        return Outcome(rec_id, "error", f"{exc}; Todo-pass answer dropped")
    finally:
        lock.__exit__(None, None, None)
    if failed:
        return Outcome(rec_id, "pending", "Items kept", todo_pass="failed")
    run_info = current["items_run"]
    return Outcome(rec_id, "done", "todo pass only", run_info["model"], len(merged), run_info["dropped"], None,
                   run_info["where"], todo_pass="added", pass_added=info["added"], pass_dropped=info["dropped"],
                   pass_tokens=tokens)


def _one(archive: Archive, rec_id: str, run: _Run) -> Outcome:
    path = rec.find_record_path(archive, rec_id)
    if path is None:
        return Outcome(rec_id, "error", "no such Record")
    try:
        record = rec.load_record(path)
    except rec.RecordError as exc:
        return Outcome(rec_id, "error", str(exc))
    processing = record["processing"]
    if not run.again and processing.get("items") == "done" and processing.get("todo_pass") == "retry":
        return _pass_only(archive, path, record, run)
    cloud_on = run.cloud is not None
    why = _eligible(record, run.again, cloud_on)
    if why:
        return Outcome(rec_id, "error" if run.cloud_only else "skipped", why)
    entry = newest_transcription(record)
    text = entry["text"]
    previous_run = record.get("items_run") or {}
    local_result = previous_run.get("where") == "local" and previous_run.get("text_quality") in ("good", "unclear")
    current_local = local_result and previous_run.get("transcription_id") == entry["id"]
    try_cloud = cloud_on and not record["processing"].get("items_local")
    if run.cloud_only and (not try_cloud or not local_result or not text.strip()):
        return Outcome(rec_id, "error", "cloud rerun needs an eligible local result and a non-empty Transcription")
    tokens = None
    where, model, reasoning, temperature = "local", run.model, "none", TEMPERATURE
    if text.strip():
        entries = tuple(name_list.matching_entries(text, run.names)) if run.names else ()
        answer = None
        if try_cloud and not run.cloud_down:
            messages = build_messages(text, entries)
            if run.cloud_only or run.rerun:
                # Check changes made while preparing the request. The model runs outside the Archive lock.
                try:
                    latest = rec.load_record(path)
                except rec.RecordError as exc:
                    return Outcome(rec_id, "error", str(exc))
                latest_entry = newest_transcription(latest)
                if (_eligible(latest, True, True) or latest["processing"].get("items_local")
                        or latest.get("items_run") != previous_run or latest_entry["id"] != entry["id"]):
                    return Outcome(rec_id, "pending", "Record changed before cloud send; existing Items kept")
            answer = _ask_cloud(run, rec_id, messages)
            if answer is not None:
                if (previous_run.get("text_quality") == "good" and answer[0]["text_quality"] == "unclear"
                        and (run.cloud_only or run.rerun or current_local)):
                    return Outcome(rec_id, "pending", "cloud marked the Transcription unclear; existing "
                                   + ("Items kept" if run.rerun else "local Items kept"))
                where, model, reasoning = "cloud", run.cloud.model, run.cloud.reasoning
                temperature = cloud_mod.TEMPERATURE
        if answer is None:
            if run.rerun:  # no local fallback in the re-run (T2 Q7): the Record stays as it was
                return Outcome(rec_id, "pending", "cloud notes2 unavailable; existing Items kept")
            if run.cloud_only or (try_cloud and current_local):
                return Outcome(rec_id, "pending", "cloud result unavailable; existing local Items kept")
            try:
                answer = _answer(run.client, local_payload(text, entries, run.model))
            except ItemsError as exc:
                return Outcome(rec_id, "pending", str(exc), run.model)
        data, tokens = answer
        quality = data["text_quality"]
    else:  # nothing to read: no model call
        entries, quality = (), "empty"
        data = {"text_quality": "empty", "gist": "", "items": []}
    in_scope = _in_scope(record, run)
    pass_data, pass_tokens, pass_failed = None, None, False
    if in_scope and run.pass_route is not None:
        if not text.strip():
            pass_data = _EMPTY  # no send: a pass result with no Todos (as the trial)
        elif where == "cloud":  # never after a local answer (ADR 0008 H6)
            reply = _ask_cloud(run, rec_id, pass_messages(text, entries), run.pass_route, "Todo-pass")
            if reply is None:
                pass_failed = True  # the notes2 Items are kept and the mark is set (ADR 0008 Q10)
            else:
                pass_data, pass_tokens = reply
    stored, gist, dropped = build_result(data, entry, run.list_words)
    pass_info = None
    if pass_data is not None:
        stored, pass_info = _merge_pass(stored, pass_data, entry, run.list_words, bool(entries), run.pass_route,
                                        _now())
    items_run = {"created_at": _now(), "transcription_id": entry["id"], "where": where, "model": model,
                 "reasoning": reasoning, "temperature": temperature, "prompt": DEFAULT_PROMPT,
                 "name_list": bool(entries), "text_quality": quality, "gist": gist, "dropped": dropped}
    if run.names is not None:
        items_run["name_list_sha256"] = run.names.sha256
    if pass_info is not None:
        items_run["todo_pass"] = pass_info
    try:
        lock = lock_with_wait(archive, run.lock_wait, run.sleep, run.notice)
    except ArchiveError as exc:
        return Outcome(rec_id, "pending", f"{exc}; Items dropped, Record left as it was", model)
    try:
        current = rec.load_record(path)  # read again: a Correction, a Transcription or `va local` may have changed it
        why = _eligible(current, run.again, cloud_on)
        if why:
            return Outcome(rec_id, "error" if run.cloud_only else "skipped", f"{why} (changed meanwhile)")
        if newest_transcription(current)["id"] != entry["id"]:
            return Outcome(rec_id, "pending", "a newer Transcription arrived meanwhile; run again", model)
        if (run.cloud_only or run.rerun) and (current["processing"].get("items_local")
                                              or current.get("items_run") != previous_run):
            return Outcome(rec_id, "pending", "Items run or local flag changed; existing Items kept")
        # A local answer while the switch is on gets the retry flag, unless the Record is `local` (ADR 0006 Q11).
        # An empty text needs no model, so it never waits for the cloud.
        retry = cloud_on and where == "local" and bool(text.strip()) \
            and not current["processing"].get("items_local")
        # The Todo-pass retry mark (T1 Q9): set exactly when an in-scope Record has no pass result in this run.
        mark = in_scope and pass_info is None and not current["processing"].get("items_local")
        current["derived_items"] = stored
        current["items_run"] = items_run
        current["processing"]["items"] = "retry_cloud" if retry else "done"
        if mark:
            current["processing"]["todo_pass"] = "retry"
        else:
            current["processing"].pop("todo_pass", None)
        rec.validate_record(current)
        change = {"at": items_run["created_at"], "command": "items", "record": rec_id,
                  "transcription": entry["id"], "where": where, "model": model,
                  "items": len(stored), "dropped": dropped}
        if pass_info is not None:
            change["todo_pass"] = {"added": pass_info["added"], "dropped": pass_info["dropped"]}
        elif mark:
            change["todo_pass"] = "retry"
        if run.rerun:
            change["todo_rerun"] = RERUN_FULL
        append_change(archive, change)
        atomic_write_bytes(path, dumps_json(current))
    except rec.RecordError as exc:
        return Outcome(rec_id, "error", f"{exc}; Items dropped")
    finally:
        lock.__exit__(None, None, None)
    state = "added" if pass_info is not None else "failed" if pass_failed else "waits" if mark else ""
    return Outcome(rec_id, "done", "", model, len(stored), dropped, tokens, where, retry, todo_pass=state,
                   pass_added=pass_info["added"] if pass_info else 0,
                   pass_dropped=pass_info["dropped"] if pass_info else None, pass_tokens=pass_tokens)



# ---- the Todo-pass re-run (ADR 0008 Q12-Q17, slice T2) ---------------------------------------------------------

RERUN_ADD = "add-only"
RERUN_FULL = "full re-run"
# Every group, in print order. Only the first two send; each other group is skipped with its name as the reason.
RERUN_GROUPS = (RERUN_ADD, RERUN_FULL, "no Items run", "labelled", "items_local", "decided", "in the pass",
                "newer Transcription", "local notes2", "other prompt", "unreadable")


def rerun_group(record: dict, pass_skip: frozenset[str]) -> str:
    """The one re-run group of a Record (T2 grilling Q2, allow-list): the first rule that matches. Metadata only.

    Add-only: a cloud `notes2` run (or an empty-text one) on the newest Transcription. Full re-run: a `notes` run
    (ADR 0008 Q17).
    Everything else is skipped, also a prompt the ADR does not name.
    """
    processing = record["processing"]
    run = record.get("items_run")
    entry = newest_transcription(record)
    if not run or processing.get("items") not in ("done", "retry_cloud") or entry is None \
            or processing.get("transcription") != "done":
        return "no Items run"
    if record["id"] in pass_skip:
        return "labelled"
    if processing.get("items_local"):
        return "items_local"
    if _decided(record):
        return "decided"
    if processing.get("todo_pass") == "retry" or "todo_pass" in run:
        return "in the pass"
    prompt = run.get("prompt")
    if prompt == "notes2":
        if run.get("transcription_id") != entry["id"]:
            return "newer Transcription"
        if run.get("text_quality") == "empty" and not entry["text"].strip() and processing.get("items") == "done":
            return RERUN_ADD  # no model ran (stored as local): no send, an empty pass result (T2 Q14)
        if run.get("where") != "cloud" or processing.get("items") != "done":
            return "local notes2"
        return RERUN_ADD
    if prompt == "notes":
        return RERUN_FULL
    return "other prompt"


def rerun_plan(archive: Archive, pass_skip: frozenset[str]) -> list[tuple[str, str]]:
    """(id, group) for every Record file, in file order. Reads metadata only; writes nothing."""
    plan = []
    for path in rec.record_files(archive):
        try:
            record = rec.load_record(path)
        except rec.RecordError:
            plan.append((path.stem, "unreadable"))
            continue
        plan.append((record["id"], rerun_group(record, pass_skip)))
    return plan


def _no_local(payload: dict) -> dict:
    raise ItemsError("the Todo-pass re-run has no local fallback")


def run_todo_rerun(archive: Archive, plan: list[tuple[str, str]], cloud: cloud_mod.CloudRoute | None,
                   notice: Callable[[str], None] = print, lock_wait: float = LOCK_WAIT_SECONDS,
                   sleep: Callable[[float], None] = time.sleep, *, name_list_sha256: str | None = None,
                   pass_skip: frozenset[str] = frozenset()) -> list[Outcome]:
    """The Todo-pass re-run (ADR 0008 Q12-Q17, T2) on the add-only and full re-run Records of `plan`.

    Add-only: the pass chat only; every stored Item stays. Full re-run: cloud notes2, then the pass; no local
    fallback. Each Record is checked again before its send and under the lock. After a run-wide cloud failure the
    rest of the Records are "not sent" and stay untouched. Needs the cloud route; the prompt guard runs first.
    """
    if cloud is None:
        raise ArchiveError("the Todo-pass re-run needs cloud = true and todo_pass = true; nothing was sent")
    todo_pass_mod.check_prompt()  # before the first send
    pass_route = cloud_mod.todo_pass_route(cloud)
    migrate.require_current_schema(archive, "items")
    names = name_list.load(archive.root, notice=notice)
    if name_list_sha256 is not None and (names is None or names.sha256 != name_list_sha256):
        raise ArchiveError("Name list is missing or differs from the gate digest")
    run = _Run(True, _no_local, notice, DEFAULT_MODEL, names, names.words() if names else None, lock_wait, sleep,
               cloud, pass_route=pass_route, pass_skip=pass_skip, rerun=True)
    outcomes = []
    for rec_id, group in plan:
        if group not in (RERUN_ADD, RERUN_FULL):
            continue
        try:
            outcome = _rerun_one(archive, rec_id, group, run)
        except OSError as exc:
            outcome = Outcome(rec_id, "error", f"write failed: {exc}")
        outcomes.append(outcome)
        notice(outcome_line(outcome))
    return outcomes


def _rerun_one(archive: Archive, rec_id: str, group: str, run: _Run) -> Outcome:
    if run.cloud_down:
        return Outcome(rec_id, "not sent", "cloud down in this run; Record unchanged")
    path = rec.find_record_path(archive, rec_id)
    if path is None:
        return Outcome(rec_id, "error", "no such Record")
    try:
        record = rec.load_record(path)
    except rec.RecordError as exc:
        return Outcome(rec_id, "error", str(exc))
    now = rerun_group(record, run.pass_skip)
    if now != group:
        return Outcome(rec_id, "pending", f"now {now}; Record unchanged (changed meanwhile)")
    if group == RERUN_ADD:
        return _pass_only(archive, path, record, run, add_only=True)
    return _one(archive, rec_id, run)

def _clock(seconds: float) -> str:
    whole = int(seconds)
    return f"{whole // 60}:{whole % 60:02d}"


def _kind(item_type: str, other_name: str) -> str:
    return item_type + (f": {other_name}" if item_type == "other" and other_name else "")


def show_lines(archive: Archive, record: dict) -> list[str]:
    """Lines for `va show`: the stored Items. This prints Spans and Summary lines, so it is part of `show` only."""
    run = record.get("items_run")
    if not run or record["schema_version"] != rec.RECORD_SCHEMA:
        return []
    mark = f"machine-written, {run['model']}" + (", local model" if run["where"] == "local" else "")
    if run.get("todo_pass"):
        mark += f"; Todo pass {run['todo_pass']['model']}"
    for who in ("owner", "agent"):  # an agent decision is never shown as the owner's (ADR 0007 amendment B1)
        edited = sum(1 for item in record["derived_items"]
                     if item.get("decision") == "edited" and item.get("decided_by", "owner") == who)
        if edited:
            mark += f"; {edited} edited by the {who}"
    lines = [f"Items ({len(record['derived_items'])}; {mark}; {run['created_at']})"]
    if run.get("gist"):
        lines.append(f"gist: {run['gist']}")
    original = store.find_original(archive, record["audio"]["sha256"])
    for item in record["derived_items"]:
        kind = _kind(item["type"], item["other_name"])
        kind += ", scene" if item.get("scene") else ""  # an Item stored before (o) has no `scene` key
        if item.get("todo_pass"):  # added by the Todo pass: its own model (ADR 0006 Q9)
            kind += f", Todo pass {item['todo_pass']['model']}"
        decision = item.get("decision", "open")
        lines.append(f"{item['id']}  [{kind}]" + ("  UNSURE" if item["unsure"] else "")
                     + (f"  {decision.upper()} by the {item.get('decided_by', 'owner')} {item['decided_at']}"
                        if decision != "open" else ""))
        model = item.get("model") if decision == "edited" else None
        if model is not None and item["summary"] != model["summary"]:
            lines.append(f"  summary ({item.get('decided_by', 'owner')}): {item['summary']}")
        else:
            lines.append(f"  summary: {item['summary']}" if item["summary"]
                         else "  summary: (none; dropped by the check)")
        if model is not None:
            lines.append(f"  model suggested: [{_kind(model['type'], model['other_name'])}] "
                         + (model["summary"] or "(no Summary line)"))
        lines.append(f"  span: \"{item['span']}\"")
        event_time = due.event_time_line(item, record)
        if event_time is not None:
            lines.append(event_time)
        if item["start"] is not None and item["end"] is not None:
            link = f"  audio {_clock(item['start'])}-{_clock(item['end'])}"
            if original is not None:
                link += f"  {original}#t={item['start']},{item['end']}"
            lines.append(link)
    if not record["derived_items"]:
        lines.append("no Items (nothing worth keeping, or text unclear)")
    return lines
