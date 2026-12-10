"""scripts/openrouter_asr_trial.py: fake client, fictional text. No test reaches a network."""

from __future__ import annotations

import base64
import contextlib
import importlib.util
import io
import json
import os
from datetime import datetime

from voice_archive import importer, records

from .base import EET, REPO, ArchiveTestCase

spec = importlib.util.spec_from_file_location("openrouter_asr_trial", REPO / "scripts" / "openrouter_asr_trial.py")
trial = importlib.util.module_from_spec(spec)
spec.loader.exec_module(trial)

LATE = datetime(2026, 11, 20, 12, 0, 0, tzinfo=EET)


class FakeClient:
    def __init__(self, text="Soitin Mikolle eilen.\n", status="completed", fail_on=None):
        self.text, self.status, self.fail_on, self.calls = text, status, fail_on, []

    def post(self, path, body):
        self.calls.append((path, body))
        if self.fail_on == len(self.calls):
            raise trial.TrialError("OpenRouter answered HTTP 504")
        if path.endswith("/audio/transcriptions"):
            return {"text": self.text, "usage": {"seconds": 2}}
        return {"id": "gen-1", "status": self.status, "output": [
            {"type": "reasoning", "content": []},
            {"type": "message", "content": [{"type": "output_text", "text": self.text}]}]}

    def generation(self, generation_id):
        self.calls.append(("generation", generation_id))
        return {"provider_name": "Google Vertex", "model": "google/gemini-3.5-flash"}


class OpenRouterTrialTests(ArchiveTestCase):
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
        (self.root / "name-list.txt").write_text("Mikko: a neighbour\n", encoding="utf-8")

    def run_trial(self, *extra, client=None):
        out, err = [], io.StringIO()
        with contextlib.redirect_stderr(err):
            code = trial.run(["--archive", str(self.root), *extra], client=client, out=out.append)
        return code, out, err.getvalue()

    def test_without_send_audio_nothing_is_sent(self):
        client = FakeClient()
        code, _, err = self.run_trial("--arm", "O", self.rec_id, client=client)
        self.assertEqual(code, 2)
        self.assertIn("--send-audio", err)
        self.assertEqual(client.calls, [])

    def test_arm_o_request_and_text_goes_to_a_private_file(self):
        client = FakeClient()
        before = sorted(p.relative_to(self.root) for p in self.root.rglob("*"))
        code, out, _ = self.run_trial("--arm", "O", self.rec_id, "--send-audio", client=client)
        self.assertEqual(code, 0)
        path, body = client.calls[0]
        self.assertEqual(path, "/api/v1/audio/transcriptions")
        self.assertEqual(body, {"model": "openai/gpt-transcribe",
                                "input_audio": {"data": base64.b64encode(b"fake audio").decode(), "format": "mp3"},
                                "response_format": "json"})
        file = out[-1].split(": ", 1)[1]
        self.assertEqual(os.stat(file).st_mode & 0o777, 0o600)
        self.assertIn("openrouter-gpt-transcribe-", file)
        with open(file, encoding="utf-8") as handle:
            self.assertEqual(json.load(handle), {self.rec_id: "Soitin Mikolle eilen."})
        self.assertIn("total normalised WER: arm O 0/3 0.0%; Whisper 1/3 33.3%", out)
        self.assertNotIn("Soitin", "\n".join(out[:-1]))
        self.assertEqual(before, sorted(p.relative_to(self.root) for p in self.root.rglob("*")))

    def test_arm_m_request_shape_and_text(self):
        client = FakeClient()
        code, out, _ = self.run_trial("--arm", "M", self.rec_id, "--send-audio", client=client)
        self.assertEqual(code, 0)
        path, body = client.calls[0]
        self.assertEqual(path, "/api/v1/responses")
        self.assertEqual(body["model"], "google/gemini-3.5-flash")
        self.assertEqual(body["provider"], {"only": ["google-vertex"]})
        self.assertEqual((body["temperature"], body["store"], body["stream"]), (0, False, False))
        [message] = body["input"]
        text_part, audio_part = message["content"]
        self.assertEqual(text_part, {"type": "input_text", "text": trial.INSTRUCTION})
        self.assertEqual(audio_part["input_audio"]["format"], "mp3")
        self.assertEqual(base64.b64decode(audio_part["input_audio"]["data"]), b"fake audio")
        file = out[-1].split(": ", 1)[1]
        with open(file, encoding="utf-8") as handle:
            self.assertEqual(json.load(handle), {self.rec_id: "Soitin Mikolle eilen."})

    def test_no_name_list_word_is_sent(self):
        client = FakeClient()
        for arm in ("M", "O"):
            self.run_trial("--arm", arm, self.rec_id, "--send-audio", client=client)
        for _, body in client.calls:
            self.assertNotIn("Mikko", json.dumps(body))
            self.assertNotIn("prompt", body)
            self.assertNotIn("language", body)

    def test_empty_answer_is_an_error(self):
        code, out, _ = self.run_trial("--arm", "M", self.rec_id, "--send-audio", client=FakeClient(text="  "))
        self.assertEqual(code, 3)
        err = "\n".join(out)
        self.assertIn("no text", err)

    def test_probe_sends_one_file_and_prints_the_text(self):
        probe = self.tmp / "probe.mp3"
        probe.write_bytes(b"synthetic")
        client = FakeClient(text="Kalle osti kolme omenaa.")
        code, out, _ = self.run_trial("--arm", "M", "--probe-file", str(probe), "--send-audio", client=client)
        self.assertEqual(code, 0)
        self.assertEqual([c[0] for c in client.calls], ["/api/v1/responses", "generation"])
        self.assertEqual(out[-2], "probe text: Kalle osti kolme omenaa.")

    def test_probe_and_ids_together_is_refused(self):
        probe = self.tmp / "probe.mp3"
        probe.write_bytes(b"synthetic")
        client = FakeClient()
        code, _, _ = self.run_trial("--arm", "M", self.rec_id, "--probe-file", str(probe), "--send-audio",
                                    client=client)
        self.assertEqual(code, 2)
        self.assertEqual(client.calls, [])

    def test_a_key_file_readable_by_others_is_a_hard_stop(self):
        key = self.tmp / "k"
        key.write_text("secret", encoding="utf-8")
        os.chmod(key, 0o644)
        with self.assertRaises(trial.TrialError):
            trial.read_key(key)
        os.chmod(key, 0o600)
        self.assertEqual(trial.read_key(key), "secret")

    def test_the_host_is_openrouter_and_redirects_are_refused(self):
        self.assertEqual(trial.HOST, "https://openrouter.ai")
        client = trial.OpenRouterClient("k")
        self.assertEqual(client.host, trial.HOST)
        self.assertTrue(any(isinstance(h, trial._NoRedirect) for h in client.opener.handlers))

    def test_arm_m_incomplete_answer_is_an_error(self):
        code, out, _ = self.run_trial("--arm", "M", self.rec_id, "--send-audio", client=FakeClient(status="incomplete"))
        self.assertEqual(code, 3)
        self.assertTrue(any("incomplete" in line for line in out))
        self.assertFalse(any(line.startswith("text file") for line in out))

    def test_a_failed_clip_keeps_the_texts_so_far_and_is_not_retried(self):
        second = self.import_second()
        client = FakeClient(fail_on=2)
        out, err = [], io.StringIO()
        with contextlib.redirect_stderr(err):
            code = trial.run(["--archive", str(self.root), "--arm", "O", self.rec_id, second, "--send-audio"],
                             client=client, out=out.append)
        self.assertEqual(code, 3)
        self.assertEqual(len(client.calls), 2)
        self.assertIn(f"failed clips (1): {second}", out)
        with open(out[-1].split(": ", 1)[1], encoding="utf-8") as handle:
            self.assertEqual(json.load(handle), {self.rec_id: "Soitin Mikolle eilen."})

    def test_probe_reports_the_serving_provider(self):
        probe = self.tmp / "probe.mp3"
        probe.write_bytes(b"synthetic")
        client = FakeClient()
        _, out, _ = self.run_trial("--arm", "M", "--probe-file", str(probe), "--send-audio", client=client)
        self.assertIn(("generation", "gen-1"), client.calls)
        self.assertIn("probe served by: Google Vertex; model google/gemini-3.5-flash", out)

    def import_second(self):
        self.make("u.mp3", b"other audio")
        importer.import_folder(self.archive, self.src, now=LATE)
        ids = {json.loads(p.read_text(encoding="utf-8"))["id"] for p in records.record_files(self.archive)}
        [second] = ids - {self.rec_id}
        return second

    def test_a_routing_refusal_stops_the_run_at_the_first_clip(self):
        second = self.import_second()
        client = FakeClient()
        client.post = lambda path, body: (client.calls.append((path, body)),
                                          (_ for _ in ()).throw(trial.FatalError("OpenRouter answered HTTP 404")))[1]
        out, err = [], io.StringIO()
        with contextlib.redirect_stderr(err):
            code = trial.run(["--archive", str(self.root), "--arm", "O", self.rec_id, second, "--send-audio"],
                             client=client, out=out.append)
        self.assertEqual(code, 2)
        self.assertEqual(len(client.calls), 1)
