"""benchmark (ADR 0004, s2g) with a fake WhisperModel. No model, no GPU, no network, no real recording."""

from __future__ import annotations

import os
import stat
import types
from unittest import mock

from voice_archive import asr_faster_whisper as fw
from pathlib import Path

from voice_archive import asr, benchmark, correct, importer, records, transcribe
from voice_archive.archive import ArchiveError

from .base import ArchiveTestCase, make_model_folder
from .test_asr_faster_whisper import RANKING, Seg, fake_model, patch_language_codes, window_model
from .test_transcribe import HELLO, LATE, MARKER, WORLD

INFO = types.SimpleNamespace(duration=10.0, duration_after_vad=6.5)


class BenchmarkBase(ArchiveTestCase):
    def setUp(self):
        super().setUp()
        patch_language_codes(self)
        self.make("a.mp3", b"hello")
        self.make("b.mp3", b"world")
        importer.import_folder(self.archive, self.src, now=LATE)
        self.models = self.tmp / "models"
        for name in ("large-v3", "large-v3-turbo"):
            make_model_folder(self.models / name, name.encode())
        self.state.mkdir(parents=True, exist_ok=True)
        (self.state / "asr.toml").write_text(f'model_dir = "{self.models}"\n', encoding="utf-8")
        self.lines: list[str] = []

    def configs(self, *models, device="cpu"):
        return benchmark.configs_for(list(models or ("large-v3", "large-v3-turbo")), device)

    def run_bm(self, model, ids=(HELLO, WORLD), vads=(True, False), **kw):
        return benchmark.run_benchmark(self.archive, list(ids), kw.pop("configs", None) or self.configs(),
                                       list(vads), notice=self.lines.append, whisper_model=model,
                                       engine_version="1.2.1", **kw)


class RunTests(BenchmarkBase):
    def test_every_model_vad_and_clip_runs_once_per_model_load(self):
        model = fake_model(segments=[Seg(0.0, 1.0, f"Hei {MARKER}", -0.2, 0.1)], info=INFO)
        self.run_bm(model)
        self.assertEqual([c[0] for c in model.calls],
                         [str(self.models / "large-v3"), str(self.models / "large-v3-turbo")])
        real = [r for r in model.runs if isinstance(r[1], str)]
        self.assertEqual(len(real), 2 * 2 * 2)
        self.assertEqual([r[2]["vad_filter"] for r in real], [True, True, False, False] * 2)

    def test_records_and_change_log_untouched(self):
        before = self.snapshot(self.root)
        self.run_bm(fake_model(segments=[Seg(0.0, 1.0, "x", None, None)], info=INFO))
        self.assertEqual(self.snapshot(self.root), before)

    def test_no_text_in_notices(self):
        self.run_bm(fake_model(segments=[Seg(0.0, 1.0, f"Hei {MARKER}", -0.2, 0.1)], info=INFO))
        self.assertTrue(self.lines)
        self.assertNotIn(MARKER, "\n".join(self.lines))

    def test_report_shows_language_setting_and_engine_language(self):
        info = types.SimpleNamespace(duration=10.0, duration_after_vad=6.5, language="cs", language_probability=0.9)
        configs = self.configs("large-v3")
        setups = benchmark.parse_setups("fi,auto", "off,on", configs[0])
        self.assertEqual([s.label for s in setups], ["fi", "fi+multi", "auto", "auto+multi"])
        model = fake_model(segments=[Seg(0.0, 1.0, "x", None, None)], info=info)
        path = self.run_bm(model, configs=configs, vads=(True,), setups=setups)
        text = path.read_text(encoding="utf-8")
        self.assertIn("language setups: fi, fi+multi, auto, auto+multi", text)
        self.assertIn("### large-v3, setup auto+multi, VAD on, engine language cs (0.90)", text)
        real = [r[2] for r in model.runs if isinstance(r[1], str)]
        self.assertEqual([(k["language"], k["multilingual"]) for k in real],
                         [("fi", False)] * 2 + [("fi", True)] * 2 + [(None, False)] * 2 + [(None, True)] * 2)  # 2 clips each

    def test_report_shows_each_language_decision_and_the_limit(self):
        configs = benchmark.configs_for(["large-v3"], "cpu", languages=["fi", "cs"])
        setups = benchmark.parse_setups("auto", "on", configs[0])
        path = self.run_bm(window_model(RANKING, (0.0, 31.5)), configs=configs, vads=(False,), ids=(HELLO,),
                           setups=setups)
        text = path.read_text(encoding="utf-8")
        self.assertIn("detection limited to fi, cs", text)
        self.assertIn("- window from `0:00.0`: used cs; most likely sk 0.50, cs 0.30, fi 0.20", text)
        self.assertIn("- window from `0:31.5`: used cs;", text)

    def test_condition_on_previous_text_off_reaches_the_engine_and_the_report(self):
        configs = benchmark.configs_for(["large-v3"], "cpu", condition_on_previous_text=False)
        model = fake_model(segments=[Seg(0.0, 1.0, "x", None, None)], info=INFO)
        path = self.run_bm(model, configs=configs, vads=(True,), ids=(HELLO,))
        real = [r[2] for r in model.runs if isinstance(r[1], str)]
        self.assertEqual([k["condition_on_previous_text"] for k in real], [False])
        self.assertIn("condition on previous text: off", path.read_text(encoding="utf-8"))

    def test_condition_on_previous_text_defaults_to_on_in_the_report(self):
        model = fake_model(segments=[Seg(0.0, 1.0, "x", None, None)], info=INFO)
        path = self.run_bm(model, configs=self.configs("large-v3"), vads=(True,), ids=(HELLO,))
        real = [r[2] for r in model.runs if isinstance(r[1], str)]
        self.assertEqual([k["condition_on_previous_text"] for k in real], [True])
        self.assertIn("condition on previous text: on", path.read_text(encoding="utf-8"))

    def test_bad_multilingual_value_is_an_error(self):
        with self.assertRaises(ArchiveError):
            benchmark.parse_setups(None, "maybe", self.configs("large-v3")[0])

    def test_unknown_language_code_stops_before_any_load(self):
        model = fake_model(segments=[Seg(0.0, 1.0, "x", None, None)], info=INFO)
        codes = frozenset({"fi", "cs"})
        setups = [benchmark.Setup("fin", False)]
        with self.assertRaisesRegex(ArchiveError, "'fin'"):
            self.run_bm(model, setups=setups, language_codes=codes)
        self.assertEqual(model.calls, [])
        self.assertFalse((self.state / "benchmarks").exists())
        for limit, word in ((["fi", "cz"], "'cz'"), (["auto", "fi"], "'auto'")):
            with self.subTest(limit=limit):
                bad_limit = benchmark.configs_for(["large-v3"], "cpu", limit)
                with self.assertRaisesRegex(ArchiveError, word):
                    self.run_bm(model, configs=bad_limit, language_codes=codes)
                self.assertEqual(model.calls, [])
        self.run_bm(model, setups=[benchmark.Setup("auto", False)], language_codes=codes, vads=(True,),
                    ids=(HELLO,))  # auto is fine as a language

    def test_report_has_text_timings_and_post_vad_duration(self):
        path = self.run_bm(fake_model(segments=[Seg(61.5, 63.0, f" Hei {MARKER} ", -0.2, 0.1)], info=INFO))
        text = path.read_text(encoding="utf-8")
        self.assertIn(f"`1:01.5-1:03.0` Hei {MARKER}", text)
        self.assertIn("### large-v3, setup fi, VAD off", text)
        self.assertIn("| 10.0 | 6.5 |", text)  # audio s and after-VAD s from the engine
        self.assertIn("Private", text)
        self.assertIn("1.2.1", text)

    def test_report_mode_600_in_folder_700(self):
        old = os.umask(0o022)
        self.addCleanup(os.umask, old)
        path = self.run_bm(fake_model(info=INFO))
        self.assertEqual(path.parent, self.state / "benchmarks")
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(path.parent.stat().st_mode), 0o700)

    def test_existing_open_folder_is_tightened(self):
        folder = self.state / "benchmarks"
        folder.mkdir(parents=True)
        os.chmod(folder, 0o755)
        self.run_bm(fake_model(info=INFO))
        self.assertEqual(stat.S_IMODE(folder.stat().st_mode), 0o700)

    def test_second_run_never_overwrites_the_first(self):
        model = fake_model(info=INFO)
        with mock.patch.object(benchmark, "datetime") as dt:
            dt.now.return_value.strftime.return_value = "20261104-120000"
            dt.now.return_value.astimezone.return_value.isoformat.return_value = "2026-11-04T12:00:00+02:00"
            first = self.run_bm(model)
            first_text = first.read_bytes()
            second = self.run_bm(model)
        self.assertNotEqual(first, second)
        self.assertEqual(first.read_bytes(), first_text)

    def test_missing_model_stops_before_any_load_or_asr(self):
        (self.models / "large-v3" / "model.bin").unlink()
        model = fake_model(info=INFO)
        with self.assertRaises(ArchiveError) as ctx:
            self.run_bm(model)
        self.assertIn("Systran/faster-whisper-large-v3", str(ctx.exception))
        self.assertEqual(model.calls, [])
        self.assertFalse((self.state / "benchmarks").exists())

    def test_a_model_folder_without_tokenizer_or_preprocessor_stops_before_any_load(self):
        """F3: the engine would ask the Hub for a tokenizer; the pre-check stops it first."""
        for name in ("tokenizer.json", "preprocessor_config.json"):
            with self.subTest(missing=name):
                (self.models / "large-v3" / name).unlink()
                model = fake_model(info=INFO)
                with self.assertRaises(ArchiveError) as ctx:
                    self.run_bm(model)
                self.assertIn("Systran/faster-whisper-large-v3", str(ctx.exception))
                self.assertEqual(model.calls, [])
                (self.models / "large-v3" / name).write_text("{}", encoding="utf-8")

    def test_hash_mismatch_stops_before_any_asr(self):
        record = records.load_record(records.find_record_path(self.archive, HELLO))
        (self.root / record["audio"]["relative_path"]).write_bytes(b"jello")
        model = fake_model(info=INFO)
        with self.assertRaises(ArchiveError) as ctx:
            self.run_bm(model)
        self.assertIn("hash", str(ctx.exception))
        self.assertEqual(model.calls, [])

    def test_unknown_record_stops(self):
        with self.assertRaises(ArchiveError):
            self.run_bm(fake_model(info=INFO), ids=("rec-nope",))

    def test_cpu_fallback_shows_in_summary(self):
        path = self.run_bm(fake_model(fail_load=("cuda",), info=INFO), configs=self.configs(device="auto"))
        text = path.read_text(encoding="utf-8")
        self.assertIn("| large-v3 | fi | on | cpu |", text)
        self.assertTrue(any("CUDA not usable" in line for line in self.lines))

    def test_run_error_is_reported_and_others_continue(self):
        path = self.run_bm(fake_model(segments=[Seg(0, 1, "a", None, None)], fail_after=0, info=INFO))
        text = path.read_text(encoding="utf-8")
        self.assertIn("error: RuntimeError", text)
        self.assertEqual(sum("error" in line for line in self.lines if "VAD" in line), 8)

    def test_unknown_duration_stays_unknown(self):
        path = self.run_bm(fake_model(info=None), ids=(HELLO,), vads=(True,), configs=self.configs("large-v3"))
        self.assertIn("| - | - |", path.read_text(encoding="utf-8"))

    def test_interrupt_writes_partial_report_and_propagates(self):
        model = fake_model(info=INFO)
        orig = model.transcribe
        count = {"n": 0}

        def interrupting(self_, audio, **kwargs):
            if isinstance(audio, str):
                count["n"] += 1
                if count["n"] == 2:
                    raise KeyboardInterrupt
            return orig(self_, audio, **kwargs)

        model.transcribe = interrupting
        with self.assertRaises(KeyboardInterrupt):
            self.run_bm(model)
        reports = list((self.state / "benchmarks").iterdir())
        self.assertEqual(len(reports), 1)
        self.assertIn("INTERRUPTED", reports[0].read_text(encoding="utf-8"))


REF_ONLY = "Virtasaari"  # only in a Correction; no run writes it, so it must never reach stdout or the report


def text_model(texts, fail=()):
    """A fake WhisperModel whose text depends on the model folder and the Original: texts[(model, file name)]."""
    model = fake_model(info=INFO)
    init, run = model.__init__, model.transcribe

    def new_init(self_, path, **kwargs):
        init(self_, path, **kwargs)
        self_.name = Path(path).name

    def new_transcribe(self_, audio, **kwargs):
        segments, info = run(self_, audio, **kwargs)
        if not isinstance(audio, str):  # warm-up
            return segments, info
        key = (self_.name, Path(audio).name)
        if key in fail:
            raise RuntimeError("decode error")
        return iter([Seg(0.0, 1.0, texts[key], -0.2, 0.1)]), info

    model.__init__, model.transcribe = new_init, new_transcribe
    return model


class WerTests(BenchmarkBase):
    def setUp(self):
        super().setUp()
        self.files = {c.record_id: c.path.name for c in benchmark.prepare_clips(self.archive, [HELLO, WORLD])}

    def transcribe_and_correct(self, rec_id, *texts):
        backend = asr.DummyBackend(default=[asr.Segment(0.0, 1.0, "kone teksti", None, None)], model="large-v3-turbo")
        transcribe.transcribe_records(self.archive, backend, [rec_id], False, notice=lambda line: None,
                                      lock_wait=0, sleep=lambda s: None)
        ids = []
        for text in texts:
            based_on, shown = correct.prepare(self.archive, rec_id)
            ids.append(correct.add_correction(self.archive, rec_id, based_on, shown, text, notice=lambda m: None).correction_id)
        return ids

    def texts(self, hello_v3, hello_turbo, world_v3="hei maailma", world_turbo="hei maailma"):
        return {("large-v3", self.files[HELLO]): hello_v3, ("large-v3-turbo", self.files[HELLO]): hello_turbo,
                ("large-v3", self.files[WORLD]): world_v3, ("large-v3-turbo", self.files[WORLD]): world_turbo}

    def line(self, rec_id, model, vad="on"):
        (found,) = [x for x in self.lines if x.startswith(f"{rec_id}  {model}  VAD {vad}")]
        return found

    def test_wer_uses_the_newest_correction_and_never_prints_it(self):
        # The older Correction equals the large-v3 text: if it were the reference, large-v3 would score 0.
        _, newest = self.transcribe_and_correct(HELLO, "yksi kaksi kolme neljä", f"Yksi, kaksi kolme neljä {REF_ONLY}.")
        path = self.run_bm(text_model(self.texts("yksi kaksi kolme neljä", "Yksi, kaksi kolme neljä viisi")))
        # large-v3: "Yksi," wrong (strict only) and the fifth word missing; turbo: the fifth word wrong
        self.assertIn("WER 40.0% (2/5)  norm 20.0% (1/5)", self.line(HELLO, "large-v3"))
        self.assertIn("WER 20.0% (1/5)  norm 20.0% (1/5)", self.line(HELLO, "large-v3-turbo", "off"))
        self.assertNotIn("WER", self.line(WORLD, "large-v3"))
        self.assertIn("total large-v3  setup fi  VAD on  WER 40.0% (2/5)  norm 20.0% (1/5)  over 1 of 2 clip(s)",
                      self.lines)
        self.assertIn("total large-v3-turbo  setup fi  VAD off  WER 20.0% (1/5)  norm 20.0% (1/5)  over 1 of 2 clip(s)",
                      self.lines)
        report = path.read_text(encoding="utf-8")
        created = records.load_record(records.find_record_path(self.archive, HELLO))["corrections"][-1]["created_at"][:10]
        self.assertRegex(created, r"^\d{4}-\d{2}-\d{2}$")
        self.assertIn(f"WER reference: Correction {newest} of {created}; its chain starts from a large-v3-turbo "
                      "Transcription.", report)
        self.assertIn("No Correction: no WER.", report)
        self.assertIn("| 40.0% (2/5) | 20.0% (1/5) |", report)  # per clip and in the summary
        self.assertIn("over 1 of 2 clip(s)", report)
        self.assertIn("favours that model", report)
        self.assertNotIn(REF_ONLY, report)
        self.assertNotIn(REF_ONLY, "\n".join(self.lines))

    def test_every_table_row_has_the_header_column_count(self):
        self.transcribe_and_correct(HELLO, "yksi kaksi")
        model = text_model(self.texts("yksi kaksi", "yksi"), fail={("large-v3", self.files[WORLD])})
        report = self.run_bm(model).read_text(encoding="utf-8")
        tables, current = [], []
        for row in report.splitlines() + [""]:
            if row.startswith("|"):
                current.append(row.count("|"))
            elif current:
                tables.append(current)
                current = []
        self.assertEqual(len(tables), 4)  # models, summary, two clips
        for counts in tables:
            self.assertEqual(set(counts), {counts[0]}, counts)
        self.assertIn("error: RuntimeError", report)

    def test_words_in_parentheses_count_and_the_parentheses_do_not(self):
        self.transcribe_and_correct(HELLO, "anna se (istu nyt) tänne")
        self.run_bm(text_model(self.texts("anna se istu nyt tänne", "anna se tänne")), vads=(True,))
        self.assertIn("WER 0.0% (0/5)", self.line(HELLO, "large-v3"))
        self.assertIn("WER 40.0% (2/5)", self.line(HELLO, "large-v3-turbo"))

    def test_totals_use_only_clips_with_a_good_run_in_every_group(self):
        self.transcribe_and_correct(HELLO, "yksi kaksi")
        self.transcribe_and_correct(WORLD, "kolme neljä viisi")
        # turbo is wrong on WORLD; large-v3 fails there, so WORLD leaves every total
        model = text_model(self.texts("yksi kaksi", "yksi kuusi", "x", "seitsemän kahdeksan yhdeksän"),
                           fail={("large-v3", self.files[WORLD])})
        self.run_bm(model, vads=(True,))
        self.assertIn("total large-v3-turbo  setup fi  VAD on  WER 50.0% (1/2)  norm 50.0% (1/2)  over 1 of 2 clip(s)",
                      self.lines)
        self.assertIn("WER 100.0% (3/3)", self.line(WORLD, "large-v3-turbo"))

    def test_totals_weigh_each_clip_by_its_words(self):
        self.transcribe_and_correct(HELLO, "yksi")
        self.transcribe_and_correct(WORLD, "a b c d e f g h i")
        self.run_bm(text_model(self.texts("kaksi", "kaksi", "a b c d e f g h x", "a b c d e f g h x")), vads=(True,))
        self.assertIn("total large-v3  setup fi  VAD on  WER 20.0% (2/10)  norm 20.0% (2/10)  over 2 of 2 clip(s)",
                      self.lines)

    def test_a_model_that_did_not_load_leaves_the_totals_of_the_other(self):
        self.transcribe_and_correct(HELLO, "yksi kaksi")
        configs = self.configs()
        model = text_model(self.texts("yksi kaksi", "yksi kuusi"))
        init = model.__init__

        def failing_init(self_, path, **kwargs):
            init(self_, path, **kwargs)
            if Path(path).name == "large-v3":
                raise RuntimeError("cannot load")

        model.__init__ = failing_init
        self.run_bm(model, configs=configs, vads=(True,))
        self.assertIn("total large-v3-turbo  setup fi  VAD on  WER 50.0% (1/2)  norm 50.0% (1/2)  over 1 of 2 clip(s)",
                      self.lines)
        self.assertFalse(any(x.startswith("total large-v3  ") for x in self.lines))

    def test_no_correction_anywhere_says_so(self):
        self.run_bm(fake_model(segments=[Seg(0.0, 1.0, "x", None, None)], info=INFO), vads=(True,))
        self.assertIn("WER: no Record has a Correction", self.lines)
        self.assertFalse(any("WER " in x for x in self.lines if "VAD" in x))


class ParseTests(BenchmarkBase):
    def test_vad_values(self):
        self.assertEqual(benchmark.parse_vads("on,off"), [True, False])
        self.assertEqual(benchmark.parse_vads("off"), [False])
        with self.assertRaises(ArchiveError):
            benchmark.parse_vads("yes")

    def test_model_path_refused(self):
        with self.assertRaises(ArchiveError):
            benchmark.configs_for(["../x"], None)

    def test_download_hint_per_model(self):
        self.assertIn("Systran/faster-whisper-large-v3 ", fw.download_hint("large-v3", self.tmp))
        self.assertIn("mobiuslabsgmbh/faster-whisper-large-v3-turbo", fw.download_hint("large-v3-turbo", self.tmp))
        self.assertNotIn("turbo", fw.download_hint("other", self.tmp))


class CliTests(BenchmarkBase):
    def test_cli_prints_no_text_and_writes_report(self):
        model = fake_model(segments=[Seg(0.0, 1.0, f"Hei {MARKER}", -0.1, 0.1)], info=INFO)
        before = self.snapshot(self.root)
        with mock.patch.object(fw, "_import_whisper_model", return_value=(model, "1.2.1")):
            code, out, err = self.run_cli("benchmark", "--archive", str(self.root), HELLO, "--device", "cpu")
        self.assertEqual(code, 0, err)
        self.assertNotIn(MARKER, out + err)
        self.assertIn("report:", out)
        self.assertIn("large-v3 on cpu/int8", out)
        self.assertEqual(self.snapshot(self.root), before)
        (report,) = (self.state / "benchmarks").iterdir()
        self.assertIn(MARKER, report.read_text(encoding="utf-8"))

    def test_cli_flag_switches_condition_on_previous_text_off(self):
        model = fake_model(segments=[Seg(0.0, 1.0, "x", -0.1, 0.1)], info=INFO)
        with mock.patch.object(fw, "_import_whisper_model", return_value=(model, "1.2.1")):
            code, _out, err = self.run_cli("benchmark", "--archive", str(self.root), HELLO, "--device", "cpu",
                                           "--models", "large-v3", "--vad", "on", "--no-condition-on-previous-text")
        self.assertEqual(code, 0, err)
        real = [r[2] for r in model.runs if isinstance(r[1], str)]
        self.assertEqual([k["condition_on_previous_text"] for k in real], [False])

    def test_cli_bad_vad(self):
        code, _out, err = self.run_cli("benchmark", "--archive", str(self.root), HELLO, "--vad", "maybe")
        self.assertEqual(code, 2)
        self.assertIn("--vad", err)
