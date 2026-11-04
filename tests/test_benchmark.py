"""benchmark (ADR 0004, s2g) with a fake WhisperModel. No model, no GPU, no network, no real recording."""

from __future__ import annotations

import os
import stat
import types
from unittest import mock

from voice_archive import asr_faster_whisper as fw
from voice_archive import benchmark, importer, records
from voice_archive.archive import ArchiveError

from .base import ArchiveTestCase
from .test_asr_faster_whisper import Seg, fake_model
from .test_transcribe import HELLO, LATE, MARKER, WORLD

INFO = types.SimpleNamespace(duration=10.0, duration_after_vad=6.5)


class BenchmarkBase(ArchiveTestCase):
    def setUp(self):
        super().setUp()
        self.make("a.mp3", b"hello")
        self.make("b.mp3", b"world")
        importer.import_folder(self.archive, self.src, now=LATE)
        self.models = self.tmp / "models"
        for name in ("large-v3", "large-v3-turbo"):
            (self.models / name).mkdir(parents=True)
            (self.models / name / "model.bin").write_bytes(name.encode())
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
        configs = benchmark.configs_for(["large-v3"], "cpu", language="auto", multilingual=True)
        path = self.run_bm(fake_model(segments=[Seg(0.0, 1.0, "x", None, None)], info=info), configs=configs)
        text = path.read_text(encoding="utf-8")
        self.assertIn("language auto, multilingual on", text)
        self.assertIn("### large-v3, VAD on, engine language cs (0.90)", text)

    def test_report_has_text_timings_and_post_vad_duration(self):
        path = self.run_bm(fake_model(segments=[Seg(61.5, 63.0, f" Hei {MARKER} ", -0.2, 0.1)], info=INFO))
        text = path.read_text(encoding="utf-8")
        self.assertIn(f"`1:01.5-1:03.0` Hei {MARKER}", text)
        self.assertIn("### large-v3, VAD off", text)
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
        self.assertIn("| large-v3 | on | cpu |", text)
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

    def test_cli_bad_vad(self):
        code, _out, err = self.run_cli("benchmark", "--archive", str(self.root), HELLO, "--vad", "maybe")
        self.assertEqual(code, 2)
        self.assertIn("--vad", err)
