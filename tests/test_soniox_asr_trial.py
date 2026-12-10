"""scripts/soniox_asr_trial.py: fake client, fictional text. No test reaches a network."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
from datetime import datetime

from voice_archive import importer, records

from .base import EET, REPO, ArchiveTestCase

spec = importlib.util.spec_from_file_location("soniox_asr_trial", REPO / "scripts" / "soniox_asr_trial.py")
trial = importlib.util.module_from_spec(spec)
spec.loader.exec_module(trial)

LATE = datetime(2026, 11, 20, 12, 0, 0, tzinfo=EET)
FILE_ID = "84c32fc6-4fb5-4e7a-b656-b5ec70493753"
TR_ID = "0f1e2d3c-4b5a-6978-8796-a5b4c3d2e1f0"


class FakeClient:
    def __init__(self, text="Soitin Mikolle eilen.", status="completed", deletes_ok=True):
        self.text, self.status, self.deletes_ok, self.calls = text, status, deletes_ok, []

    def upload(self, audio):
        self.calls.append(("upload", audio))
        return FILE_ID

    def create(self, file_id):
        self.calls.append(("create", file_id))
        return TR_ID

    def wait(self, transcription_id):
        self.calls.append(("wait", transcription_id))
        return {"status": self.status, "audio_duration_ms": 2500, "error_type": None}

    def transcript(self, transcription_id):
        self.calls.append(("transcript", transcription_id))
        return self.text

    def delete_transcription(self, transcription_id):
        self.calls.append(("delete_transcription", transcription_id))
        return self.deletes_ok

    def delete_file(self, file_id):
        self.calls.append(("delete_file", file_id))
        return self.deletes_ok


class SonioxTrialTests(ArchiveTestCase):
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

    def test_text_goes_to_a_private_file_and_both_are_deleted(self):
        client = FakeClient()
        before = sorted(p.relative_to(self.root) for p in self.root.rglob("*"))
        code, out, err = self.run_trial("--send-audio", client=client)
        self.assertEqual(code, 0, err)
        self.assertEqual([c[0] for c in client.calls],
                         ["upload", "create", "wait", "transcript", "delete_transcription", "delete_file"])
        self.assertEqual(client.calls[0][1], b"fake audio")
        path = out[-1].split(": ", 1)[1]
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        with open(path, encoding="utf-8") as handle:
            self.assertEqual(json.load(handle), {self.rec_id: "Soitin Mikolle eilen."})
        self.assertIn("total normalised WER: Soniox 0/3 0.0%; Whisper 1/3 33.3%", out)
        self.assertNotIn("Soitin", "\n".join(out[:-1]))
        self.assertEqual(before, sorted(p.relative_to(self.root) for p in self.root.rglob("*")))

    def test_an_error_still_deletes_both(self):
        client = FakeClient(status="error")
        code, out, err = self.run_trial("--send-audio", client=client)
        self.assertEqual(code, 3)
        self.assertIn(f"failed clips (1): {self.rec_id}", out)
        self.assertFalse(any(line.startswith("text file") for line in out))
        self.assertEqual([c[0] for c in client.calls][-2:], ["delete_transcription", "delete_file"])

    def test_a_failed_delete_warns_with_the_id(self):
        code, _, err = self.run_trial("--send-audio", client=FakeClient(deletes_ok=False))
        self.assertEqual(code, 0)
        self.assertIn(f"transcription {TR_ID} not deleted", err)
        self.assertIn(f"file {FILE_ID} not deleted", err)

    def test_request_body_has_no_terms_or_context(self):
        self.assertEqual(trial.transcription_body(FILE_ID),
                         {"model": "stt-async-v6", "file_id": FILE_ID, "language_hints": ["fi", "cs"]})

    def test_upload_hides_the_real_file_name(self):
        body, ctype = trial.multipart(b"AUDIO", "clip.mp3")
        self.assertIn(b'name="file"; filename="clip.mp3"', body)
        self.assertTrue(body.endswith(f"--{ctype.split('boundary=')[1]}--\r\n".encode()))

    def test_the_host_is_the_eu_region_and_redirects_are_refused(self):
        self.assertEqual(trial.HOST, "https://api.eu.soniox.com")
        client = trial.SonioxClient("k")
        self.assertEqual(client.host, trial.HOST)
        self.assertTrue(any(isinstance(h, trial._NoRedirect) for h in client.opener.handlers))

    def test_a_key_file_readable_by_others_is_a_hard_stop(self):
        key = self.tmp / "k"
        key.write_text("secret", encoding="utf-8")
        os.chmod(key, 0o644)
        with self.assertRaises(trial.TrialError):
            trial.read_key(key)
        os.chmod(key, 0o600)
        self.assertEqual(trial.read_key(key), "secret")

    def test_a_bad_id_is_refused(self):
        with self.assertRaises(trial.TrialError):
            trial._checked_id({"id": "../x"}, "file")

    def test_probe_runs_the_full_cycle_without_a_record(self):
        probe = self.tmp / "probe.mp3"
        probe.write_bytes(b"synthetic")
        client = FakeClient(text="Kalle osti kolme omenaa.")
        out, err = [], io.StringIO()
        with contextlib.redirect_stderr(err):
            code = trial.run(["--probe-file", str(probe), "--send-audio"], client=client, out=out.append)
        self.assertEqual(code, 0)
        self.assertEqual([c[0] for c in client.calls][-2:], ["delete_transcription", "delete_file"])
        self.assertEqual(out[-1], "probe audio s 2.5; probe text: Kalle osti kolme omenaa.")

    def test_a_bad_key_stops_the_run_at_the_first_clip(self):
        class BadKey(FakeClient):
            def upload(self, audio):
                self.calls.append(("upload", audio))
                raise trial.FatalError("Soniox answered HTTP 401 to POST")
        client = BadKey()
        self.make("u.mp3", b"other audio")
        importer.import_folder(self.archive, self.src, now=LATE)
        ids = [json.loads(p.read_text(encoding="utf-8"))["id"] for p in records.record_files(self.archive)]
        out, err = [], io.StringIO()
        with contextlib.redirect_stderr(err):
            code = trial.run([*ids, "--archive", str(self.root), "--send-audio"], client=client, out=out.append)
        self.assertEqual(code, 2)
        self.assertEqual(len(client.calls), 1)
        self.assertIn("401", err.getvalue())
