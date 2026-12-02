"""scripts/cleanup_trial.py: guard, marks and payloads. Fictional text. No network, no model."""

from __future__ import annotations

import importlib.util
import os
import unittest
from types import SimpleNamespace as NS

from voice_archive import name_list

from .base import REPO

spec = importlib.util.spec_from_file_location("cleanup_trial", REPO / "scripts" / "cleanup_trial.py")
trial = importlib.util.module_from_spec(spec)
spec.loader.exec_module(trial)

NAMES = name_list.NameList((name_list.Entry("Mikko", "a neighbour"), name_list.Entry("Sade", "a child")), "0" * 64)
ORIGINAL = "Soitin Mikalle eilen ja ostin kolme leipää kaupasta tänään kello 15 sitten menin kotiin"


class GuardTests(unittest.TestCase):
    def test_a_small_fix_to_a_name_list_entry_passes(self):
        self.assertIsNone(trial.guard(ORIGINAL, {"text": ORIGINAL.replace("Mikalle", "Mikolle")}, NAMES))

    def test_a_bad_answer_is_refused(self):
        self.assertEqual(trial.guard(ORIGINAL, None, NAMES), "bad JSON")
        self.assertEqual(trial.guard(ORIGINAL, {"text": ""}, NAMES), "bad JSON")
        self.assertEqual(trial.guard(ORIGINAL, {"text": ORIGINAL + " [x]"}, NAMES), "brackets left")

    def test_more_than_15_percent_changed_is_refused(self):
        rewritten = "Eilen soitin naapurille ja kaupasta tuli kolme leipää sitten kotiin kello 15"
        self.assertIn("15%", trial.guard(ORIGINAL, {"text": rewritten}, NAMES))

    def test_a_changed_number_is_refused(self):
        self.assertEqual(trial.guard(ORIGINAL, {"text": ORIGINAL.replace("15", "16")}, NAMES), "a number or date changed")

    def test_a_new_capitalised_word_outside_the_name_list_is_refused(self):
        self.assertIn("Name list", trial.guard(ORIGINAL, {"text": ORIGINAL.replace("kaupasta", "Prismasta")}, NAMES))

    def test_a_new_capitalised_word_on_the_name_list_passes(self):
        self.assertIsNone(trial.guard(ORIGINAL, {"text": ORIGINAL.replace("Mikalle", "Mikolle").replace("kaupasta", "kaupasta")}, NAMES))


class PayloadTests(unittest.TestCase):
    def test_marks_use_the_probability_threshold_and_keep_the_text(self):
        seg = NS(text=" a b c", words=[NS(word=" a", probability=0.9), NS(word=" b,", probability=0.3),
                                      NS(word=" c", probability=0.5)])
        self.assertEqual(trial.marked_text([seg, NS(text=" d", words=None)]), "a [b,] c d")

    def test_payload_has_the_text_the_prompt_and_only_matching_entries_and_no_id(self):
        p = trial.payload("Soitin Mikolle eilen", NAMES, marked=False)
        system, user = (m["content"] for m in p["messages"])
        self.assertEqual(user, "Soitin Mikolle eilen")
        self.assertIn("- Mikko: a neighbour", system)
        self.assertNotIn("Sade", system)
        self.assertNotIn("[brackets]", system)
        self.assertIn("[brackets]", trial.payload("x", NAMES, marked=True)["messages"][0]["content"])
        self.assertNotIn("rec-", str(p))

    def test_private_json_is_mode_600(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            path = trial.private_json(Path(tmp) / "x.json", {"a": 1})
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
