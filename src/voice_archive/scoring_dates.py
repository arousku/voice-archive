"""Recognize calendar and clock expressions for the Q7 evidence check."""

from __future__ import annotations

import re

# Order is shared by the languages. Finnish and Czech forms include common case endings.
_WEEKDAYS = (
    r"monday|maanantai\w*|pondělí", r"tuesday|tiistai\w*|úterý",
    r"wednesday|keskiviikko\w*|středa|středu", r"thursday|torstai\w*|čtvrtek",
    r"friday|perjantai\w*|pátek", r"saturday|lauantai\w*|sobota|sobotu",
    r"sunday|sunnuntai\w*|neděle|neděli",
)
_MONTHS = (
    r"january|tammikuu\w*|leden|ledna", r"february|helmikuu\w*|únor|února",
    r"march|maaliskuu\w*|březen|března", r"april|huhtikuu\w*|duben|dubna",
    r"(?-i:May)|toukokuu\w*|květen|května", r"june|kesäkuu\w*|červen|června",
    r"july|heinäkuu\w*|červenec|července", r"august|elokuu\w*|srpen|srpna",
    r"september|syyskuu\w*|září", r"october|lokakuu\w*|říjen|října",
    r"november|marraskuu\w*|listopad\w*", r"december|joulukuu\w*|prosinec|prosince",
)
_PERIODS = (
    r"(?:the )?day after tomorrow|ylihuomenna|pozítří",
    r"(?:the )?day before yesterday|toissapäivänä|předevčírem",
    r"today|tänään|dnes", r"tomorrow|huomenna|zítra", r"yesterday|eilen|včera",
    r"tonight|this evening|tänä iltana|dnes večer",
    r"(?:this|current) week|tällä viikolla|tento týden",
    r"next week|ensi viikolla|příští týden", r"last week|viime viikolla|minulý týden",
    r"this month|tässä kuussa|tento měsíc", r"next month|ensi kuussa|příští měsíc",
    r"last month|viime kuussa|minulý měsíc",
    r"this year|tänä vuonna|letos", r"next year|ensi vuonna|příští rok",
    r"last year|viime vuonna|minulý rok",
    r"christmas|jouluna|vánoce", r"easter|pääsiäisenä|velikonoce",
    r"midsummer|juhannuksena", r"halloween\w*",
    r"this morning|tänä aamuna|dnes ráno",
    r"noon|keskipäivällä|v poledne", r"midnight|keskiyöllä|o půlnoci",
)
_SEASONS = (r"spring|keväällä|jaře", r"summer|kesällä|kesänä|létě",
            r"autumn|fall|syksyllä|podzim", r"winter|talvella|zimě",
            r"weekend|viikonloppuna|víkendu|víkend")
_DAY_PARTS = (r"morning|aamulla|ráno", r"afternoon|iltapäivällä|odpoledne",
              r"evening|illalla|večer", r"night|yöllä|v noci")
_MODIFIERS = (r"next|ensi|příští", r"last|viime|minulý|minulou", r"this|tänä|tento|tuto")
_UNITS = (r"days?|päivää|dny|dní", r"weeks?|viikkoa|týdny|týdnů",
          r"months?|kuukautta|měsíce|měsíců", r"years?|vuotta|roky|let",
          r"hours?|tuntia|hodiny|hodin", r"minutes?|minuuttia|minuty|minut")
_NUMBERS = {
    word: number for number, forms in enumerate((
        "one yksi jednu", "two kaksi dvě", "three kolme tři", "four neljä čtyři",
        "five viisi pět", "six kuusi šest", "seven seitsemän sedm",
        "eight kahdeksan osm", "nine yhdeksän devět", "ten kymmenen deset",
        "eleven yksitoista jedenáct", "twelve kaksitoista dvanáct",
    ), start=1) for word in forms.split()
}


def _alternatives(patterns: tuple[str, ...]) -> str:
    return "(?:" + "|".join(patterns) + ")"


def _index(patterns: tuple[str, ...], word: str | None) -> int | None:
    if word is None:
        return None
    return next(i for i, pattern in enumerate(patterns, start=1) if re.fullmatch(pattern, word, re.I))


_MONTH = _alternatives(_MONTHS)
_WEEKDAY = _alternatives(_WEEKDAYS)
_MODIFIER = _alternatives(_MODIFIERS)
_UNIT = _alternatives(_UNITS)
_NUMBER = _alternatives((r"\d+", *_NUMBERS))
_DAY = r"[0-3]?\d(?:st|nd|rd|th)?"
_YEAR = r"(?:19|20)\d{2}"
_PATTERNS = (
    ("iso", rf"({_YEAR})-(\d{{1,2}})-(\d{{1,2}})"),
    ("dmy", rf"(\d{{1,2}})([./])(\d{{1,2}})(?:\2({_YEAR}))?"),
    ("named_md", rf"({_MONTH}) ({_DAY})(?:,? ({_YEAR}))?"),
    ("named_dm", rf"({_DAY})\.? (?:of )?({_MONTH})(?:,? ({_YEAR}))?"),
    ("time", r"([0-2]?\d):([0-5]\d)(?:\s*([ap])\.?m\.?)?"),
    ("time_pm", r"(1[0-2]|[1-9])\s*([ap])\.?m\.?"),
    ("time_dot", r"(?:klo\.?|kello|at) ([0-2]?\d)\.([0-5]\d)"),
    ("time_fraction", rf"(quarter|half) (past|to) ({_NUMBER})"),
    ("time_word", rf"(?:at|klo\.?|kello|v|ve) ({_alternatives((r'[0-2]?\d', *_NUMBERS))})"
                  r"(?![:.]\d|\s*[ap]\.?m\b)"),
    ("window", rf"in ({_NUMBER}) ({_UNIT})"),
    ("window_later", rf"({_NUMBER}) ({_UNIT}) (?:later|päästä)"),
    ("week", r"(?:week|viikko|viikolla|týden) ([1-5]?\d)"),
    ("period", rf"({_alternatives(_PERIODS)})"),
    ("day_part", rf"({_alternatives(_DAY_PARTS)})"),
    ("season", rf"(?:({_MODIFIER}) )?(?:(?:na|v|o) )?({_alternatives(_SEASONS)})"),
    ("weekday", rf"(?:({_MODIFIER}) )?({_WEEKDAY})"),
    ("month", rf"(?:({_MODIFIER}) )?({_MONTH})"),
    ("year", rf"({_YEAR})"),
)
_TEMPORAL = re.compile(r"(?<!\w)(?:" + "|".join(
    rf"(?P<{name}>{pattern})" if name != "dmy" else
    rf"(?P<dmy>(\d{{1,2}})(?P<separator>[./])(\d{{1,2}})(?:(?P=separator)({_YEAR}))?)"
    for name, pattern in _PATTERNS
) + r")(?!\w)", re.I)
_PATTERNS = {name: re.compile(pattern, re.I) for name, pattern in _PATTERNS}


def _int(word: str) -> int:
    return int(word) if word.isdecimal() else _NUMBERS[word.lower()]


def _clock(hour: int, minute: int, meridiem: str | None = None) -> tuple:
    if meridiem:
        hour = hour % 12 + (12 if meridiem.lower() == "p" else 0)
    return ("clock", hour, minute)


def _key(kind: str, parts: tuple) -> tuple:
    if kind == "iso":
        year, month, day = map(int, parts)
        return ("date", day, month, year)
    if kind == "dmy":
        day, _, month, year = parts
        return ("date", int(day), int(month), int(year) if year else None)
    if kind in ("named_md", "named_dm"):
        day, month = (parts[1], parts[0]) if kind == "named_md" else parts[:2]
        year = parts[2]
        return ("date", int(day.rstrip("stndrh")), _index(_MONTHS, month), int(year) if year else None)
    if kind == "time":
        hour, minute, meridiem = parts
        return _clock(int(hour), int(minute), meridiem)
    if kind == "time_dot":
        return _clock(int(parts[0]), int(parts[1]))
    if kind == "time_pm":
        return _clock(int(parts[0]), 0, parts[1])
    if kind == "time_fraction":
        fraction, direction, number = parts
        minutes = 15 if fraction.lower() == "quarter" else 30
        hour = _int(number)
        return _clock((hour - 1) % 12 or 12, 60 - minutes) if direction.lower() == "to" else _clock(hour, minutes)
    if kind == "time_word":
        return _clock(_int(parts[0]), 0)
    if kind in ("window", "window_later"):
        return ("window", _int(parts[0]), _index(_UNITS, parts[1]))
    if kind == "period":
        return (kind, _index(_PERIODS, parts[0]))
    if kind == "day_part":
        return (kind, _index(_DAY_PARTS, parts[0]))
    if kind in ("weekday", "month", "season"):
        modifier, word = parts
        vocabulary = {"weekday": _WEEKDAYS, "month": _MONTHS, "season": _SEASONS}[kind]
        return (kind, _index(_MODIFIERS, modifier), _index(vocabulary, word))
    return (kind, int(parts[0]))


def references(text: str) -> set[tuple]:
    """Recognized references, with translations and numeric formats mapped to comparable values."""
    text = " ".join(text.split())
    found = set()
    previous = None
    end = 0
    for hit in _TEMPORAL.finditer(text):
        kind = hit.lastgroup
        parts = _PATTERNS[kind].fullmatch(hit.group()).groups()
        key = _key(kind, parts)
        found.add(key)
        if previous is not None and re.fullmatch(r"[ ,]*(?:(?:at|v|ve|kello|klo\.?) )?", text[end:hit.start()], re.I):
            if previous[0] in ("date", "weekday", "period") and key[0] in ("clock", "day_part"):
                found.add(("date_time", previous, key))
            elif key[0] in ("date", "weekday", "period") and previous[0] in ("clock", "day_part"):
                found.add(("date_time", key, previous))
        previous, end = key, hit.end()
    return found


def unsupported_fields(item: dict, due_phrases: list[str]) -> int:
    """Count fields with unsupported date/time evidence. Do not combine parts of separate dates."""
    support = references(item["span"])
    for phrase in due_phrases:
        support.update(references(phrase))
    summary = references(item["summary"] or "")
    due = item.get("due")
    due_refs = references(due) if due else set()
    return int(bool(summary - support)) + int(due is not None and (not due_refs or bool(due_refs - support)))
