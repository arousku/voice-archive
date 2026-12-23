"""faster-whisper backend and asr.toml with a fake WhisperModel. No model, no GPU, no network."""

from __future__ import annotations

import importlib.util
import json
import os
import sys
import types
import unittest
from unittest import mock

from voice_archive import asr_faster_whisper as fw
from voice_archive import importer, records, transcribe
from voice_archive.archive import ArchiveError

from .base import SHA_HELLO, ArchiveTestCase, make_model_folder
from .test_transcribe import HELLO, LATE, MARKER


CODES = frozenset({"fi", "cs", "sk", "en"})  # a stand-in for faster-whisper's list of Whisper codes


def patch_language_codes(case) -> None:
    """Fake-model tests must not import the real faster-whisper (the core install has none)."""
    patcher = mock.patch.object(fw, "known_language_codes", return_value=CODES)
    patcher.start()
    case.addCleanup(patcher.stop)


class Seg:
    def __init__(self, start, end, text, avg_logprob, no_speech_prob):
        self.start, self.end, self.text = start, end, text
        self.avg_logprob, self.no_speech_prob = avg_logprob, no_speech_prob


def fake_model(fail_load=(), fail_warm_up=(), segments=(), fail_after=None, info=None):
    """A WhisperModel stand-in. `calls` records (path, kwargs); `runs` records (device, audio, kwargs)."""

    class FakeWhisperModel:
        calls: list = []
        runs: list = []

        def __init__(self, path, **kwargs):
            FakeWhisperModel.calls.append((path, kwargs))
            self.device = kwargs["device"]
            if self.device in fail_load:
                raise RuntimeError(f"CUDA failed with error {self.device}")

        def transcribe(self, audio, **kwargs):
            FakeWhisperModel.runs.append((self.device, audio, kwargs))
            warm_up = not isinstance(audio, str)
            if warm_up and self.device in fail_warm_up:
                raise RuntimeError("Library libcublas.so.12 is not found or cannot be loaded")

            def gen():
                for i, seg in enumerate([] if warm_up else segments):
                    if fail_after is not None and i == fail_after:
                        raise RuntimeError("decode error in the middle")
                    yield seg
            return gen(), (None if warm_up else info)

    return FakeWhisperModel


class BackendBase(ArchiveTestCase):
    def setUp(self):
        super().setUp()
        patch_language_codes(self)
        self.models = self.tmp / "models"
        make_model_folder(self.models / "large-v3-turbo")
        self.lines: list[str] = []

    def backend(self, fake, **config):
        config.setdefault("model_dir", self.models)
        return fw.FasterWhisperBackend(fw.AsrConfig(**config), notice=self.lines.append,
                                       whisper_model=fake, engine_version="9.9.9")


class BackendLoadTests(BackendBase):
    def test_passes_local_folder_and_local_files_only(self):
        model = fake_model()
        self.backend(model, device="cpu")
        (path, kwargs), = model.calls
        self.assertIs(kwargs["local_files_only"], True)
        self.assertEqual(path, str(self.models / "large-v3-turbo"))
        self.assertTrue(os.path.isdir(path))  # a folder path, never a hub name

    def test_model_sha256_of_model_bin(self):
        self.assertEqual(self.backend(fake_model(), device="cpu").model_sha256, SHA_HELLO)

    def test_missing_model_stops_before_load(self):
        model = fake_model()
        with self.assertRaises(ArchiveError) as ctx:
            self.backend(model, model="large-v3")
        self.assertIn("hf download", str(ctx.exception))
        self.assertIn(str(self.models / "large-v3"), str(ctx.exception))
        self.assertEqual(model.calls, [])

    def test_model_without_tokenizer_or_preprocessor_stops_before_load(self):
        """F3: a missing tokenizer.json makes faster-whisper ask the Hub (or use a cached other tokenizer)."""
        for name in ("tokenizer.json", "preprocessor_config.json"):
            with self.subTest(missing=name):
                (self.models / "large-v3-turbo" / name).unlink()
                model = fake_model()
                with self.assertRaises(ArchiveError) as ctx:
                    self.backend(model)
                self.assertIn(name, str(ctx.exception))
                self.assertIn("hf download", str(ctx.exception))
                self.assertEqual(model.calls, [])
                (self.models / "large-v3-turbo" / name).write_text("{}", encoding="utf-8")

    def test_default_model_dir_is_state_root(self):
        make_model_folder(self.state / "models" / "large-v3-turbo")
        model = fake_model()
        fw.FasterWhisperBackend(fw.AsrConfig(device="cpu"), whisper_model=model)
        self.assertEqual(model.calls[0][0], str(self.state / "models" / "large-v3-turbo"))

    def test_auto_uses_cuda_float16_after_warm_up(self):
        model = fake_model()
        b = self.backend(model)
        self.assertEqual((b.device, b.compute_type), ("cuda", "float16"))
        self.assertEqual(len(model.calls), 1)
        self.assertEqual([r[0] for r in model.runs], ["cuda"])  # one warm-up run
        self.assertNotIsInstance(model.runs[0][1], str)
        self.assertEqual(self.lines, [])

    def test_auto_falls_back_when_cuda_load_fails(self):
        model = fake_model(fail_load=("cuda",))
        b = self.backend(model)
        self.assertEqual((b.device, b.compute_type), ("cpu", "int8"))
        self.assertEqual(len(self.lines), 1)
        self.assertIn("warning: CUDA not usable", self.lines[0])
        self.assertIn("CPU int8", self.lines[0])

    def test_fallback_warning_names_explicit_compute_type(self):
        b = self.backend(fake_model(fail_load=("cuda",)), compute_type="float32")
        self.assertEqual((b.device, b.compute_type), ("cpu", "float32"))
        self.assertIn("CPU float32", self.lines[0])

    def test_auto_falls_back_when_cuda_warm_up_fails(self):
        model = fake_model(fail_warm_up=("cuda",))
        b = self.backend(model)
        self.assertEqual((b.device, b.compute_type), ("cpu", "int8"))
        self.assertEqual([c[1]["device"] for c in model.calls], ["cuda", "cpu"])
        self.assertIn("libcublas", self.lines[0])

    def test_explicit_cuda_never_falls_back(self):
        model = fake_model(fail_warm_up=("cuda",))
        with self.assertRaises(ArchiveError) as ctx:
            self.backend(model, device="cuda")
        self.assertIn("cuda/float16", str(ctx.exception))
        self.assertEqual([c[1]["device"] for c in model.calls], ["cuda"])

    def test_cpu_failure_is_an_error(self):
        with self.assertRaises(ArchiveError):
            self.backend(fake_model(fail_load=("cuda", "cpu")))

    def test_cpu_only_has_no_warm_up_and_keeps_compute_type(self):
        model = fake_model()
        b = self.backend(model, device="cpu", compute_type="float32")
        self.assertEqual((b.device, b.compute_type), ("cpu", "float32"))
        self.assertEqual(model.runs, [])

    def test_describes_engine_and_settings(self):
        b = self.backend(fake_model(), device="cpu", beam_size=3, vad_filter=False)
        self.assertEqual((b.engine, b.engine_version, b.model), ("faster-whisper", "9.9.9", "large-v3-turbo"))
        self.assertEqual(b.settings, {"language": "fi", "multilingual": False, "beam_size": 3, "vad_filter": False})


class BackendTranscribeTests(BackendBase):
    def setUp(self):
        super().setUp()
        self.make("a.mp3", b"hello")
        importer.import_folder(self.archive, self.src, now=LATE)

    def test_maps_segments_and_unknown_values(self):
        segs = [Seg(0.0, 1.0, f" Hei {MARKER}", -0.3, 0.02), Seg(1.0, 2.0, " x", None, float("nan"))]
        model = fake_model(segments=segs)
        b = self.backend(model, device="cpu", beam_size=2)
        out = b.transcribe(self.tmp / "a.mp3")
        self.assertEqual([(s.start, s.end, s.text, s.avg_logprob, s.no_speech_prob) for s in out],
                         [(0.0, 1.0, f" Hei {MARKER}", -0.3, 0.02), (1.0, 2.0, " x", None, None)])
        _, audio, kwargs = model.runs[-1]
        self.assertEqual(audio, str(self.tmp / "a.mp3"))
        self.assertEqual(kwargs, {"language": "fi", "multilingual": False, "beam_size": 2, "vad_filter": True,
                                  "condition_on_previous_text": True, "hotwords": None})

    def test_error_during_iteration_sets_failed(self):
        model = fake_model(segments=[Seg(0.0, 1.0, "a", -0.1, 0.1)] * 3, fail_after=1)
        out = transcribe.transcribe_records(self.archive, self.backend(model, device="cpu"), [HELLO], again=False,
                                            notice=self.lines.append, lock_wait=0)
        self.assertEqual(out[0].status, "failed")
        record = json.loads(records.find_record_path(self.archive, HELLO).read_text(encoding="utf-8"))
        self.assertEqual(record["processing"]["transcription"], "failed")
        self.assertEqual(record["transcriptions"], [])

    def test_runtime_provenance_preserves_an_older_entry_without_a_version(self):
        path = records.find_record_path(self.archive, HELLO)
        with mock.patch.dict(sys.modules, {"ctranslate2": types.SimpleNamespace(__version__="4.7.2")}):
            backend = self.backend(fake_model(), device="cpu")
        transcribe.transcribe_records(self.archive, backend, [HELLO], again=False, notice=self.lines.append)
        record = records.load_record(path)
        old = record["transcriptions"][0]
        self.assertEqual(old.pop("ctranslate2_version"), "4.7.2")
        self.assertEqual(old["engine_version"], "9.9.9")
        path.write_text(json.dumps(record), encoding="utf-8")
        self.assertEqual(records.load_record(path)["transcriptions"], [old])

        with mock.patch.dict(sys.modules, {"ctranslate2": types.SimpleNamespace(__version__="4.8.5")}):
            newer = self.backend(fake_model(), device="cpu")
        transcribe.transcribe_records(self.archive, newer, [HELLO], again=True, notice=self.lines.append)
        first, second = records.load_record(path)["transcriptions"]
        self.assertEqual(first, old)
        self.assertEqual(second["ctranslate2_version"], "4.8.5")
        self.assertEqual(second["settings"], first["settings"])

    def test_missing_runtime_version_is_explicit(self):
        for module in (None, types.SimpleNamespace(), types.SimpleNamespace(__version__=" ")):
            with self.subTest(module=module), mock.patch.dict(sys.modules, {"ctranslate2": module}):
                backend = self.backend(fake_model(), device="cpu")
                entry = transcribe._entry(backend, [], SHA_HELLO, 1)
                self.assertEqual(entry["ctranslate2_version"], "unknown")

    def test_entry_has_real_device_and_no_local_path(self):
        model = fake_model(fail_load=("cuda",), segments=[Seg(0.0, 1.0, "a", -0.1, 0.1)])
        out = transcribe.transcribe_records(self.archive, self.backend(model), [HELLO], again=False,
                                            notice=self.lines.append, lock_wait=0)
        self.assertEqual(out[0].status, "done")
        text = records.find_record_path(self.archive, HELLO).read_text(encoding="utf-8")
        entry = json.loads(text)["transcriptions"][0]
        self.assertEqual((entry["device"], entry["compute_type"]), ("cpu", "int8"))
        self.assertEqual(entry["model_sha256"], SHA_HELLO)
        self.assertNotIn(str(self.tmp), text)
        self.assertNotIn(str(self.models), text)


class ImportTests(ArchiveTestCase):
    def test_import_sets_hf_offline(self):
        seen = {}
        module = types.ModuleType("faster_whisper")
        module.__version__ = "1.2.1"

        class WhisperModel:
            pass
        module.WhisperModel = WhisperModel
        os.environ.pop("HF_HUB_OFFLINE", None)
        with mock.patch.dict(sys.modules, {"faster_whisper": module}):
            got = fw._import_whisper_model()
            seen["env"] = os.environ.get("HF_HUB_OFFLINE")
        self.assertEqual(got, (WhisperModel, "1.2.1"))
        self.assertEqual(seen["env"], "1")

    def test_missing_extra_is_a_clear_error(self):
        with mock.patch.dict(sys.modules, {"faster_whisper": None}):
            with self.assertRaises(ArchiveError) as ctx:
                fw._import_whisper_model()
        self.assertIn(".[asr]", str(ctx.exception))


class ConfigTests(ArchiveTestCase):
    def write(self, text: str):
        self.state.mkdir(parents=True, exist_ok=True)
        (self.state / "asr.toml").write_text(text, encoding="utf-8")

    def test_defaults_without_file(self):
        c = fw.load_config()
        self.assertEqual((c.model, c.device, c.compute_type, c.language, c.beam_size, c.vad_filter),
                         ("large-v3-turbo", "auto", "auto", "fi", 5, True))
        self.assertEqual(c.model_path(), self.state / "models" / "large-v3-turbo")

    def test_file_values(self):
        self.write(f'model = "large-v3"\nmodel_dir = "{self.tmp}/m"\ndevice = "cpu"\n'
                   'compute_type = "int8"\nbeam_size = 1\nvad_filter = false\n')
        c = fw.load_config()
        self.assertEqual((c.model, c.device, c.compute_type, c.beam_size, c.vad_filter),
                         ("large-v3", "cpu", "int8", 1, False))
        self.assertEqual(c.model_path(), self.tmp / "m" / "large-v3")

    def test_flags_override_file_and_none_keeps_file(self):
        self.write('model = "large-v3"\ndevice = "cpu"\n')
        c = fw.load_config({"model": "large-v3-turbo", "device": None})
        self.assertEqual((c.model, c.device), ("large-v3-turbo", "cpu"))

    def test_bad_values_are_errors(self):
        for text in ('modle = "x"\n', 'beam_size = "5"\n', "beam_size = true\n", "vad_filter = 1\n",
                     'device = "gpu"\n', 'model = "../x"\n', 'model_dir = "models"\n', "beam_size = 0\n",
                     'compute_type = ""\n', "model = \n"):
            with self.subTest(text=text):
                self.write(text)
                with self.assertRaises(ArchiveError):
                    fw.load_config()

    def test_bad_flag_is_an_error(self):
        with self.assertRaises(ArchiveError):
            fw.load_config({"model": "a/b"})


class LanguageTests(BackendBase):
    """ADR 0004 amendment (s2j): the language may be auto-detected, and detection may run per segment."""

    def run_with(self, **config):
        model = fake_model(segments=[Seg(0.0, 1.0, "x", -0.1, 0.1)],
                           info=types.SimpleNamespace(language="cs", language_probability=0.91, duration=3.0))
        backend = self.backend(model, device="cpu", **config)
        backend.transcribe(self.tmp / "a.mp3")
        return backend, model.runs[-1][2]

    def test_fixed_language_is_passed_through(self):
        _, kwargs = self.run_with(language="cs")
        self.assertEqual((kwargs["language"], kwargs["multilingual"]), ("cs", False))

    def test_auto_passes_none_and_the_entry_settings_say_auto(self):
        backend, kwargs = self.run_with(language="auto")
        self.assertIsNone(kwargs["language"])
        self.assertEqual(backend.settings["language"], "auto")
        self.assertEqual(backend.last_language, ("cs", 0.91))  # what the engine reports

    def test_multilingual_is_passed_and_recorded(self):
        backend, kwargs = self.run_with(language="auto", multilingual=True)
        self.assertIs(kwargs["multilingual"], True)
        self.assertIs(backend.settings["multilingual"], True)

    def test_file_and_flag_values(self):
        self.state.mkdir(parents=True, exist_ok=True)
        (self.state / "asr.toml").write_text('language = "auto"\nmultilingual = true\n', encoding="utf-8")
        c = fw.load_config()
        self.assertEqual((c.language, c.multilingual), ("auto", True))
        c = fw.load_config({"language": "cs", "multilingual": None})
        self.assertEqual((c.language, c.multilingual), ("cs", True))

    def test_multilingual_must_be_a_boolean(self):
        self.state.mkdir(parents=True, exist_ok=True)
        (self.state / "asr.toml").write_text('multilingual = "yes"\n', encoding="utf-8")
        with self.assertRaises(ArchiveError):
            fw.load_config()


class ConditionOnPreviousTextTests(BackendBase):
    """s2l: faster-whisper may loop on repeated text; the owner can switch the previous-text prompt off."""

    def run_with(self, **config):
        model = fake_model(segments=[Seg(0.0, 1.0, "x", -0.1, 0.1)], info=types.SimpleNamespace(duration=3.0))
        backend = self.backend(model, device="cpu", **config)
        backend.transcribe(self.tmp / "a.mp3")
        return backend, model.runs[-1][2]

    def test_default_is_on_and_settings_stay_as_before(self):
        backend, kwargs = self.run_with()
        self.assertIs(kwargs["condition_on_previous_text"], True)
        self.assertNotIn("condition_on_previous_text", backend.settings)

    def test_off_is_passed_and_recorded(self):
        backend, kwargs = self.run_with(condition_on_previous_text=False)
        self.assertIs(kwargs["condition_on_previous_text"], False)
        self.assertIs(backend.settings["condition_on_previous_text"], False)

    def test_file_and_flag_values(self):
        self.state.mkdir(parents=True, exist_ok=True)
        (self.state / "asr.toml").write_text("condition_on_previous_text = false\n", encoding="utf-8")
        self.assertIs(fw.load_config().condition_on_previous_text, False)
        self.assertIs(fw.load_config({"condition_on_previous_text": True}).condition_on_previous_text, True)
        self.assertIs(fw.load_config({"condition_on_previous_text": None}).condition_on_previous_text, False)

    def test_must_be_a_boolean(self):
        self.state.mkdir(parents=True, exist_ok=True)
        (self.state / "asr.toml").write_text('condition_on_previous_text = "no"\n', encoding="utf-8")
        with self.assertRaises(ArchiveError):
            fw.load_config()


def window_model(rows, window_starts=(0.0,)):
    """A WhisperModel stand-in with a `.model` like ctranslate2's. `rows`: the language ranking it returns."""

    class Inner:
        def detect_language(self, features):
            return [list(rows)]

        def generate(self):
            return "passed through"

    class FakeWhisperModel:
        runs: list = []

        def __init__(self, path, **kwargs):
            self.model = Inner()

        def transcribe(self, audio, **kwargs):
            FakeWhisperModel.runs.append(kwargs)
            warm_up = not isinstance(audio, str)

            def gen():
                # faster-whisper 1.2.1: transcribe() detects once before decoding when language is None;
                # generate_segments detects at every window, the first one too, when multilingual is on.
                if not warm_up and kwargs["language"] is None:
                    self.model.detect_language(None)
                for i, start in enumerate([] if warm_up else window_starts):
                    if kwargs["multilingual"]:
                        self.model.detect_language(None)
                    yield Seg(start, start + 1.0, f"w{i}", -0.1, 0.1)
            return gen(), None

    return FakeWhisperModel


RANKING = [("<|sk|>", 0.5), ("<|cs|>", 0.3), ("<|fi|>", 0.2)]


class TraceTests(BackendBase):
    """The detection proxy (s2k): it logs each language decision and can limit the choice."""

    def run_trace(self, languages=(), window_starts=(0.0,), trace=True, **config):
        model = window_model(RANKING, window_starts)
        backend = fw.FasterWhisperBackend(
            fw.AsrConfig(model_dir=self.models, device="cpu", languages=languages, **config),
            notice=self.lines.append, whisper_model=model, engine_version="9.9.9", trace=trace)
        backend.transcribe(self.tmp / "a.mp3")
        return backend

    def test_without_limit_the_top_language_is_used_and_the_trace_names_the_top_three(self):
        b = self.run_trace(language="auto")
        (w,) = b.last_trace
        self.assertEqual(w["used"], "sk")
        self.assertEqual([c for c, _ in w["top"]], ["sk", "cs", "fi"])
        self.assertEqual(w["start"], 0.0)

    def test_limit_chooses_among_the_allowed_languages_only(self):
        b = self.run_trace(languages=("fi", "cs"), language="auto")
        (w,) = b.last_trace
        self.assertEqual(w["used"], "cs")  # sk is more likely overall, but not allowed
        self.assertEqual(w["top"][0][0], "sk")  # the trace still shows what the engine saw
        self.assertEqual(b.settings["languages"], ["fi", "cs"])

    def test_multilingual_logs_a_clip_decision_and_one_decision_per_window_with_its_start(self):
        b = self.run_trace(language="auto", multilingual=True, window_starts=(0.0, 31.5, 62.0))
        # faster-whisper detects once before decoding (no window yet: start None), then at every window
        self.assertEqual([w["start"] for w in b.last_trace], [None, 0.0, 31.5, 62.0])

    def test_fixed_language_makes_no_decision(self):
        self.assertEqual(self.run_trace(language="fi").last_trace, [])

    def test_no_proxy_without_limit_or_trace(self):
        b = self.run_trace(trace=False, language="auto")
        self.assertIsNone(b._proxy)
        self.assertEqual(b.last_trace, [])
        self.assertNotIn("languages", b.settings)

    def test_trace_is_cleared_between_calls(self):
        b = self.run_trace(language="auto")
        b.transcribe(self.tmp / "b.mp3")
        self.assertEqual(len(b.last_trace), 1)

    def test_languages_setting_is_checked(self):
        for text in ('languages = []\n', 'languages = "fi"\n', 'languages = ["FI"]\n', 'languages = [1]\n'):
            with self.subTest(text=text):
                self.state.mkdir(parents=True, exist_ok=True)
                (self.state / "asr.toml").write_text(text, encoding="utf-8")
                with self.assertRaises(ArchiveError):
                    fw.load_config()
        (self.state / "asr.toml").write_text('languages = ["fi", "cs"]\n', encoding="utf-8")
        self.assertEqual(fw.load_config().languages, ("fi", "cs"))


class LanguageCodeTests(BackendBase):
    """F1 (M2 end review): a language code the engine does not know is an error before any model loads."""

    def load(self, **config):
        model = fake_model()
        try:
            fw.FasterWhisperBackend(fw.AsrConfig(model_dir=self.models, device="cpu", **config),
                                    notice=self.lines.append, whisper_model=model, engine_version="9.9.9",
                                    language_codes=CODES)
        finally:
            self.loads = len(model.calls)

    def test_a_typo_in_languages_is_refused_before_the_model_loads(self):
        for languages in (("fi", "cz"), ("fin", "ces"), ("FI",), ("auto", "fi"), ("auto",)):
            with self.subTest(languages=languages):
                with self.assertRaisesRegex(ArchiveError, "unknown language code"):
                    self.load(language="auto", languages=languages)
                self.assertEqual(self.loads, 0)

    def test_a_typo_in_language_is_refused_before_the_model_loads_not_as_a_cuda_warning(self):
        with self.assertRaisesRegex(ArchiveError, "'fin'"):
            self.load(language="fin")
        self.assertEqual(self.loads, 0)
        self.assertEqual(self.lines, [])  # no "CUDA not usable" notice

    def test_known_codes_and_auto_load(self):
        self.load(language="auto", languages=("fi", "cs"))
        self.assertEqual(self.loads, 1)
        self.load(language="cs")

    @unittest.skipIf(importlib.util.find_spec("faster_whisper") is None, "faster-whisper not installed")
    def test_the_real_list_knows_finnish_and_czech_but_not_the_typos(self):
        known = fw.known_language_codes()
        self.assertTrue({"fi", "cs", "sk", "en"} <= known)
        self.assertFalse({"cz", "fin", "ces", "auto"} & known)

    def test_the_proxy_never_falls_back_to_any_language(self):
        proxy = fw._DetectionProxy(window_model(RANKING)(None).model, ("de",))  # "de" is not in the ranking
        with self.assertRaisesRegex(RuntimeError, "no allowed language"):
            proxy.detect_language(None)

    def test_cli_refuses_a_typo_and_loads_nothing(self):
        self.make("a.mp3", b"hello")
        importer.import_folder(self.archive, self.src, now=LATE)
        self.state.mkdir(parents=True, exist_ok=True)
        (self.state / "asr.toml").write_text(f'model_dir = "{self.models}"\n', encoding="utf-8")
        model = fake_model()
        with mock.patch.object(fw, "_import_whisper_model", return_value=(model, "1.2.1")):
            code, out, err = self.run_cli("transcribe", "--archive", str(self.root), "--pending",
                                          "--device", "cpu", "--languages", "fi,cz")
        self.assertEqual(code, 2)
        self.assertIn("unknown language code 'cz'", err)
        self.assertEqual(model.calls, [])
        record = json.loads(records.find_record_path(self.archive, HELLO).read_text(encoding="utf-8"))
        self.assertEqual(record["processing"]["transcription"], "pending")


class CliTests(BackendBase):
    def setUp(self):
        super().setUp()
        self.make("a.mp3", b"hello")
        importer.import_folder(self.archive, self.src, now=LATE)
        self.state.mkdir(parents=True, exist_ok=True)
        (self.state / "asr.toml").write_text(f'model_dir = "{self.models}"\n', encoding="utf-8")

    def test_cli_language_flags_reach_the_engine(self):
        model = fake_model(segments=[Seg(0.0, 1.0, "x", -0.1, 0.1)])
        with mock.patch.object(fw, "_import_whisper_model", return_value=(model, "1.2.1")):
            code, out, err = self.run_cli("transcribe", "--archive", str(self.root), "--pending",
                                          "--device", "cpu", "--language", "auto", "--multilingual")
        self.assertEqual(code, 0, err)
        real = [r for r in model.runs if isinstance(r[1], str)]
        self.assertEqual((real[0][2]["language"], real[0][2]["multilingual"]), (None, True))
        record = json.loads(records.find_record_path(self.archive, HELLO).read_text(encoding="utf-8"))
        self.assertEqual(record["transcriptions"][0]["settings"]["language"], "auto")

    def test_cli_entry_stores_the_engine_language(self):
        info = types.SimpleNamespace(language="cs", language_probability=0.91, duration=3.0)
        model = fake_model(segments=[Seg(0.0, 1.0, "x", -0.1, 0.1)], info=info)
        with mock.patch.object(fw, "_import_whisper_model", return_value=(model, "1.2.1")):
            code, out, err = self.run_cli("transcribe", "--archive", str(self.root), "--pending",
                                          "--device", "cpu", "--language", "auto")
        self.assertEqual(code, 0, err)
        record = json.loads(records.find_record_path(self.archive, HELLO).read_text(encoding="utf-8"))
        entry = record["transcriptions"][0]
        self.assertEqual((entry["language"], entry["settings"]["language"]), ("cs", "auto"))

    def test_cli_entry_has_no_language_when_the_engine_reports_none(self):
        model = fake_model(segments=[Seg(0.0, 1.0, "x", -0.1, 0.1)])  # info None
        with mock.patch.object(fw, "_import_whisper_model", return_value=(model, "1.2.1")):
            code, out, err = self.run_cli("transcribe", "--archive", str(self.root), "--pending", "--device", "cpu")
        self.assertEqual(code, 0, err)
        record = json.loads(records.find_record_path(self.archive, HELLO).read_text(encoding="utf-8"))
        self.assertNotIn("language", record["transcriptions"][0])

    def test_cli_flags_can_switch_multilingual_off_and_set_the_limit(self):
        (self.state / "asr.toml").write_text(f'model_dir = "{self.models}"\nmultilingual = true\nlanguage = "auto"\n',
                                             encoding="utf-8")
        model = window_model(RANKING)
        with mock.patch.object(fw, "_import_whisper_model", return_value=(model, "1.2.1")):
            code, out, err = self.run_cli("transcribe", "--archive", str(self.root), "--pending", "--device", "cpu",
                                          "--no-multilingual", "--languages", "fi,cs")
        self.assertEqual(code, 0, err)
        real = [k for k in model.runs if k["beam_size"] == 5]
        self.assertIs(real[0]["multilingual"], False)
        record = json.loads(records.find_record_path(self.archive, HELLO).read_text(encoding="utf-8"))
        self.assertEqual(record["transcriptions"][0]["settings"],
                         {"language": "auto", "multilingual": False, "languages": ["fi", "cs"],
                          "beam_size": 5, "vad_filter": True})

    def test_cli_uses_config_and_device_flag(self):
        model = fake_model(segments=[Seg(0.0, 1.0, f"Hei {MARKER}", -0.1, 0.1)])
        with mock.patch.object(fw, "_import_whisper_model", return_value=(model, "1.2.1")):
            code, out, err = self.run_cli("transcribe", "--archive", str(self.root), "--pending", "--device", "cpu")
        self.assertEqual(code, 0, err)
        self.assertEqual(model.calls[0][1]["device"], "cpu")
        self.assertIn("1 done", out)
        self.assertIn("large-v3-turbo on cpu/int8", out)
        self.assertNotIn(MARKER, out + err)
