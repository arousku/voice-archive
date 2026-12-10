"""scripts/punct_trial.py: fictional text and a fake tagger, no model."""

from __future__ import annotations

import importlib.util
import json
import stat

from .base import REPO, ArchiveTestCase

spec = importlib.util.spec_from_file_location("punct_trial", REPO / "scripts" / "punct_trial.py")
trial = importlib.util.module_from_spec(spec)
spec.loader.exec_module(trial)


def fake_tagger(rules: dict[str, str]):
    calls = []

    def tag(words):
        calls.append(list(words))
        return [rules.get(w, "0") for w in words]

    tag.calls = calls
    return tag


class PunctuateTests(ArchiveTestCase):
    def test_labels_become_marks_after_the_word(self):
        tag = fake_tagger({"kauppaan": ".", "maitoa": ",", "tuletko": "?", "lista": ":"})
        text, added = trial.punctuate("mennään kauppaan ostetaan maitoa ja leipää tuletko lista kissa", tag)
        self.assertEqual(text, "mennään kauppaan. ostetaan maitoa, ja leipää tuletko? lista: kissa")
        self.assertEqual(added, 4)

    def test_dash_stands_free(self):
        text, _ = trial.punctuate("no niin sitten", fake_tagger({"niin": "-"}))
        self.assertEqual(text, "no niin - sitten")

    def test_case_and_words_unchanged(self):
        text, _ = trial.punctuate("Sade tuli kotiin", fake_tagger({"kotiin": "."}))
        self.assertEqual(text, "Sade tuli kotiin.")

    def test_existing_mark_not_doubled(self):
        text, added = trial.punctuate("hei. moi", fake_tagger({"hei.": "."}))
        self.assertEqual((text, added), ("hei. moi", 0))

    def test_windows(self):
        tag = fake_tagger({})
        trial.punctuate(" ".join(f"sana{i}" for i in range(7)), tag, window=3)
        self.assertEqual([len(c) for c in tag.calls], [3, 3, 1])

    def test_wrong_label_count_stops(self):
        with self.assertRaises(ValueError):
            trial.punctuate("yksi kaksi", lambda words: ["0"])

    def test_unknown_label_stops(self):
        with self.assertRaises(ValueError):
            trial.punctuate("yksi", lambda words: ["!"])


class MainTests(ArchiveTestCase):
    def test_writes_private_file_and_prints_no_text(self):
        self.state.mkdir(parents=True, exist_ok=True)
        source = self.state / "in.json"
        source.write_text(json.dumps({"rec-0123456789abcdef": "salainen lause tässä"}), encoding="utf-8")
        lines = []
        code = trial.main([str(source)], tagger=fake_tagger({"tässä": "."}), out=lines.append)
        self.assertEqual(code, 0)
        printed = "\n".join(lines)
        self.assertNotIn("salainen", printed)
        self.assertIn("rec-0123456789abcdef", printed)
        path = next((self.state / "summary-trials").glob("punct-in-*.json"))
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")),
                         {"rec-0123456789abcdef": "salainen lause tässä."})

    def test_tagger_error_gives_exit_2_and_no_file(self):
        self.state.mkdir(parents=True, exist_ok=True)
        source = self.state / "in.json"
        source.write_text(json.dumps({"rec-0123456789abcdef": "yksi kaksi"}), encoding="utf-8")
        lines = []
        code = trial.main([str(source)], tagger=lambda words: ["0"], out=lines.append)
        self.assertEqual(code, 2)
        self.assertFalse(list((self.state / "summary-trials").glob("punct-*.json")) if
                         (self.state / "summary-trials").exists() else [])
