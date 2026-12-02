"""WER of one ASR run against the newest Correction of a Record (M3 slice B; owner decisions in docs/LOG.md 2026-11-28).

- Words: Unicode NFC, then `(` and `)` are removed (the owner's mark for speech to someone else, such as a pet;
  the words inside count), then a split on whitespace. Strict WER keeps case and punctuation.
- Normalised WER also casefolds and removes punctuation (Unicode category P*) at the two ends of each word
  only, so `linja-auto` stays one word. A word of punctuation only is dropped.
- Neither mode changes colloquial words, digits, compounds or fillers (a Correction keeps the words as said).
- Edits: the smallest number of wrong, missing and extra words (Levenshtein on words, each costs 1).
  WER = edits / words in the Correction, with no cap. A Correction with no words has no WER.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from typing import Iterable

_MARKS = str.maketrans("", "", "()")


def words(text: str, normalised: bool = False) -> list[str]:
    split = unicodedata.normalize("NFC", text).translate(_MARKS).split()
    if not normalised:
        return split
    return [w for w in (_strip_punctuation(w.casefold()) for w in split) if w]


def _strip_punctuation(word: str) -> str:
    start, end = 0, len(word)
    while start < end and unicodedata.category(word[start]).startswith("P"):
        start += 1
    while end > start and unicodedata.category(word[end - 1]).startswith("P"):
        end -= 1
    return word[start:end]


def edits(reference: list[str], hypothesis: list[str]) -> int:
    """Smallest number of word substitutions, deletions and insertions (two-row Levenshtein)."""
    previous = list(range(len(hypothesis) + 1))
    for i, ref_word in enumerate(reference, 1):
        current = [i]
        for j, hyp_word in enumerate(hypothesis, 1):
            current.append(min(previous[j] + 1,            # a missing word
                               current[j - 1] + 1,         # an extra word
                               previous[j - 1] + (ref_word != hyp_word)))  # same or wrong word
        previous = current
    return previous[-1]


@dataclass(frozen=True)
class Score:
    edits: int
    words: int  # in the Correction

    @property
    def rate(self) -> float | None:
        return self.edits / self.words if self.words else None

    def __str__(self) -> str:
        rate = "-" if self.rate is None else f"{self.rate * 100:.1f}%"
        return f"{rate} ({self.edits}/{self.words})"


def score(correction: str, hypothesis: str, normalised: bool = False) -> Score:
    reference = words(correction, normalised)
    return Score(edits(reference, words(hypothesis, normalised)), len(reference))


def total(scores: Iterable[Score]) -> Score:
    """Sum of edits over sum of words, so a long clip weighs more than a short one."""
    scores = list(scores)
    return Score(sum(s.edits for s in scores), sum(s.words for s in scores))
