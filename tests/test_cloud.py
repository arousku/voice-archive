"""The cloud path of `va items` (ADR 0006, slice 1c). Fictional text, a fake helper, a fake Ollama, a fake SDK.

No test makes a real send: tests/base.py makes the real helper command raise, and every helper here is
tests/fake_privatemode_helper.py or send_one.mjs with a fake `privatemode-ai` package that has no network code.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from unittest import mock

from voice_archive import cloud, correct, importer, items, records, sampling
from voice_archive.archive import ArchiveError

from .base import ArchiveTestCase
from .test_items import LATE, MEMORY, SEGMENTS, TEXT, TODO, FakeOllama, ItemsBase, answer, never

FAKE_HELPER = Path(__file__).with_name("fake_privatemode_helper.py")
REPO = Path(__file__).resolve().parents[1]
FAKE_KEY = "pm-fake-key-0123456789"


def cloud_out(found=(), quality="good", gist="phone call, shopping", tokens=(410, 95), finish="stop"):
    content = json.dumps({"text_quality": quality, "gist": gist, "items": list(found)})
    return {"attestation": "ok", "content": content, "finish_reason": finish,
            "usage": {"prompt_tokens": tokens[0], "completion_tokens": tokens[1]}}


class CloudBase(ItemsBase):
    def setUp(self):
        super().setUp()
        self.state.mkdir(parents=True, exist_ok=True)
        self.key = self.state / cloud.KEY_NAME
        self.key.write_text(FAKE_KEY + "\n", encoding="utf-8")
        self.key.chmod(0o600)
        self.capture = self.tmp / "capture.jsonl"
        self.scenarios = self.tmp / "scenarios.json"
        self.log = self.state / cloud.SEND_LOG_NAME

    def helper(self, *scenarios, kill_after=None):
        self.scenarios.write_text(json.dumps(list(scenarios)), encoding="utf-8")
        command = [sys.executable, str(FAKE_HELPER), str(self.scenarios), str(self.capture)]
        return cloud.helper_sender(self.key, 120, command, kill_after=kill_after)

    def route(self, *scenarios, kill_after=None):
        return cloud.CloudRoute("glm-5.3-flash", "none", self.helper(*scenarios, kill_after=kill_after), self.log)

    def reset(self):
        """Back to `pending` with no Items, for a loop over cases."""
        self.set_text(TEXT, SEGMENTS)
        record = self.read()
        record.pop("items_run", None)
        record["derived_items"] = []
        self.write(record)
        self.capture.unlink(missing_ok=True)
        self.lines.clear()

    def calls(self):
        if not self.capture.exists():
            return []
        return [json.loads(line) for line in self.capture.read_text(encoding="utf-8").splitlines()]

    def log_lines(self):
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]

    def run_cloud(self, route, client=never, ids=None, again=False):
        return items.run_items(self.archive, ids or [self.rec_id], again, client, notice=self.lines.append,
                               sleep=lambda s: None, cloud=route)

    def add_record(self, name="u.mp3", data=b"second"):
        self.make(name, data)
        importer.import_folder(self.archive, self.src, now=LATE)
        path = next(p for p in records.record_files(self.archive) if p != self.path)
        record = json.loads(path.read_text(encoding="utf-8"))
        record["processing"] = {"transcription": "done", "items": "pending"}
        record["transcriptions"] = [{**self.read()["transcriptions"][0], "audio_sha256": record["audio"]["sha256"]}]
        path.write_text(json.dumps(record), encoding="utf-8")
        return record["id"], path


class ConfigTests(ArchiveTestCase):
    def write(self, text):
        self.state.mkdir(parents=True, exist_ok=True)
        (self.state / cloud.CONFIG_NAME).write_text(text, encoding="utf-8")

    def test_no_file_gives_the_defaults_with_the_switch_off(self):
        config = cloud.load_config()
        self.assertEqual(config, cloud.ItemsConfig())
        self.assertIs(config.cloud, False)
        self.assertEqual((config.cloud_model, config.reasoning, config.local_model, config.ollama_host,
                          config.timeout_seconds),
                         ("glm-5.3-flash", "none", "qwen3:14b", "http://127.0.0.1:11434", 120))

    def test_a_full_file_is_read(self):
        self.write('cloud = true\ncloud_model = "m2"\nreasoning = "max"\nlocal_model = "gemma4:12b"\n'
                   'ollama_host = "http://localhost:11500"\ntimeout_seconds = 60\n')
        self.assertEqual(cloud.load_config(), cloud.ItemsConfig(True, "m2", "max", "gemma4:12b",
                                                                "http://localhost:11500", 60))

    def test_bad_files_are_errors(self):
        for text, message in (
                ("clod = true\n", "unknown key 'clod'"),
                ('cloud = "yes"\n', "cloud must be a bool"),
                ("cloud = 1\n", "cloud must be a bool"),
                ("timeout_seconds = true\n", "timeout_seconds must be a int"),
                ('timeout_seconds = "120"\n', "timeout_seconds must be a int"),
                ("timeout_seconds = 0\n", "timeout_seconds must be 1 to 3600"),
                ('reasoning = "huge"\n', "reasoning must be one of"),
                ('cloud_model = " "\n', "cloud_model must not be empty"),
                ("temperature = 0.0\n", "unknown key 'temperature'"),
                ('ollama_host = "http://203.0.113.5:11434"\n', "not a local Ollama"),
                ("cloud = \n", "not valid TOML")):
            self.write(text)
            with self.assertRaises(ArchiveError, msg=text) as caught:
                cloud.load_config()
            self.assertIn(message, str(caught.exception), text)

    def test_the_switch_off_needs_no_key_and_gives_no_route(self):
        self.assertIsNone(cloud.route(cloud.ItemsConfig()))


class KeyAndLogTests(ArchiveTestCase):
    def setUp(self):
        super().setUp()
        self.state.mkdir(parents=True, exist_ok=True)
        self.key = self.state / cloud.KEY_NAME

    def test_a_missing_key_stops_the_cloud_run(self):
        with self.assertRaises(ArchiveError) as caught:
            cloud.route(cloud.ItemsConfig(cloud=True))
        self.assertIn("is missing; no Record was sent", str(caught.exception))

    def test_a_key_with_group_or_other_bits_stops_the_run(self):
        self.key.write_text(FAKE_KEY, encoding="utf-8")
        for mode in (0o640, 0o604, 0o644):
            self.key.chmod(mode)
            with self.assertRaises(ArchiveError) as caught:
                cloud.check_key()
            self.assertIn("chmod 600", str(caught.exception))
            self.assertNotIn(FAKE_KEY, str(caught.exception))

    def test_an_empty_key_stops_the_run(self):
        self.key.write_text("", encoding="utf-8")
        self.key.chmod(0o600)
        with self.assertRaises(ArchiveError):
            cloud.check_key()

    def test_a_good_key_passes(self):
        self.key.write_text(FAKE_KEY, encoding="utf-8")
        self.key.chmod(0o600)
        self.assertEqual(cloud.check_key(), self.key)

    def test_a_send_log_with_a_wrong_mode_stops_the_run(self):
        log = self.state / cloud.SEND_LOG_NAME
        log.write_text("", encoding="utf-8")
        log.chmod(0o644)
        with self.assertRaises(ArchiveError):
            cloud.check_send_log()
        with self.assertRaises(ArchiveError):
            cloud.append_send(log, {"record": "rec-x"})
        self.assertEqual(log.read_text(encoding="utf-8"), "")

    def test_the_send_log_is_created_with_mode_600(self):
        log = self.state / "sub" / cloud.SEND_LOG_NAME
        cloud.append_send(log, {"record": "rec-x"})
        cloud.append_send(log, {"record": "rec-y"})
        self.assertEqual(log.stat().st_mode & 0o777, 0o600)
        self.assertEqual([json.loads(x)["record"] for x in log.read_text().splitlines()], ["rec-x", "rec-y"])


class SenderTests(CloudBase):
    PAYLOAD = {"model": "glm-5.3-flash", "messages": [{"role": "user", "content": "Ostetaan maitoa."}]}

    def test_a_good_answer(self):
        result = self.helper({"stdout": cloud_out([TODO])})(self.PAYLOAD)
        self.assertEqual((result.tokens_in, result.tokens_out, result.attestation, result.finish_reason),
                         (410, 95, "ok", "stop"))
        self.assertEqual(json.loads(result.content)["items"], [TODO])
        [call] = self.calls()
        self.assertEqual(call["argv"], [str(self.key), "120"])
        self.assertEqual(call["stdin"], self.PAYLOAD)

    def test_each_exit_code_has_its_kind_and_the_stderr_body_is_never_kept(self):
        for code, kind, attestation in ((3, "offline", "unknown"), (4, "attestation", "failed"),
                                        (5, "timeout", "ok"), (6, "api", "ok"), (7, "setup", "unknown"),
                                        (1, "other", "unknown"), (139, "other", "unknown")):
            stdout = {"attestation": "ok"} if attestation == "ok" else ""
            send = self.helper({"exit": code, "stdout": stdout, "stderr": "Ostetaan maitoa body"})
            with self.assertRaises(cloud.CloudError, msg=code) as caught:
                send(self.PAYLOAD)
            self.assertEqual((caught.exception.kind, caught.exception.attestation), (kind, attestation), code)
            self.assertNotIn("maitoa", str(caught.exception))

    def test_a_helper_that_hangs_is_killed_as_a_timeout(self):
        send = self.helper({"sleep": 30, "stdout": cloud_out()}, kill_after=1)
        start = time.monotonic()
        with self.assertRaises(cloud.CloudError) as caught:
            send(self.PAYLOAD)
        self.assertEqual(caught.exception.kind, "timeout")
        self.assertLess(time.monotonic() - start, 10)

    def test_a_missing_node_is_a_setup_failure(self):
        send = cloud.helper_sender(self.key, 120, [str(self.tmp / "no-such-node")])
        with self.assertRaises(cloud.CloudError) as caught:
            send(self.PAYLOAD)
        self.assertEqual(caught.exception.kind, "setup")

    def test_python_kills_the_helper_ten_seconds_after_its_own_timeout(self):
        with mock.patch.object(cloud.subprocess, "run", side_effect=cloud.subprocess.TimeoutExpired("x", 1)) as run:
            with self.assertRaises(cloud.CloudError):
                cloud.helper_sender(self.key, 120, ["x"])(self.PAYLOAD)
        self.assertEqual(run.call_args.kwargs["timeout"], 130)
        self.assertEqual(run.call_args.kwargs["stderr"], subprocess.DEVNULL)


class CloudRunTests(CloudBase):
    def test_a_cloud_answer_is_stored_as_cloud_and_done(self):
        [outcome] = self.run_cloud(self.route({"stdout": cloud_out([TODO, MEMORY])}))
        self.assertEqual((outcome.status, outcome.where, outcome.items), ("done", "cloud", 2))
        record = self.read()
        self.assertEqual(record["processing"]["items"], "done")
        run = record["items_run"]
        self.assertEqual((run["where"], run["model"], run["reasoning"], run["temperature"]),
                         ("cloud", "glm-5.3-flash", "none", 0.2))
        self.assertEqual(len(record["derived_items"]), 2)
        self.assertEqual(self.lines, [f"{self.rec_id}  cloud glm-5.3-flash  items 2  dropped span 0 line 0  "
                                      "tokens 410/95"])
        records.validate_record(record)

    def test_the_payload_has_five_keys_temperature_0_2_and_the_notes_schema(self):
        self.run_cloud(self.route({"stdout": cloud_out()}))
        [call] = self.calls()
        payload = call["stdin"]
        self.assertEqual(sorted(payload), ["messages", "model", "reasoning_effort", "response_format", "temperature"])
        self.assertEqual((payload["model"], payload["reasoning_effort"], payload["temperature"]),
                         ("glm-5.3-flash", "none", 0.2))
        self.assertEqual(payload["response_format"]["json_schema"]["schema"], items.SCHEMA)
        self.assertEqual(payload["messages"], items.build_messages(TEXT))

    def test_the_messages_hold_no_record_id_date_time_file_name_correction_or_key(self):
        correct.add_correction(self.archive, self.rec_id, "tr-1", TEXT, "Mulle sopii, moi Pekka.", "")
        self.run_cloud(self.route({"stdout": cloud_out()}))
        sent = json.dumps(self.calls()[0]["stdin"], ensure_ascii=False)
        record = self.read()
        for secret in (self.rec_id, record["audio"]["sha256"], record["audio"]["relative_path"], "t.mp3",
                       record["sources"][0]["imported_at"][:10], "2026-11-20", "2026", "12:00",
                       "Pekka", "Mulle sopii", FAKE_KEY, str(self.key)):
            self.assertNotIn(secret, sent)

    def test_the_send_log_has_one_line_with_counts_and_no_text_or_key(self):
        self.run_cloud(self.route({"stdout": cloud_out([TODO])}))
        [line] = self.log_lines()
        self.assertEqual(set(line), {"at", "record", "model", "reasoning", "tokens_in", "tokens_out", "attestation",
                                     "error"})
        self.assertEqual((line["record"], line["model"], line["reasoning"], line["tokens_in"], line["tokens_out"],
                          line["attestation"], line["error"]),
                         (self.rec_id, "glm-5.3-flash", "none", 410, 95, "ok", None))
        raw = self.log.read_text(encoding="utf-8")
        for word in ("Mikalle", "maitoa", "phone call", FAKE_KEY):
            self.assertNotIn(word, raw)
        self.assertEqual(self.log.stat().st_mode & 0o777, 0o600)

    def test_offline_sends_this_record_and_the_rest_of_the_run_local(self):
        second, second_path = self.add_record()
        outcomes = self.run_cloud(self.route({"exit": 3}), client=FakeOllama(answer([TODO])),
                                  ids=[self.rec_id, second])
        self.assertEqual([(o.status, o.where, o.retry_cloud) for o in outcomes],
                         [("done", "local", True), ("done", "local", True)])
        self.assertEqual(len(self.calls()), 1)  # the second Record never tried the cloud
        self.assertEqual(self.read()["processing"]["items"], "retry_cloud")
        self.assertEqual(json.loads(second_path.read_text())["processing"]["items"], "retry_cloud")
        [line] = self.log_lines()
        self.assertEqual((line["error"], line["attestation"], line["tokens_in"]), ("offline", "unknown", None))
        self.assertIn("Cloud offline; no more cloud attempts in this run.", self.lines)
        self.assertIn(f"{self.rec_id}  local qwen3:14b (retry cloud)  items 1  dropped span 0 line 0  tokens 300/80",
                      self.lines)
        records.validate_record(self.read())

    def test_each_run_failure_falls_back_for_the_rest_of_the_run(self):
        for code, kind in ((4, "attestation"), (5, "timeout"), (6, "api"), (7, "setup"), (1, "other")):
            self.reset()
            [outcome] = self.run_cloud(self.route({"exit": code}), client=FakeOllama(answer([])))
            self.assertEqual((outcome.status, outcome.where, outcome.retry_cloud), ("done", "local", True), code)
            self.assertEqual(self.log_lines()[-1]["error"], kind)

    def test_a_failed_attestation_warns_and_logs_failed(self):
        self.run_cloud(self.route({"exit": 4}), client=FakeOllama(answer([])))
        self.assertIn("WARNING: Privatemode attestation failed; not retried.", self.lines)
        self.assertEqual(self.log_lines()[0]["attestation"], "failed")

    def test_a_bad_answer_sends_only_this_record_local(self):
        second, _ = self.add_record()
        route = self.route({"stdout": {**cloud_out(), "content": "{not json"}}, {"stdout": cloud_out([MEMORY])})
        outcomes = self.run_cloud(route, client=FakeOllama(answer([TODO])), ids=[self.rec_id, second])
        self.assertEqual([(o.where, o.retry_cloud) for o in outcomes], [("local", True), ("cloud", False)])
        self.assertEqual(len(self.calls()), 2)
        self.assertEqual([(x["error"], x["attestation"]) for x in self.log_lines()],
                         [("bad_answer", "ok"), (None, "ok")])
        self.assertIn(f"Cloud answer not usable for {self.rec_id}.", self.lines)

    def test_a_cut_or_empty_cloud_answer_is_a_bad_answer(self):
        for out in (cloud_out(finish="length"), {**cloud_out(), "content": None},
                    {**cloud_out(), "content": json.dumps({"items": []})}):
            self.reset()
            [outcome] = self.run_cloud(self.route({"stdout": out}), client=FakeOllama(answer([])))
            self.assertEqual((outcome.status, outcome.where), ("done", "local"))
            self.assertEqual(self.log_lines()[-1]["error"], "bad_answer")

    def test_a_local_record_never_goes_to_the_cloud_and_is_done(self):
        record = self.read()
        record["processing"]["items_local"] = True
        self.write(record)
        [outcome] = self.run_cloud(self.route({"stdout": cloud_out()}), client=FakeOllama(answer([TODO])))
        self.assertEqual((outcome.status, outcome.where, outcome.retry_cloud), ("done", "local", False))
        self.assertEqual(self.calls(), [])
        self.assertFalse(self.log.exists())
        self.assertEqual(self.read()["processing"]["items"], "done")

    def test_cloud_down_and_ollama_down_leave_the_record_pending(self):
        [outcome] = self.run_cloud(self.route({"exit": 3}),
                                   client=FakeOllama(error=items.ItemsError("cannot reach Ollama")))
        self.assertEqual(outcome.status, "pending")
        record = self.read()
        self.assertEqual((record["processing"]["items"], record["derived_items"]), ("pending", []))
        self.assertEqual(len(self.log_lines()), 1)

    def test_the_switch_off_never_calls_the_helper_and_writes_no_log(self):
        [outcome] = items.run_items(self.archive, [self.rec_id], False, FakeOllama(answer([TODO])),
                                    notice=self.lines.append, sleep=lambda s: None)
        self.assertEqual((outcome.where, outcome.retry_cloud), ("local", False))
        self.assertEqual(self.read()["processing"]["items"], "done")
        self.assertFalse(self.log.exists())

    def test_an_empty_text_needs_no_send_and_is_done(self):
        self.set_text("  ")
        [outcome] = self.run_cloud(self.route({"stdout": cloud_out()}))
        self.assertEqual((outcome.status, outcome.retry_cloud), ("done", False))
        self.assertEqual(self.calls(), [])

    def test_an_interrupt_during_the_send_still_logs_the_attempt(self):
        def interrupted(payload):
            raise KeyboardInterrupt
        route = cloud.CloudRoute("glm-5.3-flash", "none", interrupted, self.log)
        with self.assertRaises(KeyboardInterrupt):
            self.run_cloud(route)
        self.assertEqual(self.log_lines()[0]["error"], "interrupted")
        self.assertEqual(self.read()["processing"]["items"], "pending")


class RetryCloudTests(CloudBase):
    def make_retry(self):
        self.run_cloud(self.route({"exit": 3}), client=FakeOllama(answer([TODO])))
        self.assertEqual(self.read()["processing"]["items"], "retry_cloud")
        self.capture.unlink()

    def test_select_pending_picks_retry_cloud_only_with_the_switch_on(self):
        self.make_retry()
        self.assertEqual(items.select_pending(self.archive), [])
        self.assertEqual(items.select_pending(self.archive, cloud_on=True), [self.rec_id])

    def test_select_pending_leaves_out_a_retry_cloud_record_with_a_decided_item(self):
        # ADR 0007 Q5: run_items skips it, so selecting it would skip it again on every run.
        self.make_retry()
        record = self.read()
        record["derived_items"][0]["decision"] = "accepted"
        self.write(record)
        self.assertEqual(items.select_pending(self.archive, cloud_on=True), [])
        record["derived_items"][0]["decision"] = "open"
        self.write(record)
        self.assertEqual(items.select_pending(self.archive, cloud_on=True), [self.rec_id])

    def test_a_cloud_rerun_replaces_the_local_items(self):
        self.make_retry()
        [outcome] = self.run_cloud(self.route({"stdout": cloud_out([MEMORY])}))
        self.assertEqual((outcome.status, outcome.where), ("done", "cloud"))
        record = self.read()
        self.assertEqual((record["processing"]["items"], record["derived_items"][0]["type"]), ("done", "memory"))

    def test_failed_retry_keeps_current_local_items_without_running_ollama(self):
        self.make_retry()
        before = self.path.read_bytes()
        [outcome] = self.run_cloud(self.route({"exit": 3}), client=never)
        self.assertEqual(outcome.status, "pending")
        self.assertIn("existing local Items kept", outcome.detail)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(len(self.calls()), 1)

    def test_unclear_cloud_result_keeps_a_good_local_result(self):
        self.make_retry()
        before = self.path.read_bytes()
        [outcome] = self.run_cloud(self.route({"stdout": cloud_out(quality="unclear")}), client=never)
        self.assertEqual(outcome.status, "pending")
        self.assertIn("marked the Transcription unclear", outcome.detail)
        self.assertEqual(self.path.read_bytes(), before)

    def test_the_switch_off_skips_a_retry_cloud_record(self):
        self.make_retry()
        [outcome] = items.run_items(self.archive, [self.rec_id], False, never, notice=self.lines.append)
        self.assertEqual((outcome.status, outcome.detail), ("skipped", "Items already done"))

    def test_a_retry_cloud_record_with_a_decided_item_is_skipped(self):
        self.make_retry()
        record = self.read()
        record["derived_items"][0]["decision"] = "keep"
        self.write(record)
        [outcome] = self.run_cloud(self.route({"stdout": cloud_out([MEMORY])}))
        self.assertEqual((outcome.status, outcome.detail), ("skipped", "an Item has a decision; Items kept"))
        self.assertEqual(self.calls(), [])


class CloudCliTests(CloudBase):
    def config(self, text="cloud = true\n"):
        (self.state / cloud.CONFIG_NAME).write_text(text, encoding="utf-8")

    def cli(self, *args, client=never, scenarios=({"stdout": cloud_out([TODO])},)):
        self.scenarios.write_text(json.dumps(list(scenarios)), encoding="utf-8")
        command = [sys.executable, str(FAKE_HELPER), str(self.scenarios), str(self.capture)]
        with mock.patch.object(items, "ollama_client", return_value=client), \
                mock.patch.object(cloud, "default_helper_command", return_value=command):
            return self.run_cli("items", *args, "--archive", str(self.root))

    def test_the_default_is_local_with_no_send(self):
        code, out, _ = self.cli("--pending", client=FakeOllama(answer([TODO])))
        self.assertEqual(code, 0)
        self.assertIn("1 Record(s), local model qwen3:14b", out)
        self.assertEqual(self.calls(), [])
        self.assertFalse(self.log.exists())

    def test_a_cloud_run_prints_counts_and_never_text_or_key(self):
        self.config()
        code, out, err = self.cli("--pending")
        self.assertEqual(code, 0, err)
        self.assertIn("1 Record(s), cloud glm-5.3-flash (reasoning none), fallback local model qwen3:14b", out)
        self.assertIn(f"{self.rec_id}  cloud glm-5.3-flash  items 1  dropped span 0 line 0  tokens 410/95", out)
        for word in ("Mikalle", "soittaa", "maitoa", "phone call", FAKE_KEY):
            self.assertNotIn(word, out + err)
        self.assertEqual(len(self.log_lines()), 1)

    def test_a_missing_or_open_key_stops_before_any_send(self):
        self.config()
        self.key.chmod(0o644)
        code, _, err = self.cli("--pending")
        self.assertEqual(code, 2)
        self.assertIn("chmod 600", err)
        self.key.unlink()
        code, _, err = self.cli("--pending")
        self.assertEqual(code, 2)
        self.assertIn("no Record was sent", err)
        self.assertEqual(self.calls(), [])
        self.assertEqual(self.read()["processing"]["items"], "pending")

    def test_a_send_log_with_a_wrong_mode_stops_before_any_send(self):
        self.config()
        self.log.write_text("", encoding="utf-8")
        self.log.chmod(0o640)
        code, _, err = self.cli("--pending")
        self.assertEqual(code, 2)
        self.assertEqual(self.calls(), [])

    def test_a_bad_items_toml_is_exit_2(self):
        self.config("cloud = yes\n")
        code, _, err = self.cli("--pending")
        self.assertEqual(code, 2)
        self.assertIn("not valid TOML", err)

    def test_pending_with_the_switch_on_picks_retry_cloud(self):
        self.config()
        self.cli("--pending", client=FakeOllama(answer([TODO])), scenarios=({"exit": 3},))
        self.assertEqual(self.read()["processing"]["items"], "retry_cloud")
        code, out, _ = self.cli("--pending", scenarios=({"stdout": cloud_out([MEMORY])},))
        self.assertEqual(code, 0)
        self.assertIn(f"{self.rec_id}  cloud glm-5.3-flash", out)
        self.assertEqual(self.read()["processing"]["items"], "done")

    def test_cloud_only_replaces_an_existing_local_result_after_success(self):
        self.cli("--pending", client=FakeOllama(answer([TODO])))
        self.config()
        code, out, _ = self.cli("--again", "--cloud-only", self.rec_id,
                                scenarios=({"stdout": cloud_out([MEMORY])},))
        self.assertEqual(code, 0)
        self.assertIn("cloud glm-5.3-flash", out)
        self.assertEqual(self.read()["derived_items"][0]["type"], "memory")

    def test_cloud_only_failure_or_disabled_cloud_keeps_the_local_result(self):
        self.cli("--pending", client=FakeOllama(answer([TODO])))
        before = self.path.read_bytes()
        code, _, err = self.cli("--again", "--cloud-only", self.rec_id)
        self.assertEqual(code, 2)
        self.assertIn("requires cloud = true", err)
        self.assertEqual(self.calls(), [])
        self.config()
        code, out, _ = self.cli("--again", "--cloud-only", self.rec_id, scenarios=({"exit": 3},))
        self.assertEqual(code, 1)
        self.assertIn("existing local Items kept", out)
        self.assertEqual(len(self.calls()), 1)
        self.assertEqual(self.path.read_bytes(), before)

    def test_cloud_only_refuses_reviewed_or_local_only_records_before_sending(self):
        self.cli("--pending", client=FakeOllama(answer([TODO])))
        self.config()
        record = self.read()
        record["derived_items"][0]["decision"] = "accepted"
        self.write(record)
        code, out, _ = self.cli("--again", "--cloud-only", self.rec_id)
        self.assertEqual(code, 1)
        self.assertIn("an Item has a decision", out)
        record["derived_items"][0]["decision"] = "open"
        record["processing"]["items_local"] = True
        self.write(record)
        code, out, _ = self.cli("--again", "--cloud-only", self.rec_id)
        self.assertEqual(code, 1)
        self.assertIn("needs an eligible local result", out)
        self.assertEqual(self.calls(), [])

    def test_cloud_only_refuses_a_record_in_the_test_sample(self):
        self.cli("--pending", client=FakeOllama(answer([TODO])))
        self.config()
        folder = sampling.labels_folder(self.archive)
        folder.mkdir()
        (folder / sampling.FILE_NAME).write_text(
            json.dumps({"id": self.rec_id, "group": "test"}) + "\n", encoding="utf-8")
        code, _, err = self.cli("--again", "--cloud-only", self.rec_id)
        self.assertEqual(code, 2)
        self.assertIn("Record is in the test sample", err)
        self.assertEqual(self.calls(), [])

    def test_cloud_only_rechecks_the_local_flag_after_preparing_the_request(self):
        self.cli("--pending", client=FakeOllama(answer([TODO])))
        self.config()
        messages = items.build_messages

        def place_local_flag(*args):
            record = self.read()
            record["processing"]["items_local"] = True
            self.write(record)
            return messages(*args)

        with mock.patch.object(items, "build_messages", side_effect=place_local_flag):
            code, out, _ = self.cli("--again", "--cloud-only", self.rec_id)
        self.assertEqual(code, 1)
        self.assertIn("Record changed before cloud send", out)
        self.assertEqual(self.calls(), [])

    def test_the_local_model_and_host_come_from_items_toml(self):
        self.config('local_model = "gemma4:12b"\nollama_host = "http://localhost:11500"\n')
        with mock.patch.object(items, "ollama_client", return_value=FakeOllama(answer([]))) as factory:
            code, out, _ = self.run_cli("items", "--pending", "--archive", str(self.root))
        self.assertEqual(code, 0)
        factory.assert_called_once_with("http://localhost:11500")
        self.assertIn("local gemma4:12b", out)


NODE = shutil.which("node")
FAKE_SDK = """
class OpenAIError extends Error {}
class APIError extends OpenAIError {}
class APIConnectionError extends APIError {}
class APIConnectionTimeoutError extends APIConnectionError {}
const mode = process.env.FAKE_PM;
export class PrivatemodeAI {
  constructor(options) {
    this.options = options;
    this.chat = { completions: { create: (request) => this.create(request) } };
  }
  async verify() {
    if (mode === 'hang') return new Promise(() => {});
    if (mode === 'verify_fail') throw new Error('Ostetaan maitoa: attestation body');
    if (mode === 'verify_offline') { const e = new TypeError('fetch failed'); e.cause = { code: 'ENOTFOUND' }; throw e; }
    return { manifest: {} };
  }
  async create(request) {
    const { maxRetries, timeout } = this.options.openAIOptions;
    (await import('node:fs')).writeFileSync(process.env.FAKE_PM_CAPTURE,
      JSON.stringify({ request, maxRetries, timeout, hasKey: this.options.apiKey === 'pm-fake-key-0123456789' }));
    if (mode === 'chat_timeout') throw new APIConnectionTimeoutError('Ostetaan maitoa');
    if (mode === 'chat_conn') throw new APIConnectionError('Ostetaan maitoa');
    if (mode === 'chat_api') throw new APIError('Ostetaan maitoa');
    if (mode === 'chat_plain') throw new Error('Ostetaan maitoa');
    return { choices: [{ message: { content: '{"ok": true}' }, finish_reason: 'stop' }],
             usage: { prompt_tokens: 11, completion_tokens: 7 } };
  }
}
"""


@__import__("unittest").skipIf(NODE is None, "node is not installed")
class NodeHelperTests(CloudBase):
    """send_one.mjs itself, with a fake `privatemode-ai` package next to a copy of it. No network code runs."""

    def setUp(self):
        super().setUp()
        self.dir = self.tmp / "helper"
        package = self.dir / "node_modules" / "privatemode-ai"
        package.mkdir(parents=True)
        shutil.copy(REPO / "node" / "privatemode" / "send_one.mjs", self.dir)
        (package / "package.json").write_text('{"name": "privatemode-ai", "type": "module", "main": "index.js"}')
        (package / "index.js").write_text(FAKE_SDK)
        self.sdk_capture = self.tmp / "sdk.json"

    def node(self, mode="ok", payload=None, timeout="120", key=None):
        payload = payload if payload is not None else {
            "model": "glm-5.3-flash", "messages": [{"role": "user", "content": "Ostetaan maitoa."}],
            "reasoning_effort": "none", "temperature": 0.2, "response_format": {"type": "json_object"},
            "record_id": "rec-should-not-go"}
        env = {**os.environ, "FAKE_PM": mode, "FAKE_PM_CAPTURE": str(self.sdk_capture)}
        done = subprocess.run([NODE, str(self.dir / "send_one.mjs"), str(key or self.key), timeout],
                              input=json.dumps(payload).encode(), capture_output=True, env=env, timeout=60)
        return done.returncode, done.stdout.decode(), done.stderr.decode()

    def test_a_good_send_prints_one_json_line_and_sends_only_five_keys(self):
        code, out, err = self.node()
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(json.loads(out), {"attestation": "ok", "content": '{"ok": true}', "finish_reason": "stop",
                                           "usage": {"prompt_tokens": 11, "completion_tokens": 7}})
        sdk = json.loads(self.sdk_capture.read_text())
        self.assertEqual(sorted(sdk["request"]),
                         ["messages", "model", "reasoning_effort", "response_format", "temperature"])
        self.assertEqual((sdk["maxRetries"], sdk["timeout"], sdk["hasKey"]), (0, 120000, True))

    def test_each_failure_has_its_exit_code_and_one_word_on_stderr(self):
        for mode, code, kind, attestation in (
                ("verify_fail", 4, "attestation", "unknown"), ("verify_offline", 3, "offline", "unknown"),
                ("chat_timeout", 5, "timeout", "ok"), ("chat_conn", 3, "offline", "ok"),
                ("chat_api", 6, "api", "ok"), ("chat_plain", 6, "api", "ok")):
            got, out, err = self.node(mode)
            self.assertEqual((got, err), (code, kind + "\n"), mode)
            self.assertEqual(json.loads(out), {"attestation": attestation}, mode)
            self.assertNotIn("maitoa", out + err)

    def test_a_hanging_verify_ends_as_a_timeout(self):
        code, out, err = self.node("hang", timeout="1")
        self.assertEqual((code, err), (5, "timeout\n"))

    def test_setup_problems_exit_7_before_any_send(self):
        self.key.chmod(0o644)
        self.assertEqual(self.node()[:3:2], (7, "setup\n"))
        self.key.chmod(0o600)
        self.assertEqual(self.node(payload={"messages": []})[:3:2], (7, "setup\n"))
        shutil.rmtree(self.dir / "node_modules")
        self.assertEqual(self.node()[:3:2], (7, "setup\n"))
        self.assertFalse(self.sdk_capture.exists())

    def test_python_and_node_agree_on_a_good_answer(self):
        command = [NODE, str(self.dir / "send_one.mjs")]
        with mock.patch.dict(os.environ, {"FAKE_PM": "ok", "FAKE_PM_CAPTURE": str(self.sdk_capture)}):
            result = cloud.helper_sender(self.key, 120, command)({"model": "m", "messages": []})
        self.assertEqual((result.content, result.tokens_in, result.tokens_out, result.attestation),
                         ('{"ok": true}', 11, 7, "ok"))
