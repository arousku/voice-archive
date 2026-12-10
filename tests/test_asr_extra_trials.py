"""ADR 0005 amendment (y): whisper_ft_trial.py --glossary and aalto_asr_trial.py --model. Fictional names, no model."""

from __future__ import annotations

import contextlib
import importlib.util
import io

from .base import REPO, ArchiveTestCase


def load(name):
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ft = load("whisper_ft_trial")
aalto = load("aalto_asr_trial")


class Stop(Exception):
    pass


class GlossaryTests(ArchiveTestCase):
    def test_prompt_form_keeps_capitalised_words_in_order(self):
        self.assertEqual(ft.glossary_prompt(["Ilmari", "mummola", "Zdeňka", "Oona"]),
                         "Sanasto: Ilmari, Zdeňka, Oona.")

    def test_prompt_needs_a_capitalised_word(self):
        with self.assertRaises(ValueError):
            ft.glossary_prompt(["mummola"])

    def run_main(self, *extra):
        seen = {}

        def backend(config, hotwords=None, name_list_sha256=None):
            seen.update(config=config, hotwords=hotwords, sha=name_list_sha256)
            raise Stop

        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            try:
                code = ft.main(["--model", "fi-gaik-glossary", "--archive", str(self.root), *extra,
                                "rec-0123456789abcdef"], backend_class=backend)
            except Stop:
                code = None
        return code, seen

    def test_glossary_sends_prompt_and_turns_conditioning_off(self):
        (self.root / "name-list.txt").write_text("Ilmari: a friend\nOona: a cousin\n", encoding="utf-8")
        _, seen = self.run_main("--glossary")
        self.assertEqual(seen["hotwords"], "Sanasto: Ilmari, Oona.")
        self.assertTrue(seen["sha"])
        self.assertFalse(seen["config"].condition_on_previous_text)

    def test_skip_leaves_a_word_out_of_the_glossary_only(self):
        self.assertEqual(ft.glossary_prompt(["Ilmari", "Oona", "Zdeňka"], ("oona",)), "Sanasto: Ilmari, Zdeňka.")

    def test_skip_word_reaches_the_backend_prompt(self):
        (self.root / "name-list.txt").write_text("Ilmari: a friend\nOona: a cousin\n", encoding="utf-8")
        _, seen = self.run_main("--glossary", "--glossary-skip", "Oona")
        self.assertEqual(seen["hotwords"], "Sanasto: Ilmari.")

    def test_skip_word_not_in_the_list_stops(self):
        (self.root / "name-list.txt").write_text("Ilmari: a friend\n", encoding="utf-8")
        code, seen = self.run_main("--glossary", "--glossary-skip", "Pekka")
        self.assertEqual((code, seen), (2, {}))

    def test_skip_needs_glossary(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            ft.main(["--model", "x", "--glossary-skip", "Oona", "rec-0123456789abcdef"])

    def test_without_glossary_baseline_setup(self):
        (self.root / "name-list.txt").write_text("Ilmari: a friend\n", encoding="utf-8")
        _, seen = self.run_main()
        self.assertIsNone(seen["hotwords"])
        self.assertTrue(seen["config"].condition_on_previous_text)

    def test_glossary_without_name_list_stops(self):
        code, seen = self.run_main("--glossary")
        self.assertEqual(code, 2)
        self.assertEqual(seen, {})


class AaltoModelTests(ArchiveTestCase):
    def test_default_model_keeps_old_prefix(self):
        self.assertEqual(aalto.file_prefix(aalto.MODEL), "aalto")

    def test_other_model_prefix(self):
        self.assertEqual(aalto.file_prefix("GetmanY1/wav2vec2-large-ebranch-36l-fi-471k-finetuned"),
                         "aalto-wav2vec2-large-ebranch-36l-fi-471k-finetuned")

    def test_remote_code_needs_revision(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            aalto.main(["--trust-remote-code", "--archive", str(self.root), "rec-0123456789abcdef"])
