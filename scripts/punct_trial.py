"""Punctuation trial (ADR 0005 amendment (y)): add punctuation marks to a trial text file, write the result privately.

    .venv/bin/python scripts/punct_trial.py IN.json

IN.json is a {rec-id: text} file from a trial script (for example aalto_asr_trial.py). Each word gets the label that
Horizon-Labs/punctuation-restoration-small gives its last token ("0" = no mark), as the model card says. The model
changes no word and no case: the script checks that the words stay the same and stops otherwise. Windows of
WINDOW words (the model trained on windows of up to 230 words). The result goes to a new mode-600 JSON file
{rec-id: text} in <State root>/summary-trials/, for `summary_trial.py --machine-text --text-file F`. The terminal
shows ids and counts only, never text. Plain transformers, no remote code (the card's punctuate.py is not used).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Callable

from voice_archive import backup_log, benchmark

MODEL = "Horizon-Labs/punctuation-restoration-small"
WINDOW = 150
MARKS = {".", ",", "?", "-", ":"}

Tagger = Callable[[list[str]], list[str]]  # words -> one label per word


def punctuate(text: str, tag: Tagger, window: int = WINDOW) -> tuple[str, int]:
    """Return the text with marks and the number of marks added."""
    words = text.split()
    labels: list[str] = []
    for start in range(0, len(words), window):
        chunk = words[start:start + window]
        chunk_labels = tag(chunk)
        if len(chunk_labels) != len(chunk):
            raise ValueError(f"tagger gave {len(chunk_labels)} labels for {len(chunk)} words")
        labels.extend(chunk_labels)
    out, added = [], 0
    for word, label in zip(words, labels):
        added += label != "0" and not word.endswith(label)
        if label == "0" or word.endswith(label):
            out.append(word)
        elif label == "-":
            out.append(word + " -")
        elif label in MARKS:
            out.append(word + label)
        else:
            raise ValueError(f"unknown label: {label!r}")
    result = " ".join(out)
    if strip_marks(result) != strip_marks(text):
        raise ValueError("the words changed")
    return result, added


def strip_marks(text: str) -> list[str]:
    return [w for w in (word.rstrip(".,?:") for word in text.split()) if w and w != "-"]


def hf_tagger() -> Tagger:
    import torch
    from transformers import AutoModelForTokenClassification, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(MODEL)
    model = AutoModelForTokenClassification.from_pretrained(MODEL, use_safetensors=True).eval()
    id2label = model.config.id2label

    def tag(words: list[str]) -> list[str]:
        encoded = tokenizer(words, is_split_into_words=True, return_tensors="pt", truncation=False)
        with torch.inference_mode():
            ids = model(**encoded).logits[0].argmax(-1).tolist()
        last: dict[int, int] = {}
        for position, word_id in enumerate(encoded.word_ids(0)):
            if word_id is not None:
                last[word_id] = position
        return [id2label[ids[last[i]]] if i in last else "0" for i in range(len(words))]

    return tag


def write_private(texts: dict, prefix: str) -> Path:
    folder = benchmark.report_folder(backup_log.state_root() / "summary-trials")
    path = folder / (prefix + "-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".json")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(texts, handle, ensure_ascii=False, indent=1)
    return path


def main(argv: list[str], tagger: Tagger | None = None, out: Callable[[str], None] = print) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("file")
    args = parser.parse_args(argv)
    source = Path(args.file)
    texts = json.loads(source.read_text(encoding="utf-8"))
    tag = tagger or hf_tagger()
    result = {}
    out("rec-id                words  marks")
    for rec_id, text in texts.items():
        try:
            result[rec_id], added = punctuate(text, tag)
        except ValueError as error:
            out(f"error: {rec_id}: {error}")
            return 2
        out(f"{rec_id}  {len(text.split()):5}  {added:5}")
    out(f"text file (mode 600): {write_private(result, 'punct-' + source.stem)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
