"""scripts/voxtral_asr_trial.py: fake client, fictional text. No test reaches a network."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
from datetime import datetime

from voice_archive import importer, records

from .base import EET, REPO, ArchiveTestCase

spec = importlib.util.spec_from_file_location("voxtral_asr_trial", REPO / "scripts" / "voxtral_asr_trial.py")
trial = importlib.util.module_from_spec(spec)
spec.loader.exec_module(trial)

LATE = datetime(2026, 11, 20, 12, 0, 0, tzinfo=EET)


class FakeClient:
    def __init__(self, text="Soitin Mikolle eilen.\n"):
        self.text, self.calls = text, []

    def transcribe(self, audio, filename, fields):
        self.calls.append((audio, filename, fields))
        return {"text": self.text}


class VoxtralTrialTests(ArchiveTestCase):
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
        with contextlib.redirect_stderr(err):
            code = trial.run([self.rec_id, "--archive", str(self.root), *extra], client=client, out=out.append)
        return code, out, err.getvalue()

    def test_without_send_audio_nothing_is_sent(self):
        client = FakeClient()
        code, _, err = self.run_trial(client=client)
        self.assertEqual(code, 2)
        self.assertIn("--send-audio", err)
        self.assertEqual(client.calls, [])

    def test_finnish_request_and_text_goes_to_a_private_file(self):
        client = FakeClient()
        before = sorted(p.relative_to(self.root) for p in self.root.rglob("*"))
        code, out, _ = self.run_trial("--send-audio", client=client)
        self.assertEqual(code, 0)
        self.assertEqual(client.calls[0][0], b"fake audio")
        self.assertEqual(client.calls[0][2], [("model", "voxtral-mini-transcribe-3"), ("language", "fi")])
        path = out[-1].split(": ", 1)[1]
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        self.assertEqual(json.loads(open(path, encoding="utf-8").read()), {self.rec_id: "Soitin Mikolle eilen."})
        self.assertIn("total normalised WER: Voxtral 0/3 0.0%; Whisper 1/3 33.3%", out)
        self.assertNotIn("Soitin", "\n".join(out[:-1]))
        self.assertEqual(before, sorted(p.relative_to(self.root) for p in self.root.rglob("*")))

    def test_small_model_and_unknown_model(self):
        client = FakeClient()
        self.run_trial("--send-audio", "--model", "voxtral-small-transcribe-3", client=client)
        self.assertEqual(client.calls[0][2][0], ("model", "voxtral-small-transcribe-3"))
        client = FakeClient()
        code, _, _ = self.run_trial("--send-audio", "--model", "other", client=client)
        self.assertEqual(code, 2)
        self.assertEqual(client.calls, [])

    def test_vocab_sends_only_capitalised_name_list_words_as_context_bias(self):
        (self.root / "name-list.txt").write_text("Mikko: a neighbour\nSade: a child\nnapit: earbuds\n",
                                                 encoding="utf-8")
        client = FakeClient()
        code, _, _ = self.run_trial("--send-audio", "--vocab", client=client)
        self.assertEqual(code, 0)
        self.assertEqual([f for f in client.calls[0][2] if f[0] == "context_bias"],
                         [("context_bias", "Mikko"), ("context_bias", "Sade")])

    def test_a_key_file_readable_by_others_is_a_hard_stop(self):
        key = self.tmp / "k"
        key.write_text("secret", encoding="utf-8")
        os.chmod(key, 0o644)
        with self.assertRaises(trial.TrialError):
            trial.read_key(key)
        os.chmod(key, 0o600)
        self.assertEqual(trial.read_key(key), "secret")

    def test_the_host_is_the_mistral_api(self):
        self.assertEqual(trial.HOST, "https://api.mistral.ai")
        self.assertEqual(trial.MistralClient("k").host, trial.HOST)

    def test_multipart_holds_file_and_repeated_fields(self):
        body, ctype = trial.multipart(b"AUDIO", "a.mp3", [("context_bias", "A"), ("context_bias", "B")])
        boundary = ctype.split("boundary=")[1]
        self.assertIn(b'name="file"; filename="a.mp3"', body)
        self.assertIn(b"AUDIO", body)
        self.assertEqual(body.count(b'name="context_bias"'), 2)
        self.assertTrue(body.endswith(f"--{boundary}--\r\n".encode()))
