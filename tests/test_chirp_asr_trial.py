"""scripts/chirp_asr_trial.py: fake client, fictional text. No test reaches a network."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
from datetime import datetime

from voice_archive import importer, records

from .base import EET, REPO, ArchiveTestCase

spec = importlib.util.spec_from_file_location("chirp_asr_trial", REPO / "scripts" / "chirp_asr_trial.py")
trial = importlib.util.module_from_spec(spec)
spec.loader.exec_module(trial)

LATE = datetime(2026, 11, 20, 12, 0, 0, tzinfo=EET)


class FakeClient:
    def __init__(self, text="Soitin Mikolle eilen."):
        self.text, self.calls = text, []

    def recognize(self, audio, words):
        self.calls.append((audio, list(words)))
        return self.text


class ChirpTrialTests(ArchiveTestCase):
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

    def run_trial(self, *extra, client=None):
        out, err = [], io.StringIO()
        trial.split_audio = lambda path: [b"piece one", b"piece two"]
        with contextlib.redirect_stderr(err):
            code = trial.run([self.rec_id, "--archive", str(self.root), *extra], client=client, out=out.append)
        return code, out, err.getvalue()

    def test_without_send_audio_nothing_is_sent(self):
        client = FakeClient()
        code, _, err = self.run_trial(client=client)
        self.assertEqual(code, 2)
        self.assertIn("--send-audio", err)
        self.assertEqual(client.calls, [])

    def test_every_piece_is_sent_and_the_texts_are_joined(self):
        client = FakeClient(text="Soitin Mikolle")
        before = sorted(p.relative_to(self.root) for p in self.root.rglob("*"))
        code, out, _ = self.run_trial("--send-audio", client=client)
        self.assertEqual(code, 0)
        self.assertEqual([c[0] for c in client.calls], [b"piece one", b"piece two"])
        path = out[-1].split(": ", 1)[1]
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        with open(path, encoding="utf-8") as handle:
            self.assertEqual(json.load(handle), {self.rec_id: "Soitin Mikolle Soitin Mikolle"})
        self.assertNotIn("Soitin", "\n".join(out[:-1]))
        self.assertEqual(before, sorted(p.relative_to(self.root) for p in self.root.rglob("*")))

    def test_vocab_sends_only_capitalised_name_list_words(self):
        (self.root / "name-list.txt").write_text("Mikko: a neighbour\nSade: a child\nnapit: earbuds\n",
                                                 encoding="utf-8")
        client = FakeClient()
        code, _, _ = self.run_trial("--send-audio", "--vocab", client=client)
        self.assertEqual(code, 0)
        self.assertEqual(client.calls[0][1], ["Mikko", "Sade"])

    def test_request_body_is_chirp_3_in_finnish_with_phrases_and_base64_audio(self):
        body = trial.request_body(b"AB", ["Sade"])
        self.assertEqual(body["config"]["model"], "chirp_3")
        self.assertEqual(body["config"]["languageCodes"], ["fi-FI"])
        self.assertEqual(body["config"]["adaptation"]["phraseSets"][0]["inlinePhraseSet"]["phrases"],
                         [{"value": "Sade"}])
        self.assertEqual(body["content"], "QUI=")
        self.assertNotIn("adaptation", trial.request_body(b"AB", [])["config"])

    def test_credentials_need_mode_600_and_two_lines(self):
        key = self.tmp / "g"
        key.write_text("token\nmy-project\n", encoding="utf-8")
        os.chmod(key, 0o644)
        with self.assertRaises(trial.TrialError):
            trial.read_credentials(key)
        os.chmod(key, 0o600)
        self.assertEqual(trial.read_credentials(key), ("token", "my-project"))
        key.write_text("only one line\n", encoding="utf-8")
        with self.assertRaises(trial.TrialError):
            trial.read_credentials(key)

    def test_the_host_is_the_eu_endpoint(self):
        self.assertEqual(trial.HOST, "https://eu-speech.googleapis.com")
        self.assertEqual(trial.LOCATION, "eu")
        self.assertEqual(trial.ChirpClient("t", "p").host, trial.HOST)
