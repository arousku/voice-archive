"""Recognize calendar and clock expressions for the Q7 evidence check."""

from __future__ import annotations

import re
import unicodedata

# Order is shared by the languages. Finnish and Czech forms include common case endings.
_WEEKDAYS = (
    r"monday|maanantai\w*|pondělí", r"tuesday|tiistai\w*|úterý",
    r"wednesday|keskiviikko\w*|středa|středu", r"thursday|torstai\w*|čtvrtek",
    r"friday|perjantai\w*|pátek|pátku", r"saturday|lauantai\w*|sobota|sobotu",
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


# "half past noon" is its own clock time, never a support for "noon". Midnight is hour 0.
_NAMED_HOURS = {"noon": 12, "midnight": 0}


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
_NUMBER = _alternatives((r"\d{1,4}", *_NUMBERS))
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
    ("time_fraction", rf"(quarter|half)[ -](past|to)[ -]({_NUMBER}|noon|midnight)"),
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
    if word.isdecimal():
        return int(word)
    return next(number for spelling, number in _NUMBERS.items() if re.fullmatch(spelling, word, re.I))


def _clock(hour: int, minute: int, meridiem: str | None = None) -> tuple:
    if meridiem:
        hour = hour % 12 + (12 if meridiem.lower() == "p" else 0)
    return ("clock", hour, minute)


def _key(kind: str, parts: tuple) -> tuple:
    if kind == "iso":
        year, month, day = map(int, parts)
        return ("date", day, month, year)
    if kind == "dmy":
        day, separator, month, year = parts
        # A slash can mean day/month or month/day. Only the same spelling
        # can support that reference.
        kind = "slash_date" if separator == "/" else "date"
        return (kind, int(day), int(month), int(year) if year else None)
    if kind in ("named_md", "named_dm"):
        day, month = (parts[1], parts[0]) if kind == "named_md" else parts[:2]
        year = parts[2]
        return ("date", int(re.match(r"\d+", day)[0]), _index(_MONTHS, month), int(year) if year else None)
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
        to = direction.lower() == "to"
        named = _NAMED_HOURS.get(number.lower())
        if named is not None:
            return _clock((named - 1) % 24, 60 - minutes) if to else _clock(named, minutes)
        hour = _int(number)
        return _clock((hour - 1) % 12 or 12, 60 - minutes) if to else _clock(hour, minutes)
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


_RELATIONS = {
    word: relation
    for relation, forms in (
        ("opening", ("not before", "no earlier than", "no sooner than", "starting", "from", "as of",
                     "aikaisintaan", "varhaisimmin", "nejdříve", "od")),
        ("approximate", ("about", "around", "roughly", "noin", "suunnilleen", "asi", "přibližně", "zhruba")),
        ("before", ("before", "ennen", "před")),
        ("by", ("by", "viimeistään", "do", "nejpozději")),
        ("after", ("after", "jälkeen", "po")),
        ("on", ("on",)),
    )
    for word in forms
}
_SUFFIX_RELATIONS = {"mennessä": "by", "jälkeen": "after", "alkaen": "opening", "lähtien": "opening",
                     "at the earliest": "opening", "onward": "opening", "onwards": "opening"}
_BOUNDARY_WORDS = "|".join(_RELATIONS)
_SCOPE_WORDS = "|".join(word for word, relation in _RELATIONS.items() if relation in ("opening", "approximate"))
_BOUNDARY_PREFIX = rf"(?:(?P<scope>{_SCOPE_WORDS}) (?:on |at |from |by )?|(?P<boundary>{_BOUNDARY_WORDS}) )"
_BEFORE_WINDOW = re.compile(rf"\b{_BOUNDARY_PREFIX}$", re.I)
_AFTER_WINDOW = re.compile(rf" ({'|'.join(_SUFFIX_RELATIONS)})\b", re.I)
_ADJACENT = re.compile(rf"[ ,]*(?:(?:at|v|ve|kello|klo\.?) |{_BOUNDARY_PREFIX})?", re.I)


def _relation(prefix: re.Match | None, suffix: re.Match | None) -> str:
    if suffix:
        return next(relation for word, relation in _SUFFIX_RELATIONS.items() if re.fullmatch(word, suffix[1], re.I))
    if prefix:
        value = prefix["scope"] or prefix["boundary"]
        return next(relation for word, relation in _RELATIONS.items() if re.fullmatch(word, value, re.I))
    return "on"


def _reference(hit: re.Match) -> tuple:
    kind = hit.lastgroup
    return _key(kind, _PATTERNS[kind].fullmatch(hit.group()).groups())


def references(text: str) -> set[tuple]:
    """Recognized references, with translations and numeric formats mapped to comparable values."""
    text = " ".join(text.split())
    found = set()
    previous = None
    end = 0
    for hit in _TEMPORAL.finditer(text):
        key = _reference(hit)
        relation = _relation(_BEFORE_WINDOW.search(text, 0, hit.start()), _AFTER_WINDOW.match(text, hit.end()))
        current = ("relation", relation, key)
        found.add(key)
        found.add(current)
        if previous is not None and _ADJACENT.fullmatch(text, end, hit.start()):
            if previous[2][0] in ("date", "slash_date", "weekday", "period") and key[0] in ("clock", "day_part"):
                found.add(("date_time", previous, current))
            elif key[0] in ("date", "slash_date", "weekday", "period") and previous[2][0] in ("clock", "day_part"):
                found.add(("date_time", current, previous))
        previous, end = current, hit.end()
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


_BARE_WINDOW = re.compile(
    r"(?:today|tomorrow|(?:the )?day after tomorrow|tänään|huomenna|ylihuomenna|dnes|zítra|pozítří|"
    r"(?:maanantai|tiistai|keskiviikko|torstai|perjantai|lauantai|sunnuntai)na)", re.I
)
_UNSURE_SCOPE = re.compile(
    r"\b(?:not|never|maybe|perhaps|if|who|whom|whose|what|which|when|because|"
    r"ei|en|et|emme|ette|eivät|ehkä|jos|joka|jotka|jonka|johon|mitä|mikä|että|kun|jolloin|"
    r"možná|pokud|kdo|který|která|které|co|že|když)\b|n['’]t\b", re.I
)
# A Todo with a soft word gets no Event time (owner, 2026-12-13). The forms are listed: a wider stem would also
# hide firm wording (pitää, varmasti, voissa, the month May). Not soft on purpose: can, voin, můžu, want, haluan,
# past-tense must, must, need to, täytyy, pitää, musím. Known limit: "saattaa" can also mean "to escort".
# Finnish clitics, also the spoken ones (-ki, -kaa, voisiksä).
_CLITICS = r"(?:ko|kö|han|hän|pa|pä|kin|kaan|kään|ki|kaa|kää|ks|ksä|ksää|s|sä|sää|mä|mää)*"
# Conditional endings, in both vowel harmonies. None at all is the spoken short form (pitäis, vois).
_ENDINGS = r"(?:i(?:n|t|mme|mmä|mma|tte|vat|vät)?)?"
_SOFT = re.compile("|".join((
    r"\b(?:might|could|should|would|probably|oughta)\b",
    r"['’]d\b",
    r"\bought to\b",
    r"\bhop(?:e|es|ed|ing) to\b",
    r"\b(?-i:may|MAY)\b",  # May with one capital is the month
    # Finnish conditionals. The "i" before the ending can drop in speech (pitäs, saattas).
    rf"\b(?:pitäi?s|vois|saattai?s|haluai?s|haluis|kannattai?s|tahtoi?s|taitai?s){_ENDINGS}{_CLITICS}\b",
    rf"\b(?:pidettäi?s|voitai?s|saatettai?s|haluttai?s|kannatettai?s|tahdottai?s|taidettai?s)(?:i(?:in)?)?{_CLITICS}\b",
    # saattaa: may, might
    rf"\b(?:saatan|saatat|saattaa|saatamme|saatatte|saattavat|saatetaan){_CLITICS}\b",
    rf"\b(?:saatoin|saatoit|saattoi|saatoimme|saatoitte|saattoivat|saatettiin){_CLITICS}\b",
    rf"\b(?:saattanut|saattaneet|saattanee|saattanevat){_CLITICS}\b",
    # taitaa: probably
    rf"\b(?:taidan|taidat|taitaa|taidamme|taidatte|taitavat|taidetaan){_CLITICS}\b",
    rf"\b(?:taisin|taisit|taisi|taisimme|taisitte|taisivat|taidettiin|tainnut|tainneet){_CLITICS}\b",
    rf"\b(?:varmaan|varmaa|luultavasti|vaikka){_CLITICS}\b",
    r"\b(?-i:kai)(?:han|pa|keti)?\b",  # Kai with a capital is a name
    rf"\b(?:ehkä|jos){_CLITICS}\b",  # ehkäpä, ehkäs, jospa: the older unsure check reads whole words only
    rf"\b(?:olisi?|oisi?){_CLITICS}(?: \w+)? hyvä\w*",
    # Czech: every conditional with these forms of "by", and some words for "probably".
    r"\b(?:kdy)?(?:bych|bychom|bychme|bys|bysem|bysme|byste)\b",
    r"\b(?:bylo by|by bylo) dobr[éý]\b",
    r"\b(?:snad|asi|nejspíše?)\b",
)), re.I)
# The third person "by" counts only with one of these participles, in any order and at any distance. An English
# "by" before an English time is not the Czech word.
_ENGLISH_AFTER_BY = (
    r"(?:the )?(?:day after tomorrow|end|today|tonight|tomorrow|next|this|noon|midnight|half|quarter|christmas|"
    r"easter|midsummer|monday|tuesday|wednesday|thursday|friday|saturday|sunday|january|february|march|april|may|"
    r"june|july|august|september|october|november|december|"
    r"\d{1,2}(?:st|nd|rd|th)|\d{1,2}(?::\d\d)? ?[ap]\.?m|"
    r"\d{1,2} (?:january|february|march|april|may|june|july|august|september|october|november|december))"
)
_CZECH_CONDITIONAL = (
    re.compile(r"\b(?:(?:ne)?(?:mohl|měl|chtěl)[aoiy]?|(?:ne)?moh|rád[aiyo]?)\b", re.I),
    re.compile(rf"\b(?:kdy)?by\b(?! {_ENGLISH_AFTER_BY}\b)", re.I),
)
_FUTURE_DAY = {r"today|tänään|dnes": 0, r"tomorrow|huomenna|zítra": 1,
               r"(?:the )?day after tomorrow|ylihuomenna|pozítří": 2}


def _soft_wording(span: str) -> bool:
    return bool(_SOFT.search(span)) or all(part.search(span) for part in _CZECH_CONDITIONAL)


def spoken_window(span: str) -> str | None:
    """Keep one recognized window at the end of an explicit time phrase."""
    span = " ".join(span.split())
    matches = list(_TEMPORAL.finditer(span))
    checked = unicodedata.normalize("NFC", span)  # decomposed ä or ě must not hide a word from the checks
    if len(matches) != 1 or _UNSURE_SCOPE.search(checked):
        return None
    if _soft_wording(checked):
        return None
    [hit] = matches
    before, after = span[:hit.start()], span[hit.end():]
    prefix = _BEFORE_WINDOW.search(before)
    suffix = _AFTER_WINDOW.match(after)
    if _relation(prefix, suffix) in ("after", "opening", "approximate"):
        return None
    end = hit.end() + (suffix.end() if suffix else 0)
    if span[end:].strip(" .!"):
        return None
    if prefix or suffix:
        return span[prefix.start() if prefix else hit.start():end]
    if _BARE_WINDOW.fullmatch(hit.group()):
        return hit.group()
    return None


def calendar_window(phrase: str) -> tuple | None:
    """Return a complete date, a relative day or a weekday deadline."""
    key = _reference(_TEMPORAL.search(phrase))
    kind, *parts = key
    if kind == "date" and parts[2] is not None:
        return key
    if kind == "weekday" and parts[0] is None and window_relation(phrase) in ("before", "by"):
        return key
    if kind == "period":
        pattern = _PERIODS[parts[0] - 1]
        if pattern in _FUTURE_DAY:
            return ("relative_day", _FUTURE_DAY[pattern])
    return None


def window_relation(phrase: str) -> str:
    """Return the boundary wording of a recognized phrase."""
    hit = _TEMPORAL.search(phrase)
    return _relation(_BEFORE_WINDOW.search(phrase, 0, hit.start()), _AFTER_WINDOW.match(phrase, hit.end()))
