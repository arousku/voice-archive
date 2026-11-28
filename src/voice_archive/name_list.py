"""The Name list: words the family uses for one person, place or thing (GLOSSARY; ADR 0004 amendment 2026-11-28).

`<Archive root>/name-list.txt`, written by the owner by hand, one entry per line: `word: note`.
Lines that start with `#` and blank lines are skipped. A word is one token: letters and digits, with
inner hyphens or apostrophes (`Pikku-Myy`). The note is required (the later LLM step uses it).

The list has the same privacy class as the recordings. Nothing here prints a word or a note:
an error names the line number and the reason only, and status lines give counts and a hash prefix.
"""

from __future__ import annotations

import hashlib
import os
import stat
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import wer
from .archive import ArchiveError

FILE = "name-list.txt"
MAX_BYTES = 64 * 1024  # no real Name list is this large: a bigger file is the wrong file
TOKEN_CAP = 223  # faster-whisper 1.2.1 cuts hotwords at max_length // 2 - 1 tokens without a message
TOKEN_WARN = 180  # about 10 names before the cap
_INNER = "-'’"


class HotwordsTooLong(ArchiveError):
    """The hotwords string has more tokens than the engine keeps. The whole run stops."""


@dataclass(frozen=True)
class Entry:
    word: str
    note: str


@dataclass(frozen=True)
class NameList:
    entries: tuple[Entry, ...]
    sha256: str  # of the file bytes

    def words(self) -> list[str]:
        """File order, each word once (the first spelling wins when only the case differs)."""
        seen, out = set(), []
        for entry in self.entries:
            key = entry.word.casefold()
            if key not in seen:
                seen.add(key)
                out.append(entry.word)
        return out


def path_in(root: Path) -> Path:
    return root / FILE


def _valid_word(word: str) -> bool:
    if not word or not word[0].isalnum() or not word[-1].isalnum():
        return False
    return all(ch.isalnum() or ch in _INNER for ch in word)


def parse(data: bytes) -> list[Entry]:
    """Errors name the line number and the reason, never the line text."""
    try:
        text = data.decode("utf-8-sig")  # a Windows editor may write a byte-order mark
    except UnicodeDecodeError:
        raise ArchiveError(f"{FILE}: not UTF-8 text") from None
    entries = []
    for number, raw in enumerate(text.splitlines(), 1):
        line = unicodedata.normalize("NFC", raw).strip()
        if not line or line.startswith("#"):
            continue
        word, colon, note = line.partition(":")
        word, note = word.strip(), note.strip()
        if not colon:
            raise ArchiveError(f"{FILE} line {number}: no ':' (write word: note)")
        if not word:
            raise ArchiveError(f"{FILE} line {number}: no word before ':'")
        if any(ch.isspace() for ch in word):
            raise ArchiveError(f"{FILE} line {number}: the word has a space (one word per entry; use a hyphen)")
        if not _valid_word(word):
            raise ArchiveError(f"{FILE} line {number}: the word must be letters and digits, "
                               f"with inner hyphens or apostrophes only")
        if not note:
            raise ArchiveError(f"{FILE} line {number}: no note after ':'")
        entries.append(Entry(word, note))
    if not entries:
        raise ArchiveError(f"{FILE}: no entries")
    return entries


def load(root: Path, notice: Callable[[str], None] = print) -> NameList | None:
    """None when the file does not exist. A file over MAX_BYTES stops before it is read."""
    path = path_in(root)
    try:
        info = path.stat()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise ArchiveError(f"cannot read {path}: {exc.strerror}") from None
    if not stat.S_ISREG(info.st_mode):
        raise ArchiveError(f"{path} is not a regular file")
    if info.st_size > MAX_BYTES:
        raise ArchiveError(f"{path} has {info.st_size} bytes, more than {MAX_BYTES}: not a Name list")
    try:
        with open(path, "rb") as handle:
            data = handle.read(MAX_BYTES + 1)
    except OSError as exc:
        raise ArchiveError(f"cannot read {path}: {exc.strerror}") from None
    if len(data) > MAX_BYTES:  # it grew after the stat
        raise ArchiveError(f"{path} has more than {MAX_BYTES} bytes: not a Name list")
    if os.name != "nt" and stat.S_IMODE(info.st_mode) & 0o077:
        notice(f"warning: {path} can be read by other users (mode {stat.S_IMODE(info.st_mode):o}). "
               f"It is private like the recordings: chmod 600 {path}")
    return NameList(tuple(parse(data)), hashlib.sha256(data).hexdigest())


def hotwords(name_list: NameList) -> str:
    """The words only (the notes are for the LLM step), joined as one hint string for the engine."""
    return ", ".join(name_list.words())


def status_lines(name_list: NameList, tokens: int | None) -> list[str]:
    """Counts and a hash prefix only, never a word."""
    used = "-" if tokens is None else str(tokens)
    lines = [f"name list: {len(name_list.words())} words, {used} of {TOKEN_CAP} tokens "
             f"(sha {name_list.sha256[:8]})"]
    if tokens is not None and tokens >= TOKEN_WARN:
        lines.append(f"warning: the name list uses {tokens} of {TOKEN_CAP} tokens; over {TOKEN_CAP} the run "
                     f"stops. Keep the names that the ASR gets wrong.")
    return lines


def check_tokens(tokens: int) -> None:
    if tokens > TOKEN_CAP:
        raise HotwordsTooLong(f"the name list gives {tokens} hotwords tokens, more than the {TOKEN_CAP} that "
                              f"faster-whisper keeps (it would cut the rest without a message). Shorten {FILE}.")


def _key(word: str, prefixes: list[str]) -> str | None:
    """The longest list word that `word` starts with (prefixes are casefolded and sorted longest first)."""
    return next((p for p in prefixes if word.startswith(p)), None)


def count_names(correction: str, text: str, name_list: NameList) -> tuple[int, int, int]:
    """(found, total, extra): Name list occurrences in the Correction, how many of them the run text also
    has, and how many more the run text has than the Correction.

    Normalised words (as in WER). A word counts for a list word when it starts with it, ignoring case,
    so an inflected form (`Ainolle`) counts for its base form (`Aino`). Per list word, found is the
    smaller of the two counts, so an extra name in the run never makes up for a missing one; extra is
    the run count minus the Correction count when that is more than 0, also for a list word that the
    Correction does not have.
    """
    prefixes = sorted({w.casefold() for w in name_list.words()}, key=len, reverse=True)

    def counts(source: str) -> dict[str, int]:
        out: dict[str, int] = {}
        for word in wer.words(source, normalised=True):
            key = _key(word, prefixes)
            if key is not None:
                out[key] = out.get(key, 0) + 1
        return out

    ref, hyp = counts(correction), counts(text)
    return (sum(min(n, hyp.get(k, 0)) for k, n in ref.items()), sum(ref.values()),
            sum(max(0, n - ref.get(k, 0)) for k, n in hyp.items()))


# ---- matching for the LLM step (ADR 0005 amendment 2026-11-29); the benchmark count above does not use it ------

def _stems(list_word: str) -> list[str]:
    """The list word, and for its last `kk`, `pp` or `tt` the form with one letter (Pekka: Pekan)."""
    folded = list_word.casefold()
    at = max(folded.rfind(double) for double in ("kk", "pp", "tt"))
    return [folded] if at < 0 else [folded, folded[:at] + folded[at + 1:]]


def present(text: str, list_words: list[str]) -> set[str]:
    """The list words (casefolded) that a word of `text` is a form of.

    A text word matches when it starts with the list word or its one-letter form. The longest match wins;
    equal lengths all count.
    """
    stems = [(stem, word.casefold()) for word in list_words for stem in _stems(word)]
    out: set[str] = set()
    for text_word in wer.words(text, normalised=True):
        hits = [(len(stem), word) for stem, word in stems if text_word.startswith(stem)]
        if hits:
            longest = max(length for length, _ in hits)
            out.update(word for length, word in hits if length == longest)
    return out


def matching_entries(text: str, name_list: NameList) -> list[Entry]:
    """The entries whose word occurs in `text`, in file order."""
    found = present(text, name_list.words())
    return [e for e in name_list.entries if e.word.casefold() in found]

