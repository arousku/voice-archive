"""Fictional markers across the Items CLI, both helpers, retries and diagnostics (#57)."""

import json
import sys
from unittest import mock

from voice_archive import cloud, correct, items, local

from .test_cloud import FAKE_HELPER, FAKE_KEY, cloud_out
from .test_items import FakeOllama, answer
from .test_todo_pass import PassBase

TEXT = "Zorvella saw VioletMarker at the station."
MATCH = "MatchedMarker"
PRIVATE = ("CorrectionMarker", "UnusedMarker", FAKE_KEY)
ECHO = "ResponseMarker"


class PrivacyRoutes(PassBase):
    def setUp(self):
        super().setUp()
        self.set_text(TEXT)
        correct.add_correction(self.archive, self.rec_id, "tr-1", TEXT, "CorrectionMarker", "")
        names = self.root / "name-list.txt"
        names.write_text("Zorvella: MatchedMarker\nBlimbrin: UnusedMarker\n", encoding="utf-8")
        names.chmod(0o600)
        self.client = FakeOllama(answer(gist=ECHO))

    def pending(self, config, *scenarios):
        (self.state / cloud.CONFIG_NAME).write_text(config, encoding="utf-8")
        self.scenarios.write_text(json.dumps(scenarios), encoding="utf-8")
        command = [sys.executable, str(FAKE_HELPER), str(self.scenarios), str(self.capture)]
        with mock.patch.object(cloud, "default_helper_command", return_value=command), \
                mock.patch.object(items, "ollama_client", return_value=self.client):
            code, out, err = self.run_cli("items", "--pending", "--archive", str(self.root))
        self.assertEqual(code, 0, out + err)
        diagnostics = out + err + (self.log.read_text(encoding="utf-8") if self.log.exists() else "")
        diagnostics += (self.root / "history" / "changes.jsonl").read_text(encoding="utf-8")
        for marker in (*PRIVATE, MATCH, "VioletMarker", "Zorvella", ECHO, "OtherTextMarker", "OtherFileMarker"):
            self.assertNotIn(marker, diagnostics)

    def check_payload(self, payload):
        body = json.dumps(payload)
        self.assertIn(TEXT, body)
        self.assertIn(MATCH, body)
        for marker in (*PRIVATE, self.rec_id, self.read()["audio"]["sha256"], "t.mp3", ECHO):
            self.assertNotIn(marker, body)

    def test_pass_switch_alone_cannot_send(self):
        self.pending("todo_pass = true")
        self.assertEqual(self.calls(), [])
        self.assertFalse(self.log.exists())
        [request] = self.client.payloads
        self.check_payload(request)

    def test_marking_local_before_pending_cancels_the_failed_pass_retry(self):
        self.failed_pass()
        before = self.log_lines()
        self.assertEqual(len(before), 2)
        local.set_local(self.archive, [self.rec_id])
        self.pending("cloud = true\ntodo_pass = true")
        self.assertEqual(self.calls(), [])
        self.assertEqual(self.log_lines(), before)
        self.assertNotIn("todo_pass", self.read()["processing"])
        self.assertEqual(self.client.payloads, [])

    def test_only_eligible_record_reaches_both_cloud_calls_in_mixed_batch(self):
        other, path = self.add_record("OtherFileMarker.mp3")
        record = json.loads(path.read_text(encoding="utf-8"))
        record["transcriptions"][0]["text"] = "OtherTextMarker"
        path.write_text(json.dumps(record), encoding="utf-8")
        local.set_local(self.archive, [other])
        self.pending("cloud = true\ntodo_pass = true", {"stdout": cloud_out(gist=ECHO)})
        self.assertEqual(self.models(), [("glm-5.3-flash", "none"), ("glm-5.3", "low")])
        self.assertEqual([line["record"] for line in self.log_lines()], [self.rec_id, self.rec_id])
        for call in self.calls():
            self.check_payload(call["stdin"])
            for marker in (other, "OtherFileMarker", "OtherTextMarker"):
                self.assertNotIn(marker, json.dumps(call))
        [request] = self.client.payloads
        self.assertIn("OtherTextMarker", json.dumps(request))
        self.assertNotIn(MATCH, json.dumps(request))

    def test_bad_reply_does_not_echo_and_local_flag_cancels_cloud_retry(self):
        echo = " ".join((TEXT, MATCH, ECHO, FAKE_KEY))
        self.pending("cloud = true\ntodo_pass = true",
                     {"stdout": {"attestation": "ok", "content": echo}, "stderr": echo})
        self.assertEqual(self.models(), [("glm-5.3-flash", "none")])
        self.assertEqual(self.log_lines()[0]["error"], "bad_answer")
        self.assertEqual(self.read()["processing"]["items"], "retry_cloud")
        [request] = self.client.payloads
        self.check_payload(request)
        local.set_local(self.archive, [self.rec_id])
        self.pending("cloud = true\ntodo_pass = true")
        self.assertEqual(len(self.calls()), 1)
        self.assertEqual(len(self.log_lines()), 1)
        self.assertEqual(self.read()["processing"]["items"], "done")
