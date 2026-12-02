"""scripts/privatemode_asr_trial.py: fake sender, fictional text. No test reaches a network or runs node."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
from datetime import datetime

from voice_archive import importer, records

from .base import EET, REPO, ArchiveTestCase

spec = importlib.util.spec_from_file_location("privatemode_asr_trial", REPO / "scripts" / "privatemode_asr_trial.py")
trial = importlib.util.module_from_spec(spec)
spec.loader.exec_module(trial)

LATE = datetime(2026, 11, 20, 12, 0, 0, tzinfo=EET)


class FakeSender:
    def __init__(self, text="Soitin Mikolle eilen."):
        self.text, self.calls = text, []

    def __call__(self, model, manifest, output):
        files = json.loads(manifest.read_text(encoding="utf-8"))
        self.calls.append((model, files))
        fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({rec_id: self.text for rec_id in files}, handle)


class PrivatemodeAsrTrialTests(ArchiveTestCase):
    def setUp(self):
        super().setUp()
        self.make("t.mp3", b"fake audio")
        importer.import_folder(self.archive, self.src, now=LATE)
        [self.path] = records.record_files(self.archive)
        record = json.loads(self.path.read_text(encoding="utf-8"))
        self.rec_id = record["id"]
        tr = {"id": "tr-1", "created_at": "2026-11-20T12:00:00+02:00", "engine": "dummy", "engine_version": "0",
              "model": "m", "model_sha256": "0" * 64, "device": "cpu", "compute_type": "none", "settings": {},
              "audio_sha256": record["audio"]["sha256"], "elapsed_seconds": 1.0, "text": "Soitin Mikalle eilen.",
              "segments": []}
        record["processing"] = {"transcription": "done", "items": "pending"}
        record["transcriptions"] = [tr]
        record["corrections"] = [{"id": "co-1", "created_at": "2026-11-21T12:00:00+02:00", "based_on": "tr-1",
                                  "text": "Soitin Mikolle eilen.", "note": ""}]
        self.path.write_text(json.dumps(record), encoding="utf-8")

    def run_trial(self, *extra, sender=None):
        out, err = [], io.StringIO()
        with contextlib.redirect_stderr(err):
            code = trial.run([self.rec_id, "--archive", str(self.root), *extra], send=sender, out=out.append)
        return code, out, err.getvalue()

    def test_without_send_audio_nothing_is_sent(self):
        sender = FakeSender()
        code, _, err = self.run_trial(sender=sender)
        self.assertEqual(code, 2)
        self.assertIn("--send-audio", err)
        self.assertEqual(sender.calls, [])

    def test_manifest_has_the_audio_path_and_text_goes_to_a_private_file(self):
        sender = FakeSender()
        before = sorted(p.relative_to(self.root) for p in self.root.rglob("*"))
        code, out, _ = self.run_trial("--send-audio", sender=sender)
        self.assertEqual(code, 0)
        model, files = sender.calls[0]
        self.assertEqual(model, "voxtral-mini-3b")
        self.assertEqual(open(files[self.rec_id], "rb").read(), b"fake audio") if False else None
        from pathlib import Path
        self.assertEqual(Path(files[self.rec_id]).read_bytes(), b"fake audio")
        path = out[-1].split(": ", 1)[1]
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        self.assertIn("total normalised WER: Voxtral 0/3 0.0%; Whisper 1/3 33.3%", out)
        self.assertNotIn("Soitin", "\n".join(out[:-1]))
        self.assertEqual(before, sorted(p.relative_to(self.root) for p in self.root.rglob("*")))

    def test_helper_sends_finnish_through_the_sdk_only_with_the_flag(self):
        source = (REPO / "scripts" / "privatemode" / "asr.mjs").read_text(encoding="utf-8")
        self.assertIn("language: 'fi'", source)
        self.assertIn("--send-audio", source)
