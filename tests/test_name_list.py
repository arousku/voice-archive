"""Name list and hotwords (names slice part 1; ADR 0004 amendment 2026-11-28).

Every name and note here is fictional. Expected counts are written down by hand, and the file hash
comes from the `sha256sum` tool, not from the code under test.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import types
import unittest
from unittest import mock

from voice_archive import archive as arch
from voice_archive import asr_faster_whisper as fw
from voice_archive import backup, benchmark, importer, records, restore_test, verify
from voice_archive import name_list as names
from voice_archive.archive import ArchiveError

from .base import NOW, ArchiveTestCase, make_model_folder
from .test_asr_faster_whisper import Seg, fake_model, patch_language_codes
from . import test_benchmark as tb  # a module import: its test classes must not run twice here
from .test_restore_test import FakeRestic, snapshots_json
from .test_transcribe import HELLO, LATE, WORLD

# Fictional entries. The words must never reach stdout, an error message or a report header.
LIST_TEXT = ("# fictional family words\n"
             "\n"
             "Aino: the eldest child\n"
             "Väinö: grandfather on the farm\n"
             "aino: same child, other case\n"
             "Pikku-Myy: the cat\n")
WORDS = ("Aino", "Väinö", "Pikku-Myy")
HOTWORDS = "Aino, Väinö, Pikku-Myy"
SECRET = "Ilmatar"  # stands for a private name on a bad line


class FakeTokenizer:
    """Counts whitespace-separated pieces, or returns `fixed` tokens. Records what it was given."""

    def __init__(self, fixed=None):
        self.fixed, self.seen = fixed, []

    def encode(self, text, add_special_tokens=True):
        self.seen.append((text, add_special_tokens))
        n = self.fixed if self.fixed is not None else len(text.split())
        return types.SimpleNamespace(ids=list(range(n)))


def with_tokenizer(model_class, fixed=None):
    model_class.hf_tokenizer = FakeTokenizer(fixed)
    return model_class


def sha256sum(path) -> str:
    return subprocess.run(["sha256sum", str(path)], check=True, capture_output=True, text=True).stdout.split()[0]


def write_list(root, text=LIST_TEXT, mode=0o600):
    path = root / names.FILE
    path.write_bytes(text.encode("utf-8"))
    path.chmod(mode)
    return path


def assert_no_word(case, text):
    for word in WORDS + (SECRET,):
        case.assertNotIn(word, text)


class ParseTests(ArchiveTestCase):
    def test_words_in_file_order_once_and_the_hint_string(self):
        write_list(self.root)
        lines = []
        name_list = names.load(self.root, lines.append)
        self.assertEqual(lines, [])  # mode 600: no warning
        self.assertEqual([e.word for e in name_list.entries], ["Aino", "Väinö", "aino", "Pikku-Myy"])
        self.assertEqual(name_list.words(), list(WORDS))
        self.assertEqual(names.hotwords(name_list), HOTWORDS)
        self.assertEqual(name_list.sha256, sha256sum(self.root / names.FILE))

    def test_missing_file_is_none(self):
        self.assertIsNone(names.load(self.root, lambda line: None))

    def test_bad_lines_name_the_line_number_and_never_the_text(self):
        cases = {
            f"{SECRET} without colon\n": "line 1: no ':'",
            f"# c\n: {SECRET} note only\n": "line 2: no word before ':'",
            f"\n\nIso {SECRET}: two words\n": "line 3: the word has a space",
            f"{SECRET},x: comma\n": "line 1: the word must be letters and digits",
            f"-{SECRET}: leading hyphen\n": "line 1: the word must be letters and digits",
            f"Aino: ok\n{SECRET}:   \n": "line 2: no note after ':'",
            "# only a comment\n\n": "no entries",
        }
        for text, reason in cases.items():
            with self.subTest(reason=reason):
                write_list(self.root, text)
                with self.assertRaises(ArchiveError) as caught:
                    names.load(self.root, lambda line: None)
                self.assertIn(reason, str(caught.exception))
                self.assertNotIn(SECRET, str(caught.exception))

    def test_not_utf8_is_an_error_without_text(self):
        (self.root / names.FILE).write_bytes(SECRET.encode() + b": \xff\xfe\n")
        with self.assertRaises(ArchiveError) as caught:
            names.load(self.root, lambda line: None)
        self.assertIn("not UTF-8", str(caught.exception))
        self.assertNotIn(SECRET, str(caught.exception))

    def test_a_byte_order_mark_from_a_windows_editor_is_accepted(self):
        (self.root / names.FILE).write_bytes(b"\xef\xbb\xbf" + LIST_TEXT.encode("utf-8"))
        self.assertEqual(names.load(self.root, lambda m: None).words(), list(WORDS))

    def test_size_cap_is_64_kib(self):
        line = "# " + "x" * 61 + "\n"  # 64 bytes
        fits = "Aino: child\n" + line * ((65536 - 12) // 64) + "#" * ((65536 - 12) % 64)
        self.assertEqual(len(fits.encode()), 65536)
        write_list(self.root, fits)
        self.assertEqual(names.load(self.root, lambda m: None).words(), ["Aino"])
        write_list(self.root, fits + "#")
        with self.assertRaises(ArchiveError) as caught:
            names.load(self.root, lambda m: None)
        self.assertIn("65537 bytes", str(caught.exception))

    @unittest.skipIf(os.name == "nt", "POSIX modes")
    def test_readable_by_others_gives_a_warning_and_still_loads(self):
        write_list(self.root, mode=0o644)
        lines = []
        self.assertEqual(names.load(self.root, lines.append).words(), list(WORDS))
        self.assertEqual(len(lines), 1)
        self.assertIn("chmod 600", lines[0])
        self.assertIn("mode 644", lines[0])
        assert_no_word(self, lines[0])

    def test_status_lines_hold_counts_only_and_warn_at_180_tokens(self):
        write_list(self.root)
        name_list = names.load(self.root, lambda m: None)
        sha = sha256sum(self.root / names.FILE)
        self.assertEqual(names.status_lines(name_list, 179),
                         [f"name list: 3 words, 179 of 223 tokens (sha {sha[:8]})"])
        lines = names.status_lines(name_list, 180)
        self.assertEqual(len(lines), 2)
        self.assertIn("uses 180 of 223 tokens", lines[1])
        assert_no_word(self, "\n".join(lines))

    def test_token_cap(self):
        names.check_tokens(223)
        with self.assertRaises(names.HotwordsTooLong):
            names.check_tokens(224)


class CountNamesTests(unittest.TestCase):
    def setUp(self):
        self.list = names.NameList(tuple(names.Entry(w, "fictional") for w in WORDS), "0" * 64)

    def test_inflected_forms_count_for_the_base_form(self):
        correction = "Aino ja Väinö menivät. Ainolle soitettiin, ja Pikku-Myy nukkui."
        text = "aino ja väinö menivät. Ainon soitettiin ja pikku myy nukkui."
        # Correction: Aino x2 (Aino, Ainolle), Väinö x1, Pikku-Myy x1 = 4.
        # Run: aino x2 (aino, Ainon), väinö x1, "pikku myy" is two words and matches nothing = 3 found, 0 extra.
        self.assertEqual(names.count_names(correction, text, self.list), (3, 4, 0))

    def test_extra_names_in_the_run_never_make_up_for_missing_ones(self):
        # Aino: 1 in the Correction, 3 in the run = found 1, extra 2. Väinö: 1 and 0 = found 0.
        self.assertEqual(names.count_names("Aino ja Väinö", "Aino Aino Aino", self.list), (1, 2, 2))

    def test_extra_is_per_list_word_so_a_missing_name_never_hides_an_added_one(self):
        # Aino: 2 in the Correction, 0 in the run. Väinö: 1 and 3 = found 1, extra 2.
        # A net count (run 3 minus Correction 3) would give 0 extra.
        self.assertEqual(names.count_names("Aino Aino Väinö", "Väinö Väinö Väinö", self.list), (1, 3, 2))

    def test_no_names_in_the_correction(self):
        # The run added one name that the Correction does not have at all.
        self.assertEqual(names.count_names("hei maailma", "Aino", self.list), (0, 0, 1))

    def test_the_longest_list_word_wins(self):
        short = names.NameList((names.Entry("Eli", "x"), names.Entry("Elina", "y")), "0" * 64)
        # "Elina" in the Correction is Elina, not Eli; the run wrote "Eli", so Elina is not found.
        # "Eli" in the run is Eli, an extra name, not a found Elina.
        self.assertEqual(names.count_names("Elina tuli", "Eli tuli", short), (0, 1, 1))
        # The other way: the run wrote "Elina" for the Correction's "Eli": nothing found, one extra.
        self.assertEqual(names.count_names("Eli tuli", "Elina tuli", short), (0, 1, 1))


class MatchTests(unittest.TestCase):
    """The match rule of the LLM step (ADR 0005 2026-11-29). Fictional names, expected sets written by hand."""

    WORDS = ["Aino", "Pekka", "Matti", "Hana", "Ainola"]

    def test_an_inflected_form_matches_its_base_form(self):
        self.assertEqual(names.present("Soitan Ainolle.", self.WORDS), {"aino"})

    def test_a_double_k_p_or_t_may_appear_once(self):
        self.assertEqual(names.present("Pekan auto ja Matin talo", self.WORDS), {"pekka", "matti"})
        self.assertEqual(names.present("Lapun kanssa", ["Lappu"]), {"lappu"})

    def test_only_the_last_double_letter_is_reduced(self):
        self.assertEqual(names.present("Mattikan talo", ["Mattikka"]), {"mattikka"})
        self.assertEqual(names.present("Matikkan talo", ["Mattikka"]), set())

    def test_another_stem_change_does_not_match(self):
        self.assertEqual(names.present("Hany a Pena", self.WORDS), set())

    def test_a_word_inside_another_word_does_not_match(self):
        self.assertEqual(names.present("Kaino Opekka", self.WORDS), set())

    def test_the_longest_list_word_wins(self):
        self.assertEqual(names.present("Ainolassa", self.WORDS), {"ainola"})

    def test_matching_entries_keeps_file_order_and_every_line_of_a_word(self):
        name_list = names.NameList(tuple(names.parse(b"Pekka: one\nAino: two\nMatti: three\npekka: four\n")), "0" * 64)
        found = names.matching_entries("aino ja PEKAN koira", name_list)
        self.assertEqual([e.note for e in found], ["one", "two", "four"])


class BackendTests(ArchiveTestCase):
    def setUp(self):
        super().setUp()
        patch_language_codes(self)
        self.models = self.tmp / "models"
        make_model_folder(self.models / "large-v3-turbo")

    def backend(self, model, **kw):
        return fw.FasterWhisperBackend(fw.AsrConfig(model_dir=self.models, device="cpu"), notice=lambda m: None,
                                       whisper_model=model, engine_version="1.2.1", **kw)

    def real_runs(self, model):
        return [r[2] for r in model.runs if isinstance(r[1], str)]

    def test_hotwords_reach_the_engine_and_the_settings(self):
        model = with_tokenizer(fake_model(segments=[Seg(0.0, 1.0, "x", -0.1, 0.1)]))
        backend = self.backend(model, hotwords=HOTWORDS, name_list_sha256="ab" * 32)
        backend.transcribe(self.tmp / "a.mp3")
        self.assertEqual(self.real_runs(model)[0]["hotwords"], HOTWORDS)
        self.assertEqual((backend.settings["hotwords"], backend.settings["name_list_sha256"]), (HOTWORDS, "ab" * 32))
        self.assertEqual(model.hf_tokenizer.seen, [(" " + HOTWORDS, False)])  # as faster-whisper 1.2.1 encodes it
        self.assertEqual(backend.hotwords_tokens, 3)  # "Aino," "Väinö," "Pikku-Myy"

    def test_without_a_list_no_hotwords_and_no_settings_keys(self):
        model = fake_model(segments=[Seg(0.0, 1.0, "x", -0.1, 0.1)])
        backend = self.backend(model)
        backend.transcribe(self.tmp / "a.mp3")
        self.assertIsNone(self.real_runs(model)[0]["hotwords"])
        self.assertNotIn("hotwords", backend.settings)
        self.assertNotIn("name_list_sha256", backend.settings)
        self.assertIsNone(backend.hotwords_tokens)

    def test_benchmark_can_switch_hotwords_off_per_run(self):
        model = with_tokenizer(fake_model(segments=[Seg(0.0, 1.0, "x", -0.1, 0.1)]))
        backend = self.backend(model, hotwords=HOTWORDS, name_list_sha256="ab" * 32)
        backend.transcribe(self.tmp / "a.mp3", hotwords=False)
        backend.transcribe(self.tmp / "a.mp3", hotwords=True)
        self.assertEqual([k["hotwords"] for k in self.real_runs(model)], [None, HOTWORDS])

    def test_hotwords_on_without_a_list_is_an_error(self):
        backend = self.backend(fake_model())
        with self.assertRaises(ValueError):
            backend.transcribe(self.tmp / "a.mp3", hotwords=True)

    def test_over_223_tokens_stops_after_the_load_before_any_clip(self):
        model = with_tokenizer(fake_model(), fixed=224)
        with self.assertRaises(names.HotwordsTooLong):
            self.backend(model, hotwords=HOTWORDS, name_list_sha256="ab" * 32)
        self.assertEqual(self.real_runs(model), [])
        with_tokenizer(model, fixed=223)
        self.assertEqual(self.backend(model, hotwords=HOTWORDS, name_list_sha256="ab" * 32).hotwords_tokens, 223)

    def test_no_tokenizer_means_no_run_not_a_skipped_check(self):
        with self.assertRaises(ArchiveError):
            self.backend(fake_model(), hotwords=HOTWORDS, name_list_sha256="ab" * 32)

    def test_hotwords_and_hash_go_together(self):
        with self.assertRaises(ValueError):
            self.backend(fake_model(), hotwords=HOTWORDS)

    def test_config_default_is_off_and_asr_toml_can_switch_it_on(self):
        self.assertIs(fw.AsrConfig().name_list, False)
        self.assertIs(fw.load_config().name_list, False)
        self.state.mkdir(parents=True, exist_ok=True)
        (self.state / "asr.toml").write_text("name_list = true\n", encoding="utf-8")
        self.assertIs(fw.load_config().name_list, True)
        self.assertIs(fw.load_config({"name_list": False}).name_list, False)
        (self.state / "asr.toml").write_text('name_list = "yes"\n', encoding="utf-8")
        with self.assertRaises(ArchiveError):
            fw.load_config()


class TranscribeCliTests(ArchiveTestCase):
    def setUp(self):
        super().setUp()
        patch_language_codes(self)
        self.models = self.tmp / "models"
        make_model_folder(self.models / "large-v3-turbo")
        self.make("a.mp3", b"hello")
        importer.import_folder(self.archive, self.src, now=LATE)
        self.state.mkdir(parents=True, exist_ok=True)
        self.toml = self.state / "asr.toml"
        self.toml.write_text(f'model_dir = "{self.models}"\n', encoding="utf-8")

    def run_transcribe(self, model, *flags):
        with mock.patch.object(fw, "_import_whisper_model", return_value=(model, "1.2.1")):
            return self.run_cli("transcribe", "--archive", str(self.root), "--pending", "--device", "cpu", *flags)

    def entry(self):
        record = json.loads(records.find_record_path(self.archive, HELLO).read_text(encoding="utf-8"))
        return record["transcriptions"][0]

    def test_flag_on_stores_the_string_and_the_file_hash_and_prints_counts_only(self):
        write_list(self.root)
        model = with_tokenizer(fake_model(segments=[Seg(0.0, 1.0, "x", -0.1, 0.1)]))
        code, out, err = self.run_transcribe(model, "--name-list")
        self.assertEqual(code, 0, out + err)
        settings = self.entry()["settings"]
        self.assertEqual(settings["hotwords"], HOTWORDS)
        self.assertEqual(settings["name_list_sha256"], sha256sum(self.root / names.FILE))
        self.assertIn("name list: 3 words, 3 of 223 tokens", out)
        assert_no_word(self, out + err)

    def test_file_present_but_off_by_default(self):
        write_list(self.root)
        model = with_tokenizer(fake_model(segments=[Seg(0.0, 1.0, "x", -0.1, 0.1)]))
        code, out, err = self.run_transcribe(model)
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("hotwords", self.entry()["settings"])
        self.assertIsNone([r[2] for r in model.runs if isinstance(r[1], str)][0]["hotwords"])
        self.assertNotIn("name list", out)

    def test_flag_off_overrides_asr_toml(self):
        write_list(self.root)
        self.toml.write_text(f'model_dir = "{self.models}"\nname_list = true\n', encoding="utf-8")
        model = with_tokenizer(fake_model(segments=[Seg(0.0, 1.0, "x", -0.1, 0.1)]))
        code, out, err = self.run_transcribe(model, "--no-name-list")
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("hotwords", self.entry()["settings"])

    def test_on_without_the_file_stops_before_the_model_loads(self):
        model = with_tokenizer(fake_model())
        code, out, err = self.run_transcribe(model, "--name-list")
        self.assertNotEqual(code, 0)
        self.assertIn(names.FILE, out + err)
        self.assertEqual(model.calls, [])
        self.assertEqual(records.load_record(records.find_record_path(self.archive, HELLO))["transcriptions"], [])

    def test_bad_line_stops_before_the_model_loads_without_text(self):
        write_list(self.root, f"Aino: child\nIso {SECRET}: two words\n")
        model = with_tokenizer(fake_model())
        code, out, err = self.run_transcribe(model, "--name-list")
        self.assertNotEqual(code, 0)
        self.assertIn("line 2", out + err)
        self.assertNotIn(SECRET, out + err)
        self.assertEqual(model.calls, [])

    def test_too_many_tokens_adds_no_entry(self):
        write_list(self.root)
        model = with_tokenizer(fake_model(segments=[Seg(0.0, 1.0, "x", -0.1, 0.1)]), fixed=224)
        code, out, err = self.run_transcribe(model, "--name-list")
        self.assertNotEqual(code, 0)
        self.assertIn("224", out + err)
        self.assertEqual(records.load_record(records.find_record_path(self.archive, HELLO))["transcriptions"], [])
        assert_no_word(self, out + err)


class BenchmarkTests(tb.BenchmarkBase):
    transcribe_and_correct = tb.WerTests.transcribe_and_correct

    def setUp(self):
        super().setUp()
        self.files = {c.record_id: c.path.name for c in benchmark.prepare_clips(self.archive, [HELLO, WORLD])}
        self.configs_v3 = self.configs("large-v3")

    def line(self, rec_id, setup):
        (found,) = [x for x in self.lines if x.startswith(f"{rec_id}  large-v3  VAD on  setup {setup}  ")]
        return found

    def setups(self, value):
        return benchmark.parse_setups(None, None, self.configs_v3[0], value)

    def bm(self, model, value="on,off", **kw):
        return self.run_bm(model, configs=self.configs_v3, vads=(True,), setups=self.setups(value), **kw)

    def header(self, path):
        return path.read_text(encoding="utf-8").split("## Models")[0]

    def test_on_and_off_pass_hotwords_only_to_the_on_runs(self):
        write_list(self.root)
        self.assertEqual([s.label for s in self.setups("on,off")], ["fi+names", "fi"])
        model = with_tokenizer(fake_model(segments=[Seg(0.0, 1.0, "x", None, None)], info=tb.INFO))
        path = self.bm(model)
        real = [r[2] for r in model.runs if isinstance(r[1], str)]
        self.assertEqual([k["hotwords"] for k in real], [HOTWORDS, HOTWORDS, None, None])  # 2 clips each
        self.assertEqual(len(model.calls), 1)  # one load for both setups
        header = self.header(path)
        self.assertIn("- name list: on, off (+names = its words as hotwords); 3 words, 3 of 223 tokens, sha "
                      + sha256sum(self.root / names.FILE)[:8], header)
        assert_no_word(self, path.read_text(encoding="utf-8"))  # the fake text has no name either
        assert_no_word(self, "\n".join(self.lines))
        self.assertIn(f"name list: 3 words, 3 of 223 tokens (sha {sha256sum(self.root / names.FILE)[:8]})",
                      self.lines)

    def test_name_count_per_run_and_in_the_totals_for_on_and_off(self):
        write_list(self.root)
        self.transcribe_and_correct(HELLO, "Aino ja Väinö soittivat Ainolle")  # 3 name words
        self.transcribe_and_correct(WORLD, "hei maailma")  # none
        texts = {("large-v3", self.files[HELLO]): "aino ja vainö soittivat Ainolle",  # Väinö missed: 2/3 +0
                 ("large-v3", self.files[WORLD]): "hei Aino maailma"}  # a name the Correction lacks: 0/0 +1
        path = self.bm(with_tokenizer(tb.text_model(texts)))
        for label in ("fi+names", "fi"):
            self.assertTrue(self.line(HELLO, label).endswith("  names 2/3 +0"), self.line(HELLO, label))
            self.assertTrue(self.line(WORLD, label).endswith("  names 0/0 +1"), self.line(WORLD, label))
        for label in ("fi+names", "fi"):
            (total,) = [x for x in self.lines if x.startswith(f"total large-v3  setup {label}  VAD on")]
            self.assertIn("  names 2/3 +1  over 2 of 2 clip(s)", total)
        report = path.read_text(encoding="utf-8")
        self.assertEqual(report.count("| 2/3 +1 |"), 2)  # Summary: one row per setup
        self.assertEqual(report.count("| 2/3 +0 |"), 2)  # HELLO table
        self.assertEqual(report.count("| 0/0 +1 |"), 2)  # WORLD table
        self.assertIn("+x: per list word, the run has that many more than the Correction", self.header(path))
        for line in report.splitlines():
            if line.startswith("| model "):
                header_cells = line.count("|")
            elif line.startswith("| large-v3 "):
                self.assertEqual(line.count("|"), header_cells, line)

    def test_off_only_still_counts_names_and_never_sends_hotwords(self):
        write_list(self.root)
        self.transcribe_and_correct(HELLO, "Aino tuli")
        texts = {("large-v3", self.files[HELLO]): "Aino tuli", ("large-v3", self.files[WORLD]): "x"}
        model = with_tokenizer(tb.text_model(texts))
        self.bm(model, "off")
        self.assertTrue(all(r[2]["hotwords"] is None for r in model.runs if isinstance(r[1], str)))
        self.assertIn("names 1/1 +0", self.line(HELLO, "fi"))
        self.assertEqual(model.hf_tokenizer.seen, [])

    def test_on_without_the_file_stops_before_any_load(self):
        model = with_tokenizer(fake_model(info=tb.INFO))
        with self.assertRaises(ArchiveError):
            self.bm(model)
        self.assertEqual(model.calls, [])

    def test_too_many_tokens_stops_the_whole_run(self):
        write_list(self.root)
        model = with_tokenizer(fake_model(info=tb.INFO), fixed=224)
        with self.assertRaises(names.HotwordsTooLong):
            self.run_bm(model, setups=self.setups("on"), vads=(True,))  # two models: the second never loads
        self.assertEqual(len(model.calls), 1)
        self.assertEqual([r for r in model.runs if isinstance(r[1], str)], [])

    def test_no_file_says_so_and_shows_no_name_count(self):
        model = fake_model(segments=[Seg(0.0, 1.0, "x", None, None)], info=tb.INFO)
        path = self.bm(model, "off")
        self.assertIn("- name list: none", self.header(path))
        self.assertFalse([x for x in self.lines if "names " in x])

    def test_cli_flag_and_bad_value(self):
        write_list(self.root)
        model = with_tokenizer(fake_model(segments=[Seg(0.0, 1.0, "x", -0.1, 0.1)], info=tb.INFO))
        with mock.patch.object(fw, "_import_whisper_model", return_value=(model, "1.2.1")):
            code, out, err = self.run_cli("benchmark", "--archive", str(self.root), HELLO, "--models", "large-v3",
                                          "--vad", "on", "--device", "cpu", "--name-list", "on,off")
            self.assertEqual(code, 0, out + err)
            self.assertEqual([r[2]["hotwords"] for r in model.runs if isinstance(r[1], str)], [HOTWORDS, None])
            assert_no_word(self, out + err)
            code, out, err = self.run_cli("benchmark", "--archive", str(self.root), HELLO, "--name-list", "yes")
        self.assertNotEqual(code, 0)
        self.assertIn("--name-list takes on and/or off", out + err)


class FileSafetyTests(ArchiveTestCase):
    """The Name list is one more file at the top of the Archive root. Nothing may break or skip it."""

    def setUp(self):
        super().setUp()
        self.make("a.wav", b"abc", mtime=1_700_000_000)
        importer.import_folder(self.archive, self.src, now=NOW)
        self.list = write_list(self.root)

    def test_verify_finds_no_problem(self):
        report = verify.verify(self.archive)
        self.assertEqual((report.checked, report.problems), (1, []))
        code, out, err = self.run_cli("verify", "--archive", str(self.root))
        self.assertEqual(code, 0, out + err)

    def test_import_leaves_the_list_as_it_was(self):
        before = (self.list.read_bytes(), self.list.stat().st_mtime_ns)
        self.make("b.wav", b"hello", mtime=1_700_000_000)
        code, out, err = self.run_cli("import", str(self.src), "--archive", str(self.root))
        self.assertEqual(code, 0, out + err)
        self.assertEqual((self.list.read_bytes(), self.list.stat().st_mtime_ns), before)
        assert_no_word(self, out + err)

    def test_backup_excludes_only_staging_and_lock(self):
        argv = backup.backup_argv(self.root, "/srv/test-repo")
        excludes = [argv[i + 1] for i, a in enumerate(argv) if a == "--exclude"]
        self.assertEqual(excludes, [str(self.root / ".staging"), str(self.root / ".lock")])
        self.assertEqual(argv[-1], str(self.root))  # the whole root, so the Name list is in the Snapshot


class RestoreTestNameListTests(ArchiveTestCase):
    def setUp(self):
        super().setUp()
        import tempfile
        self.pw = self.tmp / "config" / "restic-password"
        self.pw.parent.mkdir()
        self.pw.write_text("synthetic-test-password")
        self.pw.chmod(0o600)
        self.tempparent = self.tmp / "t"
        self.tempparent.mkdir()
        patcher = mock.patch.object(tempfile, "tempdir", str(self.tempparent))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.make("a.wav", b"abc", mtime=1_700_000_000)
        importer.import_folder(self.archive, self.src, now=NOW)
        self.snap = self.tmp / "snap"

    def take_snapshot(self):
        shutil.copytree(self.root, self.snap, ignore=shutil.ignore_patterns(".staging", ".lock"))

    def run_rt(self):
        runner = FakeRestic(self.snap, snapshots=backup.RunResult(0, snapshots_json(str(self.root)), ""))
        with mock.patch.object(backup, "default_runner", lambda: runner):
            return self.run_cli("restore-test", "--archive", str(self.root), "--repo", "/srv/test-repo",
                                "--password-file", str(self.pw))

    def check(self, expected_line, warning=False):
        code, out, err = self.run_rt()
        self.assertEqual(code, 0, out + err)  # no Name list state fails the restore-test
        self.assertIn("restore-test ok", out)
        self.assertIn(expected_line, out)
        self.assertEqual(warning, "warning: Name list" in out)
        assert_no_word(self, out + err)
        self.assertEqual(list(self.tempparent.iterdir()), [], "restore folder left behind")

    def test_unchanged(self):
        write_list(self.root)
        self.take_snapshot()
        self.check("Name list: unchanged since the Snapshot")

    def test_changed_by_one_byte(self):
        write_list(self.root)
        self.take_snapshot()
        write_list(self.root, LIST_TEXT.replace("cat", "cot"))  # same length, other bytes
        self.check("Name list: changed since the Snapshot (run backup)")

    def test_added_since_the_snapshot(self):
        self.take_snapshot()
        write_list(self.root)
        self.check("Name list: added since the Snapshot (run backup)")

    def test_missing_from_the_archive_root_is_a_warning(self):
        write_list(self.root)
        self.take_snapshot()
        (self.root / names.FILE).unlink()
        self.check(f"warning: Name list: in the Snapshot, but {names.FILE} is missing", warning=True)

    def test_none(self):
        self.take_snapshot()
        self.check("Name list: none in the Snapshot or the Archive root")

    def test_restored_list_does_not_break_the_hash_and_verify_check(self):
        write_list(self.root)
        self.take_snapshot()
        report = restore_test.RestoreReport()
        restore_test.check_restored(self.snap, report)
        self.assertEqual((report.originals, report.records), (1, 1))
