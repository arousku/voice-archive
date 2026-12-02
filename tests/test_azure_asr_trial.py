"""scripts/azure_asr_trial.py: fake sender, fictional text. No test reaches a network."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
from datetime import datetime

from voice_archive import importer, records

from .base import EET, REPO, ArchiveTestCase

spec = importlib.util.spec_from_file_location("azure_asr_trial", REPO / "scripts" / "azure_asr_trial.py")
trial = importlib.util.module_from_spec(spec)
spec.loader.exec_module(trial)

LATE = datetime(2026, 11, 20, 12, 0, 0, tzinfo=EET)


class FakeSender:
    def __init__(self, text="Soitin Mikolle eilen."):
        self.calls = []
        self.text = text

    def __call__(self, audio, filename, definition_json):
        self.calls.append((audio, filename, json.loads(definition_json)))
        return {"durationMilliseconds": 3000, "combinedPhrases": [{"text": self.text}], "phrases": []}


class AzureTrialTests(ArchiveTestCase):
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
            code = trial.run([self.rec_id, "--archive", str(self.root), "--resource", "va-speech", *extra],
                             sender=sender, out=out.append)
        return code, out, err.getvalue()

    def test_without_send_audio_nothing_is_sent(self):
        sender = FakeSender()
        code, _, err = self.run_trial(sender=sender)
        self.assertEqual(code, 2)
        self.assertIn("--send-audio", err)
        self.assertEqual(sender.calls, [])

    def test_the_audio_and_a_finnish_definition_are_sent_and_the_text_goes_to_a_private_file(self):
        sender = FakeSender()
        before = sorted(p.relative_to(self.root) for p in self.root.rglob("*"))
        code, out, _ = self.run_trial("--send-audio", sender=sender)
        self.assertEqual(code, 0)
        audio, _, definition = sender.calls[0]
        self.assertEqual(audio, b"fake audio")
        self.assertEqual(definition, {"locales": ["fi-FI"], "profanityFilterMode": "None"})
        path = out[-1].split(": ", 1)[1]
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        self.assertEqual(json.loads(open(path, encoding="utf-8").read()), {self.rec_id: "Soitin Mikolle eilen."})
        self.assertIn("total normalised WER: Azure 0/3 0.0%; Whisper 1/3 33.3%", out)
        self.assertNotIn("Soitin", "\n".join(out[:-1]))
        self.assertEqual(before, sorted(p.relative_to(self.root) for p in self.root.rglob("*")))

    def test_phrase_list_sends_only_capitalised_name_list_words(self):
        (self.root / "name-list.txt").write_text("Mikko: a neighbour\nnapit: earbuds\n", encoding="utf-8")
        sender = FakeSender()
        self.run_trial("--send-audio", "--phrase-list", sender=sender)
        self.assertEqual(sender.calls[0][2]["phraseList"], {"phrases": ["Mikko"]})

    def test_a_resource_name_that_is_not_a_plain_name_is_refused(self):
        with self.assertRaises(trial.TrialError):
            trial.endpoint("evil.example.com/x")
        self.assertEqual(trial.endpoint("va-speech"), "https://va-speech.cognitiveservices.azure.com/speechtotext/"
                                                      "transcriptions:transcribe?api-version=2025-10-15")

    def test_only_eu_regions_are_accepted(self):
        self.assertEqual(trial.region_endpoint("swedencentral"), "https://swedencentral.api.cognitive.microsoft.com/"
                                                                 "speechtotext/transcriptions:transcribe?api-version=2025-10-15")
        with self.assertRaises(trial.TrialError):
            trial.region_endpoint("eastus")

    def test_a_key_file_readable_by_others_is_a_hard_stop(self):
        key = self.tmp / "k"
        key.write_text("secret", encoding="utf-8")
        os.chmod(key, 0o644)
        with self.assertRaises(trial.TrialError):
            trial.read_key(key)
        os.chmod(key, 0o600)
        self.assertEqual(trial.read_key(key), "secret")

    def test_an_answer_without_combined_phrases_is_an_error(self):
        code, _, err = self.run_trial("--send-audio", sender=lambda *a: {"phrases": []})
        self.assertEqual(code, 2)
        self.assertIn("combinedPhrases", err)

    def test_multipart_holds_both_fields(self):
        body, ctype = trial.multipart(b"AUDIO", "a.mp3", '{"locales": ["fi-FI"]}')
        boundary = ctype.split("boundary=")[1]
        self.assertIn(b'name="audio"; filename="a.mp3"', body)
        self.assertIn(b"AUDIO", body)
        self.assertIn(b'name="definition"', body)
        self.assertTrue(body.endswith(f"--{boundary}--\r\n".encode()))
