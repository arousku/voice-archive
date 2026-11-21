"""scripts/summary_trial.py: the trial that asks a local model for items. Fictional text, a fake client.

Expected outputs are written by hand. No test reaches a network or a real Ollama (sockets are blocked).
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from voice_archive import correct, importer, records

from datetime import datetime

from .base import EET, REPO, ArchiveTestCase

spec = importlib.util.spec_from_file_location("summary_trial", REPO / "scripts" / "summary_trial.py")
trial = importlib.util.module_from_spec(spec)
spec.loader.exec_module(trial)

LATE = datetime(2026, 11, 20, 12, 0, 0, tzinfo=EET)
TEXT = "Pitää soittaa Mikalle huomenna ja ostaa maitoa kaupasta.\nMuistan kun kävimme Prahassa vuonna 2019."
GOOD_ITEM = {"type": "todo", "other_label": "", "quote": "soittaa Mikalle huomenna",
             "summary": "Soittaa Mikalle huomenna.", "unsure": False}


def answer(items=(), quality="good", **extra):
    response = {"message": {"role": "assistant", "content": json.dumps({"text_quality": quality, "items": list(items)})},
                "prompt_eval_count": 300, "done_reason": "stop"}
    response.update(extra)
    return response


class FakeClient:
    def __init__(self, response):
        self.response = response
        self.payloads = []

    def __call__(self, payload):
        self.payloads.append(payload)
        return self.response


def never(payload):
    raise AssertionError("the model must not be called")


class TrialBase(ArchiveTestCase):
    def setUp(self):
        super().setUp()
        self.make("t.mp3", b"template")
        importer.import_folder(self.archive, self.src, now=LATE)
        [self.path] = records.record_files(self.archive)
        self.rec_id = json.loads(self.path.read_text(encoding="utf-8"))["id"]
        self.set_text(TEXT)

    def set_text(self, text, with_entry=True):
        record = json.loads(self.path.read_text(encoding="utf-8"))
        record["processing"] = {"transcription": "done" if with_entry else "pending"}
        record["transcriptions"] = [{
            "id": "tr-1", "created_at": "2026-11-20T12:00:00+02:00", "engine": "dummy", "engine_version": "0",
            "model": "m", "model_sha256": "0" * 64, "device": "cpu", "compute_type": "none", "settings": {},
            "audio_sha256": record["audio"]["sha256"], "elapsed_seconds": 1.0, "text": text, "segments": []}] if with_entry else []
        self.path.write_text(json.dumps(record), encoding="utf-8")

    def run_trial(self, client, *extra, archive=True, rec_id=None):
        argv = [rec_id or self.rec_id, *extra]
        if archive:
            argv += ["--archive", str(self.root)]
        out, err = [], io.StringIO()
        with contextlib.redirect_stderr(err):
            code = trial.run(argv, client=client, out=out.append)
        return code, out, err.getvalue()


class ItemTests(TrialBase):
    def test_a_good_item_shows_summary_and_quote_and_no_check(self):
        code, out, _ = self.run_trial(FakeClient(answer([GOOD_ITEM])))
        self.assertEqual(code, 0)
        self.assertEqual(out[1:], [
            "1. [todo]",
            "   summary (machine-written): Soittaa Mikalle huomenna.",
            '   quote: "soittaa Mikalle huomenna"',
            "items 1; unsure 0; quote not in text 0; summary dropped 0"])
        self.assertTrue(out[0].startswith(f"{self.rec_id}  Transcription (machine caption) tr-1  model gemma3:12b-it-qat"))

    def test_the_full_text_is_never_printed(self):
        _, out, _ = self.run_trial(FakeClient(answer([GOOD_ITEM])))
        self.assertNotIn("ostaa maitoa", "\n".join(out))

    def test_a_quote_that_is_not_in_the_text_is_shown_with_the_reason_and_no_summary(self):
        item = {**GOOD_ITEM, "quote": "soittaa Pekalle maanantaina"}
        _, out, _ = self.run_trial(FakeClient(answer([item])))
        self.assertIn('   quote: "soittaa Pekalle maanantaina"', out)
        self.assertIn("   CHECK: quote is NOT in the text (invented?)", out)
        self.assertFalse(any("summary (machine-written)" in line for line in out))
        self.assertEqual(out[-1], "items 1; unsure 0; quote not in text 1; summary dropped 0")

    def test_a_quote_may_differ_from_the_text_in_white_space_only(self):
        item = {**GOOD_ITEM, "quote": "kaupasta. Muistan  kun", "summary": "Muisto."}
        _, out, _ = self.run_trial(FakeClient(answer([item])))  # the text has a newline there
        self.assertEqual(out[-1], "items 1; unsure 0; quote not in text 0; summary dropped 0")

    def test_the_quote_is_case_sensitive(self):
        item = {**GOOD_ITEM, "quote": "SOITTAA MIKALLE"}
        _, out, _ = self.run_trial(FakeClient(answer([item])))
        self.assertEqual(out[-1], "items 1; unsure 0; quote not in text 1; summary dropped 0")

    def test_an_empty_quote_is_a_failed_check(self):
        _, out, _ = self.run_trial(FakeClient(answer([{**GOOD_ITEM, "quote": "  "}])))
        self.assertIn("   CHECK: quote is empty", out)

    def test_a_number_in_the_summary_that_is_not_in_the_quote_drops_the_line_and_shows_the_quote(self):
        item = {**GOOD_ITEM, "summary": "Soittaa Mikalle kello 5."}
        _, out, _ = self.run_trial(FakeClient(answer([item])))
        self.assertIn('   quote: "soittaa Mikalle huomenna"', out)
        self.assertIn("   CHECK: summary line dropped: number 5 is not in the quote", out)
        self.assertFalse(any("summary (machine-written)" in line for line in out))
        self.assertEqual(out[-1], "items 1; unsure 0; quote not in text 0; summary dropped 1")

    def test_a_number_in_the_summary_that_is_in_the_quote_passes(self):
        item = {"type": "memory", "other_label": "", "quote": "Prahassa vuonna 2019",
                "summary": "Käynti Prahassa vuonna 2019.", "unsure": False}
        _, out, _ = self.run_trial(FakeClient(answer([item])))
        self.assertIn("   summary (machine-written): Käynti Prahassa vuonna 2019.", out)

    def test_a_name_that_is_not_in_the_quote_drops_the_line(self):
        item = {**GOOD_ITEM, "summary": "Soittaa Pekalle huomenna."}
        _, out, _ = self.run_trial(FakeClient(answer([item])))
        self.assertIn("   CHECK: summary line dropped: name Pekalle is not in the quote", out)

    def test_names_are_compared_on_the_first_five_letters(self):
        # the quote has Mikalle, the summary has Mikan: the first 5 letters (mikal / mikan) differ -> dropped
        _, out, _ = self.run_trial(FakeClient(answer([{**GOOD_ITEM, "summary": "Soittaa Mikan kanssa."}])))
        self.assertIn("   CHECK: summary line dropped: name Mikan is not in the quote", out)
        # Mikalta shares mikal with Mikalle -> passes
        _, out, _ = self.run_trial(FakeClient(answer([{**GOOD_ITEM, "summary": "Soittaa Mikalta."}])))
        self.assertIn("   summary (machine-written): Soittaa Mikalta.", out)

    def test_an_other_item_shows_its_label_and_an_unsure_item_says_so(self):
        item = {"type": "other", "other_label": "reseptti", "quote": "ostaa maitoa", "summary": "Maito.", "unsure": True}
        _, out, _ = self.run_trial(FakeClient(answer([item])))
        self.assertIn("1. [other: reseptti]  UNSURE", out)
        self.assertEqual(out[-1], "items 1; unsure 1; quote not in text 0; summary dropped 0")

    def test_a_good_text_with_no_items_says_so(self):
        _, out, _ = self.run_trial(FakeClient(answer([])))
        self.assertEqual(out[1], "no items (the model found nothing worth keeping)")


class UnclearTests(TrialBase):
    def test_an_unclear_reply_prints_the_fixed_line_and_ignores_items(self):
        _, out, _ = self.run_trial(FakeClient(answer([GOOD_ITEM], quality="unclear")))
        self.assertEqual(out[1:], ["text unclear, please listen", "(the model also returned 1 item(s); ignored)"])

    def test_a_record_without_a_transcription_does_not_call_the_model(self):
        self.set_text("", with_entry=False)
        code, out, _ = self.run_trial(never)
        self.assertEqual((code, out), (0, [f"{self.rec_id}  no text yet", "text unclear, please listen"]))

    def test_a_text_of_only_white_space_does_not_call_the_model(self):
        self.set_text("  \n ")
        code, out, _ = self.run_trial(never)
        self.assertEqual(out, [f"{self.rec_id}  no text yet", "text unclear, please listen"])


class SourceTests(TrialBase):
    def test_the_newest_correction_is_what_the_model_reads(self):
        correct.add_correction(self.archive, self.rec_id, "tr-1", TEXT, "Korjattu teksti: soita Mikalle.")
        client = FakeClient(answer([]))
        _, out, _ = self.run_trial(client)
        self.assertEqual(client.payloads[0]["messages"][1], {"role": "user", "content": "Korjattu teksti: soita Mikalle."})
        self.assertIn("Correction co-", out[0])

    def test_an_unknown_record_is_an_error(self):
        code, out, err = self.run_trial(never, rec_id="rec-0000000000000000")
        self.assertEqual((code, out), (2, []))
        self.assertIn("no such Record", err)

    def test_without_archive_and_without_the_environment_it_stops(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("VOICE_ARCHIVE_ROOT", None)
            code, out, err = self.run_trial(never, archive=False)
        self.assertEqual((code, out), (2, []))
        self.assertIn("no archive root", err)


class RequestTests(TrialBase):
    def test_payload_has_schema_temperature_zero_and_an_explicit_context(self):
        client = FakeClient(answer([]))
        self.run_trial(client, "--num-ctx", "6000")
        [payload] = client.payloads
        self.assertEqual(payload["model"], "gemma3:12b-it-qat")
        self.assertIs(payload["stream"], False)
        self.assertEqual(payload["format"], trial.SCHEMA)
        self.assertEqual(payload["options"], {"temperature": 0, "num_ctx": 6000})
        self.assertEqual(payload["messages"][1], {"role": "user", "content": TEXT})
        system = payload["messages"][0]["content"]
        self.assertIn("in Finnish", system)
        self.assertIn('"text_quality"', system)  # the schema is in the prompt too
        self.assertNotIn("think", payload)

    def test_qwen3_runs_without_thinking_and_lang_same_changes_the_prompt(self):
        client = FakeClient(answer([]))
        self.run_trial(client, "--model", "qwen3:14b", "--lang", "same")
        [payload] = client.payloads
        self.assertIs(payload["think"], False)
        self.assertIn("in the language of the quote", payload["messages"][0]["content"])

    def test_the_default_context_is_8192(self):
        client = FakeClient(answer([]))
        self.run_trial(client)
        self.assertEqual(client.payloads[0]["options"]["num_ctx"], 8192)

    def test_a_host_that_is_not_this_machine_is_refused_before_anything_is_sent(self):
        for host in ("http://192.168.1.20:11434", "https://127.0.0.1:11434", "http://example.com", "http://127.0.0.1.evil.net"):
            with self.subTest(host=host):
                code, out, err = self.run_trial(never, "--host", host)
                self.assertEqual((code, out), (2, []))
                self.assertIn("refused", err)

    def test_the_loopback_hosts_are_accepted(self):
        for host in ("http://127.0.0.1:11434", "http://localhost:11434/", "http://[::1]:11434"):
            with self.subTest(host=host):
                self.assertEqual(trial.check_host(host), host.rstrip("/"))

    def test_the_environment_variable_ollama_host_is_not_read(self):
        client = FakeClient(answer([]))
        with mock.patch.dict(os.environ, {"OLLAMA_HOST": "http://203.0.113.5:11434"}):
            code, _, _ = self.run_trial(client)
        self.assertEqual(code, 0)  # the fake was used; the default host passed the check

    def test_a_redirect_is_not_followed(self):
        self.assertIsNone(trial._NoRedirect().redirect_request(mock.Mock(), None, 302, "Found", {}, "http://example.com"))

    def test_no_server_gives_a_clear_message(self):
        with mock.patch.object(urllib.request.OpenerDirector, "open", side_effect=urllib.error.URLError("refused")):
            code, out, err = self.run_trial(None)
        self.assertEqual((code, out), (2, []))
        self.assertIn("cannot reach Ollama", err)
        self.assertIn("ollama serve", err)


class AnswerChecks(TrialBase):
    def test_malformed_json_prints_an_error_and_no_items(self):
        client = FakeClient({"message": {"content": '{"text_quality": "good", "items": [{"ty'}, "prompt_eval_count": 10})
        code, out, err = self.run_trial(client)
        self.assertEqual((code, out), (2, []))
        self.assertIn("not JSON", err)

    def test_an_answer_that_breaks_the_schema_prints_no_items(self):
        for content in ('{"text_quality": "good"}', '{"text_quality": "maybe", "items": []}', "[]",
                        json.dumps({"text_quality": "good", "items": [{**GOOD_ITEM, "type": "event"}]}),
                        json.dumps({"text_quality": "good", "items": [{**GOOD_ITEM, "unsure": "no"}]}),
                        json.dumps({"text_quality": "good", "items": [{"type": "todo"}]})):
            with self.subTest(content=content):
                code, out, err = self.run_trial(FakeClient({"message": {"content": content}, "prompt_eval_count": 10}))
                self.assertEqual((code, out), (2, []))
                self.assertIn("schema", err)

    def test_an_answer_without_message_content_is_an_error(self):
        code, out, err = self.run_trial(FakeClient({"error": "model not found"}))
        self.assertEqual((code, out), (2, []))
        self.assertIn("no message content", err)


class ContextWarningTests(TrialBase):
    def test_a_prompt_near_the_limit_warns_loudly(self):
        _, out, _ = self.run_trial(FakeClient(answer([], prompt_eval_count=8000)))
        self.assertEqual(out[1], "WARNING: the prompt used 8000 of 8192 tokens. The text may be CUT. "
                                 "Points may be missing. Raise --num-ctx (needs more VRAM) and run again.")

    def test_a_prompt_well_below_the_limit_does_not_warn(self):
        _, out, _ = self.run_trial(FakeClient(answer([], prompt_eval_count=7000)))
        self.assertFalse(any(line.startswith("WARNING") for line in out))

    def test_a_missing_token_count_warns(self):
        response = answer([])
        del response["prompt_eval_count"]
        _, out, _ = self.run_trial(FakeClient(response))
        self.assertIn("WARNING: Ollama gave no prompt_eval_count, so I cannot tell whether the text was cut.", out)

    def test_an_answer_stopped_at_the_length_limit_warns(self):
        _, out, _ = self.run_trial(FakeClient(answer([], done_reason="length")))
        self.assertIn("WARNING: the answer stopped at the length limit. Items may be missing.", out)

    def test_a_warning_is_kept_when_the_text_is_unclear(self):
        _, out, _ = self.run_trial(FakeClient(answer([], quality="unclear", prompt_eval_count=8100)))
        self.assertTrue(out[1].startswith("WARNING"))
        self.assertEqual(out[2], "text unclear, please listen")


class WritesNothingTests(TrialBase):
    def test_no_file_is_created_or_changed_in_the_archive_the_state_root_or_the_working_folder(self):
        work = self.tmp / "work"
        work.mkdir()
        before = (self.snapshot(self.root), self.snapshot(work), self.snapshot(self.state) if self.state.exists() else None)
        cwd = os.getcwd()
        os.chdir(work)
        try:
            self.run_trial(FakeClient(answer([GOOD_ITEM, {**GOOD_ITEM, "quote": "nothing like it"}])))
            self.run_trial(FakeClient(answer([], quality="unclear")))
        finally:
            os.chdir(cwd)
        after = (self.snapshot(self.root), self.snapshot(work), self.snapshot(self.state) if self.state.exists() else None)
        self.assertEqual(before, after)

    def test_the_script_has_no_write_calls(self):
        source = (Path(trial.__file__)).read_text(encoding="utf-8")
        for call in (".write_text(", ".write_bytes(", "open(", "atomic_write", "writer_lock"):
            with self.subTest(call=call):
                self.assertNotIn(call, source.replace("opener.open(", "").replace("response.open(", ""))
