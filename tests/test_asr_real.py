"""Real faster-whisper runs on synthetic speech (espeak-ng) and silence. They check the pipeline, not accuracy.

Skipped without the `[asr]` extra, espeak-ng or a local model, or when
VOICE_ARCHIVE_SKIP_REAL_ASR is set (mutation runs). The model folder comes from
VOICE_ARCHIVE_TEST_MODEL_DIR (default ~/.local/state/voice-archive/models) and
VOICE_ARCHIVE_TEST_MODEL (default large-v3-turbo). No real recording is used.
"""

from __future__ import annotations

import importlib.metadata
import importlib.util
import json
import os
import shutil
import subprocess
import unittest
import wave
from pathlib import Path

from voice_archive import asr_faster_whisper as fw
from voice_archive import benchmark, importer, records, transcribe

from .base import ArchiveTestCase
from .test_transcribe import LATE

MODEL_DIR = Path(os.environ.get("VOICE_ARCHIVE_TEST_MODEL_DIR",
                                Path.home() / ".local" / "state" / "voice-archive" / "models"))
MODEL = os.environ.get("VOICE_ARCHIVE_TEST_MODEL", "large-v3-turbo")
SENTENCE = "Hei, tämä on synteettinen testilause."


def _skip_reason() -> str | None:
    if os.environ.get("VOICE_ARCHIVE_SKIP_REAL_ASR"):
        return "skipped by VOICE_ARCHIVE_SKIP_REAL_ASR"
    if importlib.util.find_spec("faster_whisper") is None:
        return "faster-whisper not installed (pip install -e '.[asr]')"
    if not shutil.which("espeak-ng"):
        return "espeak-ng not installed"
    if not (MODEL_DIR / MODEL / "model.bin").is_file():
        return f"no model at {MODEL_DIR / MODEL}"
    return None


SKIP = _skip_reason()


@unittest.skipIf(SKIP, SKIP or "")
class RealAsrTests(ArchiveTestCase):
    backend: fw.FasterWhisperBackend

    @classmethod
    def setUpClass(cls):
        cls.warnings: list[str] = []
        cls.backend = fw.FasterWhisperBackend(fw.AsrConfig(model=MODEL, model_dir=MODEL_DIR),
                                              notice=cls.warnings.append)

    def setUp(self):
        super().setUp()
        speech = self.src / "fi.wav"
        subprocess.run(["espeak-ng", "-v", "fi", "-w", str(speech), SENTENCE], check=True, capture_output=True)
        with wave.open(str(self.src / "silence.wav"), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(b"\x00\x00" * 16000 * 3)
        importer.import_folder(self.archive, self.src, now=LATE)
        self.ids = {}
        for path in records.record_files(self.archive):
            record = records.load_record(path)
            self.ids[Path(record["sources"][0]["source_filename"]).stem] = record["id"]

    def load(self, rec_id) -> dict:
        return json.loads(records.find_record_path(self.archive, rec_id).read_text(encoding="utf-8"))

    def run_ids(self, backend, ids):
        lines: list[str] = []
        out = transcribe.transcribe_records(self.archive, backend, ids, again=False, notice=lines.append, lock_wait=0)
        return out, lines

    def test_speech_gives_entry_with_text(self):
        out, lines = self.run_ids(self.backend, [self.ids["fi"]])
        self.assertEqual(out[0].status, "done", out[0].detail)
        entry = self.load(self.ids["fi"])["transcriptions"][0]
        self.assertEqual((entry["engine"], entry["model"]), ("faster-whisper", MODEL))
        self.assertEqual(entry["engine_version"], importlib.metadata.version("faster-whisper"))
        self.assertEqual(entry["ctranslate2_version"], importlib.metadata.version("ctranslate2"))
        self.assertIn((entry["device"], entry["compute_type"]), (("cuda", "float16"), ("cpu", "int8")))
        self.assertEqual(entry["settings"], {"language": "fi", "multilingual": False, "beam_size": 5, "vad_filter": True})
        self.assertTrue(entry["text"].strip())
        self.assertTrue(entry["segments"])
        for seg in entry["segments"]:
            self.assertLessEqual(seg["start"], seg["end"])
            self.assertIsInstance(seg["avg_logprob"], float)
        self.assert_no_text_in("\n".join(lines), entry["text"])

    def test_auto_language_and_multilingual_are_accepted_by_the_real_engine(self):
        config = fw.AsrConfig(model=MODEL, model_dir=MODEL_DIR, language="auto", multilingual=True)
        backend = fw.FasterWhisperBackend(config, notice=self.warnings.append)
        segments = backend.transcribe(self.src / "fi.wav")
        self.assertTrue(segments)
        code, probability = backend.last_language
        self.assertIsInstance(code, str)
        self.assertIsInstance(probability, float)

    def test_hotwords_are_accepted_and_counted_with_the_model_tokenizer(self):
        import tokenizers  # comes with faster-whisper

        hints = "Aino, Väinö, Pikku-Myy"  # fictional
        tokenizer = tokenizers.Tokenizer.from_file(str(MODEL_DIR / MODEL / "tokenizer.json"))
        expected = len(tokenizer.encode(" " + hints, add_special_tokens=False).ids)
        backend = fw.FasterWhisperBackend(fw.AsrConfig(model=MODEL, model_dir=MODEL_DIR), notice=self.warnings.append,
                                          hotwords=hints, name_list_sha256="ab" * 32)
        self.assertEqual(backend.hotwords_tokens, expected)
        out, _lines = self.run_ids(backend, [self.ids["fi"]])
        self.assertEqual(out[0].status, "done", out[0].detail)
        settings = self.load(self.ids["fi"])["transcriptions"][0]["settings"]
        self.assertEqual((settings["hotwords"], settings["name_list_sha256"]), (hints, "ab" * 32))

    def test_detection_limited_to_fi_and_cs_picks_the_right_one_for_clips_of_known_language(self):
        """Fixtures where the language is known (espeak voices fi and cs); the engine must agree."""
        czech = self.tmp / "cs.wav"
        subprocess.run(["espeak-ng", "-v", "cs", "-w", str(czech), "Dobrý den, jak se máte? Dnes je hezké počasí."],
                       check=True, capture_output=True)
        config = fw.AsrConfig(model=MODEL, model_dir=MODEL_DIR, language="auto", languages=("fi", "cs"))
        backend = fw.FasterWhisperBackend(config, notice=self.warnings.append, trace=True)
        for path, expected in ((self.src / "fi.wav", "fi"), (czech, "cs")):
            with self.subTest(expected=expected):
                backend.transcribe(path)
                self.assertTrue(backend.last_trace)
                self.assertEqual(backend.last_trace[0]["used"], expected, backend.last_trace)
                self.assertEqual(backend.last_language[0], expected)

    def test_the_limit_wins_over_the_best_language(self):
        """F7: the fi clip is detected as fi without a limit. With the limit cs+sk the proxy must not use fi."""
        config = fw.AsrConfig(model=MODEL, model_dir=MODEL_DIR, language="auto", languages=("cs", "sk"))
        backend = fw.FasterWhisperBackend(config, notice=self.warnings.append, trace=True)
        backend.transcribe(self.src / "fi.wav")
        self.assertTrue(backend.last_trace)
        self.assertIn(backend.last_trace[0]["used"], ("cs", "sk"), backend.last_trace)
        self.assertIn(backend.last_language[0], ("cs", "sk"))

    def test_silence_gives_empty_done_entry(self):
        out, _ = self.run_ids(self.backend, [self.ids["silence"]])
        self.assertEqual(out[0].status, "done", out[0].detail)
        record = self.load(self.ids["silence"])
        self.assertEqual(record["processing"]["transcription"], "done")
        self.assertEqual((record["transcriptions"][0]["text"], record["transcriptions"][0]["segments"]), ("", []))

    def test_model_sha256_matches_sha256sum(self):
        result = subprocess.run(["sha256sum", str(MODEL_DIR / MODEL / "model.bin")], check=True,
                                capture_output=True, text=True)
        self.assertEqual(self.backend.model_sha256, result.stdout.split()[0])

    def test_cpu_int8(self):
        cpu = fw.FasterWhisperBackend(fw.AsrConfig(model=MODEL, model_dir=MODEL_DIR, device="cpu"))
        out, _ = self.run_ids(cpu, [self.ids["fi"]])
        self.assertEqual(out[0].status, "done", out[0].detail)
        entry = self.load(self.ids["fi"])["transcriptions"][0]
        self.assertEqual((entry["device"], entry["compute_type"]), ("cpu", "int8"))
        self.assertTrue(entry["text"].strip())

    def test_cli_end_to_end_prints_no_text(self):
        self.state.mkdir(parents=True, exist_ok=True)
        (self.state / "asr.toml").write_text(f'model = "{MODEL}"\nmodel_dir = "{MODEL_DIR}"\n', encoding="utf-8")
        code, out, err = self.run_cli("transcribe", "--archive", str(self.root), "--pending")
        self.assertEqual(code, 0, out + err)
        self.assertIn("2 done", out)
        text = self.load(self.ids["fi"])["transcriptions"][0]["text"]
        self.assertTrue(text.strip())
        self.assert_no_text_in(out + err, text)
        changes = (self.root / "history" / "changes.jsonl").read_text(encoding="utf-8")
        self.assert_no_text_in(changes, text)

    def test_benchmark_vad_on_off_report_and_no_record_change(self):
        before = self.snapshot(self.root)
        lines: list[str] = []
        config = fw.AsrConfig(model=MODEL, model_dir=MODEL_DIR)
        path = benchmark.run_benchmark(self.archive, [self.ids["fi"]], [config], [True, False], notice=lines.append)
        self.assertEqual(self.snapshot(self.root), before)
        report = path.read_text(encoding="utf-8")
        self.assertIn(f"### {MODEL}, setup fi, VAD on", report)
        self.assertIn(f"### {MODEL}, setup fi, VAD off", report)
        for vad in ("on", "off"):
            row = next(line for line in report.splitlines() if line.startswith(f"| {MODEL} | fi | {vad} | "))
            self.assertRegex(row, r"\| 1 \| 0 \|")  # runs ok, errors
            cells = [c.strip() for c in row.split("|")]
            self.assertNotIn("-", (cells[7], cells[8]))  # audio and after-VAD seconds come from the engine
        spoken = [line for line in report.splitlines() if line.startswith("- `")]
        self.assertTrue(spoken)
        self.assert_no_text_in("\n".join(lines), " ".join(spoken))

    def assert_no_text_in(self, output: str, text: str):
        words = [w.strip(".,!?") for w in text.split()]
        for word in (w for w in words if len(w) >= 4):
            self.assertNotIn(word.lower(), output.lower())


if __name__ == "__main__":
    unittest.main()
