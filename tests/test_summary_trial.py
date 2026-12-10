"""scripts/summary_trial.py: the trial that asks a local model for items. Fictional text, a fake client.

Expected outputs are written by hand. No test reaches a network or a real Ollama (sockets are blocked).
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import unittest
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
GOOD_ITEM = {"type": "todo", "other_name": "", "span": "soittaa Mikalle huomenna",
             "summary": "Soittaa Mikalle huomenna.", "unsure": False}


def answer(items=(), quality="good", gist="A short gist.", **extra):
    response = {"message": {"role": "assistant",
                            "content": json.dumps({"text_quality": quality, "gist": gist, "items": list(items)})},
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

    def set_text(self, text, with_entry=True, segments=()):
        record = json.loads(self.path.read_text(encoding="utf-8"))
        record["processing"] = {"transcription": "done" if with_entry else "pending", "items": "pending"}
        record["transcriptions"] = [{
            "id": "tr-1", "created_at": "2026-11-20T12:00:00+02:00", "engine": "dummy", "engine_version": "0",
            "model": "m", "model_sha256": "0" * 64, "device": "cpu", "compute_type": "none", "settings": {},
            "audio_sha256": record["audio"]["sha256"], "elapsed_seconds": 1.0, "text": text,
            "segments": [dict(s) for s in segments]}] if with_entry else []
        self.path.write_text(json.dumps(record), encoding="utf-8")

    def run_trial(self, client, *extra, archive=True, rec_id=None, default_run=False):
        """Old tests pin the test-option path (`--prompt a2b`). `default_run=True` sends no `--prompt` (slice C)."""
        argv = [rec_id or self.rec_id, *extra]
        if not default_run and "--prompt" not in extra:
            argv += ["--prompt", "a2b"]
        if archive:
            argv += ["--archive", str(self.root)]
        out, err = [], io.StringIO()
        with contextlib.redirect_stderr(err):
            code = trial.run(argv, client=client, out=out.append)
        return code, out, err.getvalue()


class ItemTests(TrialBase):
    def test_a_good_item_shows_summary_and_span_and_no_check(self):
        code, out, _ = self.run_trial(FakeClient(answer([GOOD_ITEM])))
        self.assertEqual(code, 0)
        self.assertEqual(out[1:], [
            "gist (machine-written): A short gist.",
            "1. [todo]",
            "   summary (machine-written): Soittaa Mikalle huomenna.",
            '   span: "soittaa Mikalle huomenna"',
            "items 1; unsure 0; span not in text 0; summary dropped 0; merged 0"])
        self.assertTrue(out[0].startswith(f"{self.rec_id}  Transcription (machine caption) tr-1  model qwen3:14b"))

    def test_the_full_text_is_never_printed(self):
        _, out, _ = self.run_trial(FakeClient(answer([GOOD_ITEM])))
        self.assertNotIn("ostaa maitoa", "\n".join(out))

    def test_a_span_that_is_not_in_the_text_is_shown_with_the_reason_and_no_summary(self):
        item = {**GOOD_ITEM, "span": "soittaa Pekalle maanantaina"}
        _, out, _ = self.run_trial(FakeClient(answer([item])))
        self.assertIn('   span: "soittaa Pekalle maanantaina"', out)
        self.assertIn("   CHECK: span is NOT in the text (invented?)", out)
        self.assertFalse(any("summary (machine-written)" in line for line in out))
        self.assertEqual(out[-1], "items 1; unsure 0; span not in text 1; summary dropped 0; merged 0")

    def test_a_span_may_differ_from_the_text_in_white_space_only(self):
        item = {**GOOD_ITEM, "span": "kaupasta. Muistan  kun", "summary": "Muisto."}
        _, out, _ = self.run_trial(FakeClient(answer([item])))  # the text has a newline there
        self.assertEqual(out[-1], "items 1; unsure 0; span not in text 0; summary dropped 0; merged 0")

    def test_the_span_check_ignores_case_but_not_words(self):  # slice C: case-insensitive on every run
        item = {**GOOD_ITEM, "span": "SOITTAA MIKALLE", "summary": "Soittaa Mikalle."}
        _, out, _ = self.run_trial(FakeClient(answer([item])))
        self.assertEqual(out[-1], "items 1; unsure 0; span not in text 0; summary dropped 0; merged 0")
        item = {**GOOD_ITEM, "span": "SOITTAA PEKALLE"}
        _, out, _ = self.run_trial(FakeClient(answer([item])))
        self.assertEqual(out[-1], "items 1; unsure 0; span not in text 1; summary dropped 0; merged 0")

    def test_an_empty_span_is_a_failed_check(self):
        _, out, _ = self.run_trial(FakeClient(answer([{**GOOD_ITEM, "span": "  "}])))
        self.assertIn("   CHECK: span is empty", out)

    def test_a_number_in_the_summary_that_is_not_in_the_span_drops_the_line_and_shows_the_span(self):
        item = {**GOOD_ITEM, "summary": "Soittaa Mikalle 5 kertaa."}
        _, out, _ = self.run_trial(FakeClient(answer([item])))
        self.assertIn('   span: "soittaa Mikalle huomenna"', out)
        self.assertIn("   CHECK: summary line dropped: number 5 is not in the span", out)
        self.assertFalse(any("summary (machine-written)" in line for line in out))
        self.assertEqual(out[-1], "items 1; unsure 0; span not in text 0; summary dropped 1; merged 0")

    def test_a_number_in_the_summary_that_is_in_the_span_passes(self):
        item = {"type": "memory", "other_name": "", "span": "Prahassa vuonna 2019",
                "summary": "Käynti Prahassa vuonna 2019.", "unsure": False}
        _, out, _ = self.run_trial(FakeClient(answer([item])))
        self.assertIn("   summary (machine-written): Käynti Prahassa vuonna 2019.", out)

    def test_a_name_that_is_not_in_the_span_drops_the_line(self):
        item = {**GOOD_ITEM, "summary": "Soittaa Pekalle huomenna."}
        _, out, _ = self.run_trial(FakeClient(answer([item])))
        self.assertIn("   CHECK: summary line dropped: name Pekalle is not in the span", out)

    def test_names_are_compared_on_the_first_five_letters(self):
        # the span has Mikalle, the summary has Mikan: the first 5 letters (mikal / mikan) differ -> dropped
        _, out, _ = self.run_trial(FakeClient(answer([{**GOOD_ITEM, "summary": "Soittaa Mikan kanssa."}])))
        self.assertIn("   CHECK: summary line dropped: name Mikan is not in the span", out)
        # Mikalta shares mikal with Mikalle -> passes
        _, out, _ = self.run_trial(FakeClient(answer([{**GOOD_ITEM, "summary": "Soittaa Mikalta."}])))
        self.assertIn("   summary (machine-written): Soittaa Mikalta.", out)

    def test_an_other_item_shows_its_label_and_an_unsure_item_says_so(self):
        item = {"type": "other", "other_name": "reseptti", "span": "ostaa maitoa", "summary": "Maito.", "unsure": True}
        _, out, _ = self.run_trial(FakeClient(answer([item])))
        self.assertIn("1. [other: reseptti]  UNSURE", out)
        self.assertEqual(out[-1], "items 1; unsure 1; span not in text 0; summary dropped 0; merged 0")

    def test_a_good_text_with_no_items_says_so(self):
        _, out, _ = self.run_trial(FakeClient(answer([])))
        self.assertEqual(out[1:], ["gist (machine-written): A short gist.",
                                   "no items (the model found nothing worth keeping)",
                                   "items 0; unsure 0; span not in text 0; summary dropped 0; merged 0"])


class UnclearTests(TrialBase):
    def test_an_unclear_reply_prints_the_fixed_line_and_ignores_items(self):
        _, out, _ = self.run_trial(FakeClient(answer([GOOD_ITEM], quality="unclear")))
        self.assertEqual(out[1:], ["text unclear, please listen", "(the model also returned a gist or items; ignored)"])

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
        self.run_trial(client, "--num-ctx", "6000", "--model", "gemma3:12b-it-qat")
        [payload] = client.payloads
        self.assertEqual(payload["model"], "gemma3:12b-it-qat")
        self.assertIs(payload["stream"], False)
        self.assertEqual(payload["format"], trial.SCHEMA)
        self.assertEqual(payload["options"], {"temperature": 0, "num_ctx": 6000})
        self.assertEqual(payload["messages"][1], {"role": "user", "content": TEXT})
        system = payload["messages"][0]["content"]
        self.assertIn("in English", system)
        self.assertIn('"text_quality"', system)  # the schema is in the prompt too
        self.assertNotIn("think", payload)

    def test_the_default_model_is_qwen3_without_thinking(self):
        client = FakeClient(answer([]))
        self.run_trial(client)
        [payload] = client.payloads
        self.assertEqual(payload["model"], "qwen3:14b")
        self.assertIs(payload["think"], False)

    def test_gemma4_gets_think_false_because_it_thinks_by_default(self):
        client = FakeClient(answer([]))
        self.run_trial(client, "--model", "gemma4:12b-it-qat")
        self.assertIs(client.payloads[0]["think"], False)

    def test_the_lang_option_is_gone_for_every_value(self):
        for value in ("fi", "en", "same"):
            with self.subTest(value=value), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                trial.run([self.rec_id, "--archive", str(self.root), "--lang", value], client=never, out=print)

    def test_the_header_names_no_language_and_the_prompt_asks_for_english(self):
        client = FakeClient(answer([]))
        _, out, _ = self.run_trial(client)
        self.assertNotIn("summary language", out[0])
        system = client.payloads[0]["messages"][0]["content"]
        self.assertIn("one line in English", system)
        self.assertNotIn("Finnish.", system.split("Rules:")[1])  # no instruction to write in Finnish

    def test_the_prompt_is_the_a2b_prompt_with_english_fixed(self):
        # A3 added rules for memo, memory, todo and unsure; the re-run was worse (22 against 14 items on the hard
        # clips). The prompt went back. A change needs a new test set (Correction text), not a guess on 10 clips.
        system = trial.build_payload(TEXT, "qwen3:14b", 8192, prompt_name="a2b")["messages"][0]["content"]
        self.assertIn("one line in English", system)
        self.assertIn("Missing an\n   item is better than inventing one.", system)
        self.assertIn('4. If a part is garbled or you are not sure, set "unsure" to true for that item.', system)
        self.assertNotIn("A question is never a todo", system)  # code enforces it (see QuestionTodoTests)
        self.assertNotIn("Do not guess the meaning", system)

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
        client = FakeClient({"message": {"content": '{"text_quality": "good", "gist": "x", "items": [{"ty'}, "prompt_eval_count": 10})
        code, out, err = self.run_trial(client)
        self.assertEqual((code, out), (2, []))
        self.assertIn("not JSON", err)

    def test_an_answer_that_breaks_the_schema_prints_no_items(self):
        for content in ('{"text_quality": "good"}', '{"text_quality": "maybe", "items": []}', "[]",
                        json.dumps({"text_quality": "good", "gist": "x", "items": [{**GOOD_ITEM, "type": "event"}]}),
                        json.dumps({"text_quality": "good", "gist": "x", "items": [{**GOOD_ITEM, "unsure": "no"}]}),
                        json.dumps({"text_quality": "good", "gist": "x", "items": [{"type": "todo"}]}),
                        json.dumps({"text_quality": "good", "items": []})):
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
    """Without --name-list. The --name-list report is pinned in NameListRunTests."""

    def test_no_file_is_created_or_changed_in_the_archive_the_state_root_or_the_working_folder(self):
        work = self.tmp / "work"
        work.mkdir()
        before = (self.snapshot(self.root), self.snapshot(work), self.snapshot(self.state) if self.state.exists() else None)
        cwd = os.getcwd()
        os.chdir(work)
        try:
            self.run_trial(FakeClient(answer([GOOD_ITEM, {**GOOD_ITEM, "span": "nothing like it"}])))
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
        self.assertEqual(source.count("write_report("), 1)  # the --name-list report is the only file


def seg(start, end, logprob, silence, text="x"):
    return {"start": start, "end": end, "text": text, "avg_logprob": logprob, "no_speech_prob": silence}


class GistTests(TrialBase):
    def test_a_gist_is_shown_marked_machine_written(self):
        _, out, _ = self.run_trial(FakeClient(answer([], gist="The speaker plans a call.")))
        self.assertEqual(out[1], "gist (machine-written): The speaker plans a call.")

    def test_a_gist_with_a_number_that_is_not_in_the_text_is_dropped_with_the_reason(self):
        _, out, _ = self.run_trial(FakeClient(answer([], gist="The speaker calls at 5.")))
        self.assertEqual(out[1], "CHECK: gist line dropped: number 5 is not in the text")

    def test_a_gist_with_a_name_that_is_not_in_the_text_is_dropped(self):
        _, out, _ = self.run_trial(FakeClient(answer([], gist="The speaker calls Pekka.")))
        self.assertEqual(out[1], "CHECK: gist line dropped: name Pekka is not in the text")

    def test_a_gist_may_use_a_year_and_a_name_from_the_whole_text(self):
        _, out, _ = self.run_trial(FakeClient(answer([], gist="A call to Mikalle and a trip to Prahassa in 2019.")))
        self.assertEqual(out[1], "gist (machine-written): A call to Mikalle and a trip to Prahassa in 2019.")

    def test_an_empty_gist_on_a_good_text_is_said(self):
        _, out, _ = self.run_trial(FakeClient(answer([], gist=" ")))
        self.assertEqual(out[1], "gist: (none)")


class GuardTests(TrialBase):
    def problems(self, summary, span):
        return trial.guard_problems(summary, span)

    def test_a_capital_after_a_full_stop_is_not_a_name(self):
        self.assertEqual(self.problems("He plans a call. Yes, it will be fine.", "soittaa huomenna"), [])

    def test_a_language_adjective_is_not_a_name(self):
        self.assertEqual(self.problems("A Finnish note and a Czech note.", "puhe"), [])

    def test_a_translated_holiday_name_is_compared_by_meaning(self):
        self.assertEqual(self.problems("A plan for Christmas.", "tehdä suunnitelma jouluksi"), [])
        self.assertEqual(self.problems("Christmas gifts.", "joululahjat"), [])
        self.assertEqual(self.problems("Easter and Midsummer.", "pääsiäisenä ja juhannuksena"), [])
        self.assertEqual(self.problems("Visit on Halloween.", "halloween on pian"), [])

    def test_an_invented_or_wrong_holiday_is_still_flagged(self):
        self.assertEqual(self.problems("A plan for Christmas.", "tehdä suunnitelma"), ["holiday name Christmas is not in the span"])
        self.assertEqual(self.problems("A plan for Easter.", "tehdä suunnitelma jouluksi"), ["holiday name Easter is not in the span"])

    def test_the_month_joulukuu_is_a_month_and_not_the_holiday(self):
        self.assertEqual(self.problems("Meeting in December.", "tapaaminen joulukuussa"), [])
        self.assertEqual(self.problems("A plan for Christmas.", "tapaaminen joulukuussa"), ["holiday name Christmas is not in the span"])

    def test_a_day_in_the_summary_needs_the_same_day_in_the_span_in_either_language(self):
        self.assertEqual(self.problems("Call Mika on Monday.", "soittaa Mikalle"), ["date Monday is not in the span"])
        self.assertEqual(self.problems("Call Mika on Monday.", "soita Mikalle maanantaina"), [])
        self.assertEqual(self.problems("Call Mika on Monday.", "soita Mikalle tiistaina"), ["date Monday is not in the span"])
        self.assertEqual(self.problems("Soita maanantaina.", "call on Monday"), [])

    def test_a_month_needs_the_same_month_and_the_verb_may_is_not_a_month(self):
        self.assertEqual(self.problems("A trip in May.", "matka toukokuussa"), [])
        self.assertEqual(self.problems("A trip in May.", "matka kesäkuussa"), ["date May is not in the span"])
        self.assertEqual(self.problems("He may call.", "soittaa"), [])

    def test_a_time_word_needs_its_own_in_the_span(self):
        self.assertEqual(self.problems("He calls tomorrow.", "soittaa huomenna"), [])
        self.assertEqual(self.problems("He calls tomorrow.", "soittaa"), ["time word tomorrow is not in the span"])
        self.assertEqual(self.problems("He calls today.", "soittaa huomenna"), ["time word today is not in the span"])
        self.assertEqual(self.problems("Menee kello viideltä.", "menee viideltä"), ["time word kello is not in the span"])

    def test_the_invented_o_clock_of_the_real_trial_is_caught_and_the_number_alone_passes(self):
        self.assertEqual(self.problems("They go at eight o'clock.", "Mennäänpä kasiin."),
                         ["time word clock is not in the span"])
        self.assertEqual(self.problems("They go at eight.", "Mennäänpä kasiin."), [])

    def test_a_capital_in_the_middle_that_is_not_in_the_span_is_a_name(self):
        self.assertEqual(self.problems("He calls Pekka.", "soittaa Mikalle"), ["name Pekka is not in the span"])

    def test_a_single_capital_letter_is_not_a_name(self):
        self.assertEqual(self.problems("Then I call.", "soittaa"), [])

    def test_number_words_are_compared_by_value_across_the_languages(self):
        self.assertEqual(self.problems("They go at eight.", "Mennäänpä kasiin."), [])
        self.assertEqual(self.problems("They go at 8.", "Mennäänpä kasiin."), [])
        self.assertEqual(self.problems("They go at eight.", "Mennään tuolla."), ["number eight is not in the span"])
        self.assertEqual(self.problems("He waits two days.", "odottaa kolme päivää"), ["number two is not in the span"])

    def test_a_finnish_number_word_in_the_summary_needs_its_value_in_the_span(self):
        self.assertEqual(self.problems("Tulee kahdeksalta.", "tulee kello 8"), [])
        self.assertEqual(self.problems("Tulee kahdeksalta.", "tulee kello 9"), ["number kahdeksalta is not in the span"])

    def test_illative_and_partitive_number_forms_give_their_value(self):
        cases = {"kahteen": 2, "viiteen": 5, "viittä": 5, "kuuteen": 6, "kuutta": 6, "yhteen": 1}
        for word, value in cases.items():
            with self.subTest(word=word):
                self.assertEqual(trial._word_key(word), ("number", value))
        self.assertEqual(self.problems("They leave at six.", "lähdetään kuuteen mennessä"), [])

    def test_common_is_not_a_number(self):
        self.assertIsNone(trial._word_key("yhteinen"))

    def test_harbour_is_not_a_number(self):
        self.assertEqual(self.problems("Menee satamaan.", "menee ulos"), [])

    def test_the_word_one_is_not_checked(self):
        self.assertEqual(self.problems("No one came.", "ei tullut ketään"), [])


class ThinkAndPromptTests(TrialBase):
    def thinking_answer(self, thinking="SECRET-THOUGHT about the plan"):
        response = answer([GOOD_ITEM])
        response["message"]["thinking"] = thinking
        return response

    def test_think_is_off_by_default_and_the_default_header_has_no_extra_tags(self):
        correct.add_correction(self.archive, self.rec_id, "tr-1", TEXT, C_TEXT)  # a default run calls the model only on a Correction
        client = FakeClient(answer([GOOD_ITEM]))
        _, out, _ = self.run_trial(client, default_run=True)
        self.assertIs(client.payloads[0]["think"], False)
        self.assertTrue(out[0].endswith("gate skipped (Correction)"))

    def test_think_sends_think_true_and_shows_only_the_length_of_the_thinking(self):
        client = FakeClient(self.thinking_answer())
        _, out, err = self.run_trial(client, "--think")
        self.assertIs(client.payloads[0]["think"], True)
        self.assertTrue(out[0].endswith(f"gate not applied (no numbers)  prompt a2b  think on, {len('SECRET-THOUGHT about the plan')} thinking chars"))
        self.assertNotIn("SECRET-THOUGHT", "\n".join(out) + err)

    def test_the_thinking_text_is_never_printed_even_when_the_answer_is_bad(self):
        response = self.thinking_answer()
        response["message"]["content"] = "not json SECRET-THOUGHT"
        out, err = [], io.StringIO()
        with contextlib.redirect_stderr(err):
            trial.run([self.rec_id, "--archive", str(self.root), "--think", "--prompt", "a2b"], client=FakeClient(response), out=out.append)
        self.assertNotIn("SECRET-THOUGHT", "\n".join(out) + err.getvalue())

    def test_think_with_no_thinking_returned_says_so(self):
        client = FakeClient(answer([GOOD_ITEM]))
        _, out, _ = self.run_trial(client, "--think")
        self.assertTrue(out[0].endswith("think on, NO thinking returned"))

    def test_think_is_refused_for_a_model_without_the_switch_before_anything_is_sent(self):
        _, out, err = self.run_trial(never, "--think", "--model", "gemma3:12b-it-qat")
        self.assertIn("--think works only with a qwen3 or gemma4 model", err)

    def test_the_grouped_prompt_adds_one_positive_rule_and_nothing_else_changes(self):
        default = trial.build_payload(TEXT, "qwen3:14b", 8192, prompt_name="a2b")["messages"][0]["content"]
        grouped = trial.build_payload(TEXT, "qwen3:14b", 8192, prompt_name="grouped")["messages"][0]["content"]
        self.assertIn("One story or one topic is one item", grouped)
        self.assertNotIn("One story or one topic", default)
        self.assertEqual(grouped.replace("   One story or one topic is one item: put all its sentences in one item, with one span that holds\n"
                                         "   them all.\n", ""), default)
        self.assertNotIn("Do not", grouped.split("One story or one topic")[1].split("\n")[1])  # positive wording only

    def test_the_prompt_option_picks_the_variant_and_the_header_names_it(self):
        client = FakeClient(answer([GOOD_ITEM]))
        _, out, _ = self.run_trial(client, "--prompt", "grouped")
        self.assertIn("One story or one topic is one item", client.payloads[0]["messages"][0]["content"])
        self.assertTrue(out[0].endswith("gate not applied (no numbers)  prompt grouped"))

    def test_an_unknown_prompt_variant_is_refused(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            trial.run([self.rec_id, "--archive", str(self.root), "--prompt", "nope"], client=never, out=print)

    def test_think_and_grouped_together_show_both_tags_in_a_fixed_order(self):
        _, out, _ = self.run_trial(FakeClient(self.thinking_answer("abc")), "--think", "--prompt", "grouped")
        self.assertTrue(out[0].endswith("gate not applied (no numbers)  prompt grouped  think on, 3 thinking chars"))


class BadAnswerTests(TrialBase):
    def second_record(self):
        self.make("u.mp3", b"second template")
        importer.import_folder(self.archive, self.src, now=LATE)
        paths = [p for p in records.record_files(self.archive) if p != self.path]
        other = json.loads(paths[0].read_text(encoding="utf-8"))["id"]
        return paths[0], other

    def test_a_cut_answer_on_one_clip_does_not_stop_the_next_clip_and_the_exit_code_is_2(self):
        path, other = self.second_record()
        record = json.loads(path.read_text(encoding="utf-8"))
        record["processing"] = {"transcription": "done", "items": "pending"}
        record["transcriptions"] = [{
            "id": "tr-2", "created_at": "2026-11-20T12:00:00+02:00", "engine": "dummy", "engine_version": "0",
            "model": "m", "model_sha256": "0" * 64, "device": "cpu", "compute_type": "none", "settings": {},
            "audio_sha256": record["audio"]["sha256"], "elapsed_seconds": 1.0, "text": TEXT, "segments": []}]
        path.write_text(json.dumps(record), encoding="utf-8")
        cut = {"message": {"role": "assistant", "content": '{"text_quality": "good", "gist": "A gi'},
               "prompt_eval_count": 8000, "done_reason": "length"}
        responses = [cut, answer([GOOD_ITEM])]

        class Seq:
            def __call__(self, payload):
                return responses.pop(0)

        out, err = [], io.StringIO()
        with contextlib.redirect_stderr(err):
            code = trial.run([self.rec_id, other, "--archive", str(self.root), "--think", "--prompt", "a2b"], client=Seq(), out=out.append)
        self.assertEqual(code, 2)
        self.assertIn(f"{self.rec_id}: the model's answer is not JSON", err.getvalue())
        self.assertTrue(any("the answer stopped at the length limit" in line for line in out))
        self.assertTrue(any("the prompt used 8000 of 8192 tokens" in line for line in out))
        self.assertTrue(any(line.startswith(other) for line in out))  # the second clip ran
        self.assertNotIn("A gi", "\n".join(out) + err.getvalue())  # no model content is printed


class QuestionTodoTests(TrialBase):
    ASK = "Pitääkö soittaa Mikalle huomenna?"

    def question_item(self, **extra):
        return {"type": "todo", "other_name": "", "span": "Pitääkö soittaa Mikalle huomenna?",
                "summary": "Soittaa Mikalle huomenna.", "unsure": False, **extra}

    def test_a_todo_whose_span_has_a_question_mark_is_shown_as_not_a_todo_with_the_reason(self):
        self.set_text(self.ASK)
        _, out, _ = self.run_trial(FakeClient(answer([self.question_item()])))
        self.assertIn("1. [NOT a todo: question]", out)
        self.assertIn("   CHECK: todo from a question: a question is not a todo", out)
        self.assertIn('   span: "Pitääkö soittaa Mikalle huomenna?"', out)  # shown, not dropped
        self.assertNotIn("1. [todo]", out)
        self.assertEqual(out[-1], "items 1; unsure 0; span not in text 0; summary dropped 0; merged 0; "
                                  "todo from a question 1")

    def test_a_question_mark_anywhere_in_the_span_counts_and_the_full_width_mark_too(self):
        self.set_text("Ostetaan maitoa. Mitähän? Soitetaan Mikalle.")
        item = self.question_item(span="Ostetaan maitoa. Mitähän?", summary="Ostetaan maitoa.")
        _, out, _ = self.run_trial(FakeClient(answer([item])))
        self.assertIn("1. [NOT a todo: question]", out)
        self.set_text("Mitä？ Soitetaan Mikalle.")
        item = self.question_item(span="Mitä？ Soitetaan Mikalle.", summary="Soitetaan Mikalle.")
        _, out, _ = self.run_trial(FakeClient(answer([item])))
        self.assertIn("1. [NOT a todo: question]", out)

    def test_a_memo_or_memory_with_a_question_mark_is_not_touched(self):
        self.set_text(self.ASK)
        for kind in ("memo", "memory"):
            _, out, _ = self.run_trial(FakeClient(answer([self.question_item(type=kind)])))
            self.assertIn(f"1. [{kind}]", out)
            self.assertFalse(any("todo from a question" in line for line in out))

    def test_a_todo_without_a_question_mark_is_unchanged_and_the_footer_has_no_question_count(self):
        _, out, _ = self.run_trial(FakeClient(answer([GOOD_ITEM])))
        self.assertIn("1. [todo]", out)
        self.assertEqual(out[-1], "items 1; unsure 0; span not in text 0; summary dropped 0; merged 0")


# Slice A6: plant one known fault in an otherwise clean, realistic answer and check that the guards flag exactly
# that item. A clean run alone can mean a blind rule. Fictional text; the summaries are in English as the prompt asks.
PLANT_TEXT = ("Huomenna kello kuusi pitää viedä Ainon pyörä korjaamoon.\n"
              "Muistan kun juhannuksena 2021 kävimme Tampereella mökillä kolmen päivän ajan.\n"
              "Ehkä voisin kirjoittaa pienen tarinan siitä talvesta.")
PLANT_ITEMS = (
    {"type": "todo", "other_name": "", "unsure": False,
     "span": "Huomenna kello kuusi pitää viedä Ainon pyörä korjaamoon.",
     "summary": "Take Aino's bike to the repair shop tomorrow at six o'clock."},
    {"type": "memory", "other_name": "", "unsure": False,
     "span": "Muistan kun juhannuksena 2021 kävimme Tampereella mökillä kolmen päivän ajan.",
     "summary": "Three days at a cottage near Tampere at Midsummer 2021."},
    {"type": "memo", "other_name": "", "unsure": False,
     "span": "Ehkä voisin kirjoittaa pienen tarinan siitä talvesta.",
     "summary": "An idea to write a short story about that winter."},
)
PLANT_GIST = "A bike repair, a Midsummer memory and a story idea."


class PlantedFaultTests(TrialBase):
    def problems_after(self, index, **change):
        items = [dict(item) for item in PLANT_ITEMS]
        items[index].update(change)
        kept, merged = trial.check_items(items, PLANT_TEXT)
        self.assertEqual((len(kept), merged), (3, 0))
        return [item["problems"] for item in kept]

    def assert_only(self, index, expected, **change):
        problems = self.problems_after(index, **change)
        self.assertEqual(problems[index], expected)
        self.assertEqual([p for i, p in enumerate(problems) if i != index], [[], []])

    def test_the_clean_answer_passes_every_guard(self):
        self.assertEqual(self.problems_after(0), [[], [], []])
        self.assertEqual(trial.guard_problems(PLANT_GIST, PLANT_TEXT, where="text"), [])

    def test_the_clean_answer_end_to_end_shows_every_summary(self):
        self.set_text(PLANT_TEXT)
        _, out, _ = self.run_trial(FakeClient(answer(PLANT_ITEMS, gist=PLANT_GIST)))
        self.assertEqual(out[1], f"gist (machine-written): {PLANT_GIST}")
        self.assertEqual(out[-1], "items 3; unsure 0; span not in text 0; summary dropped 0; merged 0")

    def test_a_span_with_dropped_words_is_flagged(self):
        self.assert_only(0, ["span is NOT in the text (invented?)"],
                         span="Huomenna pitää viedä Ainon pyörä korjaamoon.")

    def test_a_span_in_other_words_is_flagged(self):
        self.assert_only(2, ["span is NOT in the text (invented?)"],
                         span="Voisin kirjoittaa tarinan talvesta.")

    def test_a_wrong_hour_is_flagged(self):
        self.assert_only(0, ["summary line dropped: number seven is not in the span"],
                         summary="Take Aino's bike to the repair shop tomorrow at seven o'clock.")

    def test_a_wrong_time_word_is_flagged(self):
        self.assert_only(0, ["summary line dropped: time word today is not in the span"],
                         summary="Take Aino's bike to the repair shop today at six o'clock.")

    def test_an_invented_day_is_flagged(self):
        self.assert_only(0, ["summary line dropped: date Friday is not in the span"],
                         summary="Take Aino's bike to the repair shop on Friday at six o'clock.")

    def test_a_wrong_person_is_flagged(self):
        self.assert_only(0, ["summary line dropped: name Eino is not in the span"],
                         summary="Take Eino's bike to the repair shop tomorrow at six o'clock.")

    def test_a_wrong_year_is_flagged(self):
        self.assert_only(1, ["summary line dropped: number 2012 is not in the span"],
                         summary="Three days at a cottage near Tampere at Midsummer 2012.")

    def test_a_wrong_count_is_flagged(self):
        self.assert_only(1, ["summary line dropped: number Four is not in the span"],
                         summary="Four days at a cottage near Tampere at Midsummer 2021.")

    def test_a_wrong_holiday_is_flagged(self):
        self.assert_only(1, ["summary line dropped: holiday name Easter is not in the span"],
                         summary="Three days at a cottage near Tampere at Easter 2021.")

    def test_a_wrong_place_is_flagged(self):
        self.assert_only(1, ["summary line dropped: name Turku is not in the span"],
                         summary="Three days at a cottage near Turku at Midsummer 2021.")

    def test_a_fact_from_another_item_is_flagged_because_each_summary_is_checked_against_its_own_span(self):
        self.assert_only(2, ["summary line dropped: name Tampere is not in the span"],
                         summary="An idea to write a short story about the Tampere winter.")

    def test_a_gist_with_an_invented_place_is_flagged(self):
        self.assertEqual(trial.guard_problems("A bike repair and a Midsummer memory from Oulu.", PLANT_TEXT, where="text"),
                         ["name Oulu is not in the text"])

    def test_every_fault_at_once_is_counted_end_to_end(self):
        items = [dict(item) for item in PLANT_ITEMS]
        items[0]["summary"] = "Take Aino's bike to the repair shop today at six o'clock."
        items[1]["summary"] = "Three days at a cottage near Turku at Midsummer 2021."
        items[2]["span"] = "Voisin kirjoittaa tarinan talvesta."
        self.set_text(PLANT_TEXT)
        _, out, _ = self.run_trial(FakeClient(answer(items, gist="A memory from Oulu.")))
        self.assertEqual(out[1], "CHECK: gist line dropped: name Oulu is not in the text")
        self.assertEqual(out[-1], "items 3; unsure 0; span not in text 1; summary dropped 2; merged 0")
        self.assertFalse(any("summary (machine-written)" in line for line in out))

    # Known gaps, pinned so that a change in the guards is noticed. Each of these is wrong but passes.
    # If a guard starts to catch one, move it above as a flagged fault.

    def test_known_gap_a_wrong_common_noun_passes(self):
        # pyörä is a bike, not a car: no guard compares common nouns (the A5 wrongly translated noun).
        self.assertEqual(self.problems_after(0, summary="Take Aino's car to the repair shop tomorrow at six o'clock."),
                         [[], [], []])

    def test_known_gap_a_reversed_meaning_passes(self):
        self.assertEqual(self.problems_after(0, summary="Do not take Aino's bike to the repair shop tomorrow at six o'clock."),
                         [[], [], []])

    def test_known_gap_a_wrong_name_at_the_start_of_a_sentence_passes(self):
        self.assertEqual(self.problems_after(0, summary="Eino takes the bike to the repair shop tomorrow at six o'clock."),
                         [[], [], []])

    def test_known_gap_a_wrong_time_phrase_without_a_time_word_passes(self):
        self.assertEqual(self.problems_after(0, summary="Take Aino's bike to the repair shop next week."), [[], [], []])

    def test_known_gap_a_wrong_type_passes(self):
        # The memo is a maybe, not a task: the guards check facts, not the type (only a question in a todo is caught).
        self.assertEqual(self.problems_after(2, type="todo"), [[], [], []])

    def test_eve_is_on_the_holiday_allowlist(self):  # was a known gap until the guard fix (LOG 2026-12-01 Q3)
        self.assertEqual(self.problems_after(1, summary="Three days at a cottage near Tampere on Midsummer Eve 2021."),
                         [[], [], []])


# Fictional Name list. The words in the notes occur nowhere else, so a leak is visible.
LIST_WORDS = ["Aino", "Pekka", "mummi", "Ann", "Pikku-Myy"]
NOTE_MARKS = ("zebranote", "walrusnote", "otternote", "lynxnote", "moosenote")
LIST_FILE = "".join(f"{word}: {mark} {{x}}\n" for word, mark in zip(LIST_WORDS, NOTE_MARKS))


def flags(summary, source, where="span"):
    return trial.guard_problems(summary, source, where, LIST_WORDS)


class NameListGuardTests(unittest.TestCase):
    """One planted fault per new guard rule. Expected messages written by hand."""

    def test_a_lower_case_list_word_that_is_not_in_the_span_is_flagged(self):
        self.assertEqual(flags("Remember to call mummi.", "Pitää soittaa kotiin."),
                         ["list name mummi is not in the span"])

    def test_a_list_word_at_the_start_of_a_sentence_is_flagged(self):
        self.assertEqual(flags("Aino needs new boots.", "Lapsi tarvitsee saappaat."),
                         ["list name Aino is not in the span"])

    def test_a_list_word_in_any_case_is_flagged(self):
        self.assertEqual(flags("Boots for AINO.", "Saappaat."), ["list name AINO is not in the span"])

    def test_a_possessive_list_word_is_flagged(self):
        self.assertEqual(flags("Buy Aino's boots.", "Saappaat."), ["list name Aino is not in the span"])

    def test_a_base_form_passes_for_a_gradated_form_in_the_span(self):
        self.assertEqual(flags("Pekka gets the car.", "Pekan auto pitää hakea."), [])

    def test_a_wrong_person_with_a_similar_start_is_flagged(self):
        self.assertEqual(flags("Pekka gets the car.", "Penan auto pitää hakea."),
                         ["list name Pekka is not in the span"])

    def test_a_hyphenated_list_word_is_one_word(self):
        self.assertEqual(flags("Feed Pikku-Myy.", "Ruoki Pikku-Myylle."), [])
        self.assertEqual(flags("Feed Pikku-Myy.", "Ruoki kissa."), ["list name Pikku-Myy is not in the span"])

    def test_a_short_list_word_inside_an_english_word_is_not_flagged(self):
        self.assertEqual(flags("The annual plan was announced.", "Suunnitelma."), [])

    def test_a_gist_says_text_as_its_source(self):
        self.assertEqual(flags("A note about mummi.", "Muistiinpano.", where="text"),
                         ["list name mummi is not in the text"])

    def test_a_name_that_is_not_on_the_list_keeps_the_five_letter_rule(self):
        self.assertEqual(flags("A call to Eino.", "Soita Ainolle."), ["name Eino is not in the span"])
        self.assertEqual(flags("Eino calls.", "Soita."), [])  # the pinned known gap, unchanged for other names

    def test_without_a_list_the_guard_is_as_before(self):
        self.assertEqual(trial.guard_problems("Aino calls mummi.", "Soita."), [])
        self.assertEqual(trial.guard_problems("Pekka gets the car.", "Pekan auto."), [])  # sentence start
        # Since the guard fix (LOG 2026-12-01 Q3) a name also passes in an inflected form, as in Name list matching.
        self.assertEqual(trial.guard_problems("The car for Pekka.", "Pekan auto."), [])
        self.assertEqual(trial.guard_problems("The car for Pekka.", "Penan auto."), ["name Pekka is not in the span"])


class GuardFixTests(unittest.TestCase):
    """Guard fix (LOG 2026-12-01, grilling Q3). Fictional names; one rule per test, expected values by hand."""

    def problems(self, summary, span):
        return trial.guard_problems(summary, span)

    def test_a_name_passes_in_an_inflected_form_in_any_case(self):
        self.assertEqual(self.problems("The car for Pekka.", "pekan auto"), [])
        self.assertEqual(self.problems("A gift for Lotta.", "lahja lotalle"), [])

    def test_a_name_passes_for_a_d_to_t_form_in_the_span(self):
        # Kide: Kiteen. Neither the 5-letter start nor the kk/pp/tt forms of Name list matching catch it.
        self.assertEqual(self.problems("Change the seat of Kide.", "vaihtaa se Kiteen turvaistuin"), [])
        self.assertEqual(self.problems("Change the seat of Kide.", "vaihtaa se kiteen turvaistuin"), [])

    def test_a_different_name_is_still_flagged(self):
        # Q2: a different name is a change. Lotte is not a form of the word in the span.
        self.assertEqual(self.problems("A reminder to Lotte.", "Muistutan lotailta asiasta."),
                         ["name Lotte is not in the span"])
        self.assertEqual(self.problems("A reminder to Kide.", "Muistutan Kalle asiasta."),
                         ["name Kide is not in the span"])

    def test_an_acronym_of_two_to_four_capitals_is_skipped(self):
        self.assertEqual(self.problems("Finish the AI feature.", "tekoälyfeature valmiiksi"), [])
        self.assertEqual(self.problems("Ask the HR team and NATO.", "kysy"), [])

    def test_five_capitals_or_a_mixed_word_is_still_a_name(self):
        self.assertEqual(self.problems("Ask the UNICX team.", "kysy"), ["name UNICX is not in the span"])
        self.assertEqual(self.problems("Ask the Ai team.", "kysy"), ["name Ai is not in the span"])

    def test_holiday_words_are_not_names(self):
        self.assertEqual(self.problems("A card for Father's Day.", "kortti isänpäivänä"), [])
        self.assertEqual(self.problems("Party on New Year's Eve.", "juhlat"), [])

    def test_a_holiday_word_does_not_hide_a_wrong_family_word(self):
        self.assertEqual(self.problems("A card for Mother's Day.", "kortti isänpäivänä"),
                         ["family word Mother is not in the span"])

    def test_days_and_months_are_still_compared_by_meaning(self):
        self.assertEqual(self.problems("A card on Sunday in November.", "kortti sunnuntaina marraskuussa"), [])
        self.assertEqual(self.problems("A card on Sunday.", "kortti lauantaina"), ["date Sunday is not in the span"])

    def test_known_gap_a_name_inside_a_compound_word_is_flagged(self):
        # ASR wrote a first and last name as one word; the last name is not at the start of a word.
        self.assertEqual(self.problems("A book by Ranta.", "Mattirannan kirja"), ["name Ranta is not in the span"])


NAME_TEXT = "Pitää soittaa mummille huomenna.\nPekan auto pitää hakea korjaamolta."
CALL = {"type": "todo", "other_name": "", "span": "soittaa mummille huomenna",
        "summary": "Call mummi tomorrow.", "unsure": False}
INVENTED = {"type": "memory", "other_name": "", "span": "Pekan auto pitää hakea korjaamolta",
            "summary": "Aino fetches the car.", "unsure": False}


class SequenceClient:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.payloads = []

    def __call__(self, payload):
        self.payloads.append(payload)
        response = self.responses.pop(0)
        if isinstance(response, BaseException):
            raise response
        return response


class NameListRunTests(TrialBase):
    def setUp(self):
        super().setUp()
        self.set_text(NAME_TEXT)
        path = self.root / "name-list.txt"
        path.write_text(LIST_FILE, encoding="utf-8")
        os.chmod(path, 0o600)

    def reports(self):
        return sorted((self.state / "summary-trials").glob("*"))

    def both(self):
        return SequenceClient(answer([CALL, INVENTED], gist="Calls and a car."),
                              answer([CALL], gist="A call to mummi about Pekka."))

    def test_only_matching_entries_are_sent_and_only_with_on(self):
        client = self.both()
        self.run_trial(client, "--name-list", "on,off", "--prompt", "grouped")
        off, on = (p["messages"][0]["content"] for p in client.payloads)
        self.assertEqual(off, trial.build_payload(NAME_TEXT, "qwen3:14b", 8192, False, "grouped")["messages"][0]["content"])
        self.assertIn("- Pekka: walrusnote {x}\n- mummi: otternote {x}\n", on)
        for absent in ("Aino", "zebranote", "Pikku-Myy", "moosenote", "lynxnote"):
            self.assertNotIn(absent, on)
        self.assertIn("Never replace another word with a name from the list.", on)
        self.assertLess(on.index("Never replace another word"), on.index("Answer with JSON only."))

    def test_without_prompt_the_name_list_sends_the_default_and_keeps_its_report(self):  # slice C, owner answer gap 1
        client = self.both()
        self.run_trial(client, "--name-list", "on,off", default_run=True)
        off = client.payloads[0]["messages"][0]["content"]
        self.assertEqual(off, trial.build_payload(NAME_TEXT, "qwen3:14b", 8192, False, "notes2")["messages"][0]["content"])
        [report] = self.reports()
        text = report.read_text(encoding="utf-8")
        self.assertIn("prompt notes2, name list", text)
        self.assertIn("summary (", text)  # lines as today: the default-run view is not used here
        self.assertIn("gist", text)

    def test_the_terminal_shows_counts_and_never_a_word_or_a_line(self):
        code, out, err = self.run_trial(self.both(), "--name-list", "on,off")
        self.assertEqual((code, err), (0, ""))
        tail = "list words written {}  unclear 0"
        self.assertEqual(out[1:-1], [
            f"{self.rec_id}  off  entries sent 0  items 2 (memory 1, todo 1)  span not in text 0  summaries dropped 1  "
            "gist dropped 0  list names flagged 1  other names flagged 0  " + tail.format(2),
            f"{self.rec_id}  on   entries sent 2  items 1 (todo 1)  span not in text 0  summaries dropped 0  "
            "gist dropped 0  list names flagged 0  other names flagged 0  " + tail.format(3),
            "totals over 1 of 1 clips",
            "total  off  items 2 (memory 1, todo 1)  span not in text 0  summaries dropped 1  gist dropped 0  "
            "list names flagged 1  other names flagged 0  " + tail.format(2),
            "total  on   items 1 (todo 1)  span not in text 0  summaries dropped 0  gist dropped 0  "
            "list names flagged 0  other names flagged 0  " + tail.format(3)])
        shown = "\n".join(out).casefold()
        for secret in [w.casefold() for w in LIST_WORDS[:3]] + list(NOTE_MARKS) + ["soittaa", "car"]:
            self.assertNotIn(secret, shown)

    def test_the_report_is_private_holds_the_dropped_line_and_no_note(self):
        _, out, _ = self.run_trial(self.both(), "--name-list", "on,off")
        [report] = self.reports()
        self.assertEqual(out[-1], f"private report (text and names): {report}")
        self.assertEqual(report.stat().st_mode & 0o777, 0o600)
        self.assertEqual(report.parent.stat().st_mode & 0o777, 0o700)
        text = report.read_text(encoding="utf-8")
        self.assertIn("summary (DROPPED): Aino fetches the car.", text)
        self.assertIn("CHECK: summary line dropped: list name Aino is not in the span", text)
        self.assertIn("summary (machine-written): Call mummi tomorrow.", text)
        for absent in NOTE_MARKS + ("Never replace another word",):
            self.assertNotIn(absent, text)

    def test_a_dropped_gist_is_in_the_report(self):
        _, out, _ = self.run_trial(FakeClient(answer([], gist="A day with Ann.")), "--name-list", "off")
        self.assertIn("gist dropped 1  list names flagged 1", out[1])
        self.assertIn("gist (DROPPED): A day with Ann.", self.reports()[0].read_text(encoding="utf-8"))

    def test_a_run_changes_nothing_but_adds_one_report_and_a_second_run_never_overwrites(self):
        before = self.snapshot(self.root)
        self.run_trial(self.both(), "--name-list", "on,off")
        [first] = self.reports()
        bytes_first = first.read_bytes()
        self.run_trial(self.both(), "--name-list", "on,off")
        self.assertEqual(self.snapshot(self.root), before)
        self.assertEqual(len(self.reports()), 2)
        self.assertEqual(first.read_bytes(), bytes_first)
        self.assertEqual([p.name for p in self.files(self.state)], [p.name for p in self.reports()])

    def test_a_clip_with_no_matching_entry_runs_once_and_counts_in_both_totals(self):
        self.set_text("Pitää ostaa maitoa.")
        client = SequenceClient(answer([], gist="Shopping."))
        _, out, _ = self.run_trial(client, "--name-list", "on,off")
        self.assertEqual(len(client.payloads), 1)
        self.assertEqual(out[2], f"{self.rec_id}  on   same prompt as off (no matching entry)")
        self.assertEqual(out[3], "totals over 1 of 1 clips")
        self.assertTrue(out[4].startswith("total  off  items 0 "))
        self.assertTrue(out[5].startswith("total  on   items 0 "))

    def test_without_a_name_list_file_the_run_stops_before_the_model(self):
        (self.root / "name-list.txt").unlink()
        code, out, err = self.run_trial(never, "--name-list", "on,off")
        self.assertEqual((code, out), (2, []))
        self.assertIn("--name-list needs name-list.txt", err)
        self.assertEqual(self.reports(), [])

    def test_a_server_that_dies_keeps_the_answers_in_the_report(self):
        client = SequenceClient(answer([CALL]), trial.TrialError("gone"))
        code, out, _ = self.run_trial(client, "--name-list", "on,off")
        self.assertEqual(code, 2)
        self.assertIn("Call mummi tomorrow.", self.reports()[0].read_text(encoding="utf-8"))
        self.assertFalse(any(line.startswith("total") for line in out))

    def test_a_clip_with_one_failed_arm_is_left_out_of_both_totals(self):
        broken = {"message": {"content": "{"}, "prompt_eval_count": 1}
        code, out, _ = self.run_trial(SequenceClient(answer([CALL]), broken), "--name-list", "on,off")
        self.assertEqual(code, 2)
        self.assertIn("totals over 0 of 1 clips", out)
        self.assertFalse(any(line.startswith("total  ") for line in out))

    def test_an_http_error_body_is_not_printed_with_a_name_list(self):
        error = urllib.error.HTTPError("http://127.0.0.1", 500, "x", {}, io.BytesIO(b"echo zebranote"))
        with mock.patch.object(urllib.request.OpenerDirector, "open", side_effect=error):
            code, _, err = self.run_trial(None, "--name-list", "on")
        self.assertEqual(code, 2)
        self.assertIn("Ollama answered HTTP 500: (body not shown)", err)
        self.assertNotIn("zebranote", err)

    def test_name_list_does_not_work_with_numbers(self):
        with self.assertRaises(SystemExit):
            self.run_trial(never, "--numbers", "--name-list", "on")


class DuplicateTests(TrialBase):
    def run_items(self, *items):
        _, out, _ = self.run_trial(FakeClient(answer(list(items))))
        return out

    def test_the_same_type_and_span_is_merged_and_counted(self):
        out = self.run_items(GOOD_ITEM, {**GOOD_ITEM, "summary": "Call Mika."})
        self.assertEqual(sum(line.startswith("1. ") for line in out), 1)
        self.assertFalse(any(line.startswith("2. ") for line in out))
        self.assertEqual(out[-1], "items 1; unsure 0; span not in text 0; summary dropped 0; merged 1")

    def test_a_span_inside_another_span_of_the_same_type_is_merged_and_the_longer_one_stays(self):
        longer = {**GOOD_ITEM, "span": "Pitää soittaa Mikalle huomenna ja ostaa maitoa"}
        out = self.run_items(GOOD_ITEM, longer)
        self.assertIn('   span: "Pitää soittaa Mikalle huomenna ja ostaa maitoa"', out)
        self.assertNotIn('   span: "soittaa Mikalle huomenna"', out)
        self.assertEqual(out[-1], "items 1; unsure 0; span not in text 0; summary dropped 0; merged 1")

    def test_other_types_or_other_names_are_not_merged(self):
        memo = {**GOOD_ITEM, "type": "memo"}
        out = self.run_items(GOOD_ITEM, memo)
        self.assertEqual(out[-1], "items 2; unsure 0; span not in text 0; summary dropped 0; merged 0")
        a = {**GOOD_ITEM, "type": "other", "other_name": "a"}
        b = {**GOOD_ITEM, "type": "other", "other_name": "b"}
        self.assertEqual(self.run_items(a, b)[-1], "items 2; unsure 0; span not in text 0; summary dropped 0; merged 0")

    def test_an_item_with_a_span_that_is_not_in_the_text_is_never_merged_away(self):
        bad = {**GOOD_ITEM, "span": "nothing like it"}
        out = self.run_items(bad, bad)
        self.assertEqual(out[-1], "items 2; unsure 0; span not in text 2; summary dropped 0; merged 0")


class GateTests(TrialBase):
    WEAK = [seg(0, 5, -1.5, 0.1), seg(5, 12, -1.5, 0.4)]

    def setUp(self):
        super().setUp()
        self.set_text(TEXT, segments=self.WEAK)

    def gate(self, **values):
        thresholds = {"max_mean_no_speech": None, "min_chars_per_second": None, "min_mean_logprob": None, **values}
        patcher = mock.patch.object(trial, "GATE", thresholds)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_agreed_thresholds_are_the_ones_from_the_owners_table(self):
        self.assertEqual(trial.GATE, {"max_mean_no_speech": 0.30, "min_chars_per_second": 1.0, "min_mean_logprob": -1.0})

    def test_without_thresholds_the_model_runs_and_the_header_says_gate_off(self):
        self.gate()
        _, out, _ = self.run_trial(FakeClient(answer([])))
        self.assertTrue(out[0].endswith("gate off (no thresholds set)  prompt a2b"))

    def test_a_weak_mean_logprob_stops_the_run_before_the_model(self):
        self.gate(min_mean_logprob=-1.0)
        code, out, _ = self.run_trial(never)
        self.assertEqual(code, 0)
        self.assertEqual(out, [f"{self.rec_id}  Transcription (machine caption) tr-1  quality gate: "
                               "mean avg_logprob -1.50 is below -1.0", "text unclear, please listen"])

    def test_a_high_mean_no_speech_probability_stops_the_run(self):
        self.gate(max_mean_no_speech=0.2)  # the mean of 0.1 and 0.4 is 0.25
        _, out, _ = self.run_trial(never)
        self.assertIn("mean no_speech_prob 0.25 is above 0.2", out[0])

    def test_few_characters_for_the_length_stop_the_run(self):
        self.set_text("Hei.", segments=[seg(0, 20, -0.2, 0.05)])  # 4 characters in 20 s
        self.gate(min_chars_per_second=1.0)
        _, out, _ = self.run_trial(never)
        self.assertIn("0.2 characters per second is below 1.0", out[0])
        self.assertEqual(out[1], "text unclear, please listen")

    def test_a_value_exactly_on_a_threshold_passes(self):
        numbers = {"mean_no_speech": 0.30, "chars_per_second": 1.0, "mean_logprob": -1.0}
        self.assertIsNone(trial.gate_reason(numbers, trial.GATE))

    def test_the_owners_table_rows_stop_where_the_owner_labelled_a_clip_unclear(self):
        # (mean_no_speech, chars_per_second, mean_logprob) copied by hand from the owner's table of 2026-11-22
        rows = {"S1-3": (0.58, 3.6, -0.87), "S1-8": (0.47, 0.5, -0.63), "S1-6": (0.13, 0.4, -0.69),
                "S2-2": (0.13, 2.3, -0.66), "S2-8": (0.01, 9.3, -0.05), "S2-3": (0.01, 12.8, -0.23),
                "S2-7": (0.03, 13.0, -0.19), "S2-4": (0.13, 10.4, -0.29), "S2-5": (0.11, 6.1, -0.50),
                "S1-1": (0.08, 3.5, -0.22), "S1-7": (0.09, 5.5, -0.22), "S1-5": (0.09, 5.0, -0.36)}
        stopped = {name for name, (nsp, cps, lp) in rows.items()
                   if trial.gate_reason({"mean_no_speech": nsp, "chars_per_second": cps, "mean_logprob": lp},
                                        trial.GATE)}
        self.assertEqual(stopped, {"S1-3", "S1-8", "S1-6"})

    def test_one_threshold_alone_is_a_gate_that_is_on(self):
        self.gate(max_mean_no_speech=0.9)
        _, out, _ = self.run_trial(FakeClient(answer([])))
        self.assertTrue(out[0].endswith("gate passed  prompt a2b"))

    def test_a_text_above_all_thresholds_goes_to_the_model_and_the_header_says_passed(self):
        self.gate(min_mean_logprob=-2.0, max_mean_no_speech=0.9, min_chars_per_second=0.5)
        _, out, _ = self.run_trial(FakeClient(answer([])))
        self.assertTrue(out[0].endswith("gate passed  prompt a2b"))

    def test_a_correction_is_the_owners_text_and_skips_the_gate(self):
        correct.add_correction(self.archive, self.rec_id, "tr-1", TEXT, "Korjattu teksti.")
        self.gate(min_mean_logprob=-1.0)
        _, out, _ = self.run_trial(FakeClient(answer([])))
        self.assertIn("Correction co-", out[0])
        self.assertNotIn("quality gate:", out[0])
        self.assertTrue(out[0].endswith("gate skipped (Correction)  prompt a2b"))

    def test_when_no_number_exists_the_header_says_nothing_was_checked(self):
        self.set_text(TEXT, segments=[])  # no segments and no duration: no numbers at all
        _, out, _ = self.run_trial(FakeClient(answer([])))
        self.assertTrue(out[0].endswith("gate not applied (no numbers)  prompt a2b"))

    def test_the_gate_off_header_wins_over_no_numbers(self):
        self.set_text(TEXT, segments=[])
        self.gate()
        _, out, _ = self.run_trial(FakeClient(answer([])))
        self.assertTrue(out[0].endswith("gate off (no thresholds set)  prompt a2b"))

    def test_a_missing_number_is_not_a_reason_to_stop(self):
        self.set_text(TEXT, segments=[seg(0, 5, None, None)])
        self.gate(min_mean_logprob=-1.0, max_mean_no_speech=0.1)
        _, out, _ = self.run_trial(FakeClient(answer([])))
        self.assertNotIn("quality gate:", out[0])


class NumbersModeTests(TrialBase):
    def test_one_row_per_record_with_hand_computed_numbers_and_no_text(self):
        self.set_text(TEXT, segments=[seg(0, 5, -0.5, 0.1), seg(5, 12, -1.5, 0.4)])
        code, out, _ = self.run_trial(never, "--numbers")
        self.assertEqual(code, 0)
        self.assertEqual(out[0], "id                     seconds  segs  chars  c/s   lang  mean_lp  min_lp  lp<-1  mean_nsp  max_nsp  repeat  gate")
        self.assertEqual(out[-1], "gate would stop 0 of 1 Record(s) with machine text")
        row = out[1].split()
        # seconds 12 (end of the last segment: the imported file has no duration), 2 segments, chars = len(TEXT)
        self.assertEqual(row[:4], [self.rec_id, "12", "2", str(len(TEXT))])
        self.assertEqual(row[4], f"{len(TEXT) / 12:.1f}")  # characters per second
        self.assertEqual(row[5], "-")  # no language stored
        self.assertEqual(row[6:11], ["-1.00", "-1.50", "0.50", "0.25", "0.40"])  # mean, min, share, mean nsp, max nsp
        self.assertGreater(float(row[11]), 1.0)
        self.assertEqual(row[12], "-")  # the gate would not stop this clip
        self.assertNotIn("soittaa", "\n".join(out))

    def test_the_gate_column_and_the_closing_line_count_the_clips_the_gate_would_stop(self):
        self.set_text("Hei.", segments=[seg(0, 20, -0.2, 0.05)])  # 0.2 characters per second
        _, out, _ = self.run_trial(never, "--numbers")
        self.assertEqual(out[1].split()[-1], "STOP")
        self.assertEqual(out[-1], "gate would stop 1 of 1 Record(s) with machine text")

    def test_a_record_with_a_correction_shows_skip_and_is_not_counted(self):
        self.set_text("Hei.", segments=[seg(0, 20, -0.2, 0.05)])  # machine text the gate would stop
        correct.add_correction(self.archive, self.rec_id, "tr-1", "Hei.", "Hei vaan, tämä on korjattu.")
        _, out, _ = self.run_trial(never, "--numbers")
        self.assertEqual(out[1].split()[-1], "skip")
        self.assertEqual(out[-1], "gate would stop 0 of 0 Record(s) with machine text; 1 with a Correction skipped")

    def test_the_closing_line_says_when_the_gate_is_off(self):
        with mock.patch.object(trial, "GATE", {"max_mean_no_speech": None, "min_chars_per_second": None,
                                               "min_mean_logprob": None}):
            _, out, _ = self.run_trial(never, "--numbers")
        self.assertEqual(out[-1], "gate off (no thresholds set)")

    def test_all_lists_the_records_that_have_a_transcription_and_no_others(self):
        self.set_text(TEXT, segments=[seg(0, 5, -0.5, 0.1)])
        self.make("u.mp3", b"another recording")
        importer.import_folder(self.archive, self.src, now=LATE)  # a second Record without a Transcription
        self.assertEqual(len(records.record_files(self.archive)), 2)
        out = []
        code = trial.run(["--numbers", "--all", "--archive", str(self.root)], client=never, out=out.append)
        self.assertEqual(code, 0)
        self.assertEqual(len(out), 3)  # header, one row, closing line
        self.assertEqual(out[1].split()[0], self.rec_id)

    def test_the_options_that_do_not_go_together_are_refused(self):
        for argv in ([self.rec_id, "--all", "--numbers"], ["--all"], []):
            with self.subTest(argv=argv), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                trial.run(argv + ["--archive", str(self.root)], client=never, out=print)

    def test_the_stored_language_is_printed(self):
        self.set_text(TEXT, segments=[seg(0, 5, -0.5, 0.1)])
        record = json.loads(self.path.read_text(encoding="utf-8"))
        record["transcriptions"][0]["language"] = "cs"
        self.path.write_text(json.dumps(record), encoding="utf-8")
        _, out, _ = self.run_trial(never, "--numbers")
        self.assertEqual(out[1].split()[5], "cs")

    def test_the_repeat_ratio_is_high_for_repeated_text_and_low_for_varied_text(self):
        self.assertGreater(trial.compress_ratio("Pää" * 40), 4.0)
        self.assertLess(trial.compress_ratio("Kuka tietää miksi kissa nukkuu vain illalla."), 1.5)
        self.assertIsNone(trial.compress_ratio(""))

    def test_a_record_without_a_transcription_gets_a_row_that_says_so(self):
        self.set_text("", with_entry=False)
        _, out, _ = self.run_trial(never, "--numbers")
        self.assertEqual(out[1], f"{self.rec_id}  no Transcription")

    def test_missing_numbers_print_a_dash(self):
        self.set_text(TEXT, segments=[seg(0, 5, None, None)])
        _, out, _ = self.run_trial(never, "--numbers")
        self.assertEqual(out[1].split()[6:11], ["-", "-", "-", "-", "-"])

    def test_the_numbers_come_from_the_last_transcription_in_the_list(self):
        self.set_text(TEXT, segments=[seg(0, 5, -0.5, 0.1)])
        record = json.loads(self.path.read_text(encoding="utf-8"))
        newer = json.loads(json.dumps(record["transcriptions"][0]))
        newer["id"], newer["text"], newer["segments"] = "tr-2", "Uusi.", [seg(0, 3, -0.2, 0.05)]
        record["transcriptions"].append(newer)
        self.path.write_text(json.dumps(record), encoding="utf-8")
        _, out, _ = self.run_trial(never, "--numbers")
        row = out[1].split()
        self.assertEqual(row[:4] + row[6:8], [self.rec_id, "3", "1", "5", "-0.20", "-0.20"])

    def test_the_numbers_come_from_the_newest_transcription_not_from_a_correction(self):
        self.set_text(TEXT, segments=[seg(0, 5, -0.5, 0.1)])
        correct.add_correction(self.archive, self.rec_id, "tr-1", TEXT, "Korjattu teksti.")
        _, out, _ = self.run_trial(never, "--numbers")
        self.assertEqual(out[1].split()[3], str(len(TEXT)))

    def test_an_unknown_id_is_an_error_and_the_other_rows_stay(self):
        self.set_text(TEXT, segments=[seg(0, 5, -0.5, 0.1)])
        code, out, err = self.run_trial(never, "rec-0000000000000000", "--numbers")
        self.assertEqual(code, 2)
        self.assertEqual(len(out), 3)  # header, one row, closing line
        self.assertIn("no such Record", err)

    def test_numbers_mode_writes_nothing(self):
        before = self.snapshot(self.root)
        self.run_trial(never, "--numbers")
        self.assertEqual(before, self.snapshot(self.root))


class ManyIdsTests(TrialBase):
    def test_several_ids_run_in_order_with_a_blank_line_between(self):
        client = FakeClient(answer([]))
        out = []
        trial.run([self.rec_id, self.rec_id, "--archive", str(self.root), "--prompt", "a2b"], client=client, out=out.append)
        self.assertEqual(len(client.payloads), 2)
        self.assertEqual(out.count(""), 1)

    def test_an_unknown_id_does_not_stop_the_others(self):
        client = FakeClient(answer([]))
        out, err = [], io.StringIO()
        with contextlib.redirect_stderr(err):
            code = trial.run(["rec-0000000000000000", self.rec_id, "--archive", str(self.root), "--prompt", "a2b"],
                             client=client, out=out.append)
        self.assertEqual(code, 2)
        self.assertEqual(len(client.payloads), 1)
        self.assertIn("no such Record", err.getvalue())


# ---- voice slice (ADR 0005 amendment 2026-11-29, voice) -------------------------------------------------------

# (English word, a source that holds the member, a source that does not). Each line is "Went with the <word>."
# The failing sources hold a near miss where there is one: another member, a word left out on purpose, a stem
# that starts the same.
FAMILY_ROWS = (
    ("wife", "Vaimon kanssa kaupassa.", "Miehen kanssa kaupassa."),
    ("husband", "Aviomieheni soitti.", "Vaimo soitti."),
    ("child", "Pojan kanssa puistossa.", "Koiran kanssa puistossa."),
    ("baby", "Vauva nukkui.", "Lapsi nukkui."),
    ("son", "Poika nukkui.", "Lapsi nukkui."),
    ("daughter", "Tytär nukkui.", "Poika nukkui."),
    ("mother", "Äidille soitettiin.", "Isoäidille soitettiin."),
    ("father", "Isän auto.", "Isoisän auto."),
    ("parent", "Äidin luona.", "Sedän luona."),
    ("grandmother", "Mummille soitettiin.", "Äidille soitettiin."),
    ("grandfather", "Vaarin mökki.", "Isän mökki."),
    ("grandparent", "Mummolassa.", "Kotona."),
    ("brother", "Pikkuveli itki.", "Sisko itki."),
    ("sister", "Siskon synttärit.", "Veljen synttärit."),
    ("sibling", "Siskon kanssa.", "Serkun kanssa."),
    ("aunt", "Tädin luona.", "Sedän luona."),
    ("uncle", "Enon luona.", "Tädin luona."),
    ("cousin", "Serkun kanssa.", "Siskon kanssa."),
    ("family", "Perheen kanssa.", "Lapsen kanssa."),
)


class FamilyGuardTests(unittest.TestCase):
    def test_each_family_word_passes_with_its_member_and_is_flagged_without_it(self):
        for word, good, bad in FAMILY_ROWS:
            with self.subTest(word=word):
                self.assertEqual(trial.guard_problems(f"Went with the {word}.", good), [])
                self.assertEqual(trial.guard_problems(f"Went with the {word}.", bad),
                                 [f"family word {word} is not in the span"])

    def test_a_capital_family_word_is_checked_by_meaning_not_as_a_name(self):
        self.assertEqual(trial.guard_problems("A call to Grandma.", "Soitto mummille."), [])
        self.assertEqual(trial.guard_problems("A call to Grandma.", "Soitto kotiin."),
                         ["family word Grandma is not in the span"])

    def test_the_gist_says_text_as_its_source(self):
        self.assertEqual(trial.guard_problems("a day with the kids", "Kotona.", "text"),
                         ["family word kids is not in the text"])

    def test_czech_forms(self):
        self.assertEqual(trial.guard_problems("The wife called.", "Manželka volala."), [])
        self.assertEqual(trial.guard_problems("The husband called.", "Manželka volala."),
                         ["family word husband is not in the span"])  # the longest stem wins
        self.assertEqual(trial.guard_problems("The husband called.", "Manžel volal."), [])
        self.assertEqual(trial.guard_problems("The brother came.", "Přišel bratranec."),
                         ["family word brother is not in the span"])
        self.assertEqual(trial.guard_problems("The cousin came.", "Přišel bratranec."), [])
        self.assertEqual(trial.guard_problems("Mom called.", "Máma volala."), [])

    def test_a_short_czech_word_matches_only_as_an_exact_form(self):
        self.assertEqual(trial.guard_problems("The son sleeps.", "Syn spí."), [])
        self.assertEqual(trial.guard_problems("A gift for the son.", "Dárek synovi."),
                         ["family word son is not in the span"])  # the safe direction: the line is dropped
        self.assertEqual(trial.guard_problems("Went with the son.", "Synttärit."),
                         ["family word son is not in the span"])

    def test_a_word_left_out_on_purpose_does_not_count(self):
        for source in ("Mies tuli.", "Ukko tuli.", "Muija tuli.", "Eukko tuli.", "Žena přišla."):
            with self.subTest(source=source):
                self.assertEqual(trial.guard_problems("The husband came.", source),
                                 ["family word husband is not in the span"])
                self.assertEqual(trial.guard_problems("The wife came.", source),
                                 ["family word wife is not in the span"])

    def test_a_family_word_and_a_wrong_name_are_both_flagged(self):
        self.assertEqual(trial.guard_problems("Went with the wife and Eino.", "Kävin kaupassa."),
                         ["family word wife is not in the span", "name Eino is not in the span"])

    def test_a_possessive_family_word_is_checked(self):
        self.assertEqual(trial.guard_problems("Fixed the girl's bike.", "Korjasin pyörän."),
                         ["family word girl is not in the span"])


class VoiceLineTests(unittest.TestCase):
    def test_the_three_voice_words_count(self):
        for line in ("I went home.", "Then I'm off.", "We go swimming.", "Later we'll eat.",
                     "The speaker says hi.", "Notes by the  Speaker."):
            with self.subTest(line=line):
                self.assertTrue(trial.voice_line(line))

    def test_other_words_do_not_count(self):
        for line in ("Went home.", "A weekend trip.", "Ilona called.", "My bike broke.", "Our trip.",
                     "Call us later.", "i.e. a test", "Speakers on sale."):
            with self.subTest(line=line):
                self.assertFalse(trial.voice_line(line))


VOICE_GIST = "We talk about a call and Praha."
TRIP = {"type": "memo", "other_name": "", "span": "Muistan kun kävimme Prahassa vuonna 2019",
        "summary": "I remember the trip to Praha with the wife in 2019.", "unsure": False}
NOTE_CALL = {"type": "todo", "other_name": "", "span": "soittaa Mikalle huomenna",
             "summary": "Call Mika tomorrow.", "unsure": False}


class NotesPromptTests(TrialBase):
    def prompt(self, name):
        return trial.build_payload(TEXT, "qwen3:14b", 8192, prompt_name=name)["messages"][0]["content"]

    def test_notes_differs_from_grouped_only_by_the_two_blocks(self):
        grouped, notes = self.prompt("grouped"), self.prompt("notes")
        gist_new = ('First write "gist": one line in English that lists one to five topics of the recording, '
                    'separated by commas. A topic\nis a thing, a place, an activity or a person, in one to three '
                    'words. Write the topics in lower case; a name keeps\nits capital. Use only topics that the '
                    'text mentions.\n')
        gist_old = ('First write "gist": one line in English that says what the recording is about. '
                    'Use only what the text says.\n')
        self.assertIn(gist_new, notes)
        self.assertIn("one short note in English with no subject, like a diary entry", notes)
        self.assertIn("Join a place or a reason to an event only when the text joins them.", notes)
        start = notes.index('2. "summary"')
        end = notes.index("3. Add an item")
        rule2_old = ('2. "summary" is one line in English. It holds only facts that are in the span. Write names as '
                     'they are in the\n   span. Do not add a name, a date, a number, a time or a deadline that is '
                     'not in the span.\n')
        self.assertEqual(notes.replace(gist_new, gist_old).replace(notes[start:end], rule2_old), grouped)
        self.assertIn("One story or one topic is one item", notes)

    def test_notes_fi_differs_from_notes_only_by_the_two_language_words(self):
        notes, notes_fi = self.prompt("notes"), self.prompt("notes_fi")
        self.assertIn("one short note in Finnish with no subject", notes_fi)
        self.assertIn("a family word in Finnish", notes_fi)
        self.assertIn('First write "gist": one line in English that lists', notes_fi)  # the gist stays English
        back = notes_fi.replace("note in Finnish", "note in English").replace("word in Finnish", "word in English")
        self.assertEqual(back, notes)
        self.assertNotEqual(notes_fi, notes)

    def test_fewshot_is_notes_plus_three_fictional_examples_before_the_answer_line(self):
        notes, fewshot = self.prompt("notes"), self.prompt("fewshot")
        block = fewshot[len(notes[:notes.index("\nAnswer with JSON only.")]):fewshot.index("\nAnswer with JSON only.")]
        self.assertEqual(fewshot.replace(block, ""), notes)  # nothing else changed
        self.assertTrue(block.startswith("\nExamples. They show the format"))
        self.assertEqual(block.count("\nExample "), 6)  # 3 texts and 3 answers; the heading says "Examples."
        for word in ("hammaslääkärille", "Tiinan", "moi moi", "Olli"):
            self.assertIn(word, fewshot)
        self.assertNotIn("{{", fewshot)  # braces are single after format()
        self.assertIn('"items": []', fewshot)
        for line in block.splitlines():
            if line.startswith("Example") and "answer:" in line:
                json.loads(line.split("answer: ", 1)[1])  # each example answer is valid JSON
        self.assertNotEqual(fewshot, notes)

    def test_two_prompt_run_takes_notes_and_notes_fi(self):
        client = SequenceClient(answer([NOTE_CALL], gist="a call"), answer([NOTE_CALL], gist="a call"))
        code, out, _ = self.run_trial(client, "--prompt", "notes,notes_fi")
        self.assertEqual(code, 0)
        self.assertEqual(client.payloads[1]["messages"][0]["content"], self.prompt("notes_fi"))
        report = Path(out[-1].split(": ", 1)[1]).read_text(encoding="utf-8")
        self.assertIn("prompt notes_fi", report)

    def test_a2b_and_grouped_do_not_change_and_the_default_is_notes(self):
        self.assertEqual(trial.DEFAULT_PROMPT, "notes2")  # ADR 0005 (r)
        self.assertIn("one line in English that says what the recording is about", self.prompt("a2b"))
        self.assertIn("one line in English that says what the recording is about", self.prompt("grouped"))

    def test_one_prompt_run_with_notes_prints_lines_as_before_and_writes_nothing(self):
        client = FakeClient(answer([NOTE_CALL], gist="a call"))
        before = self.snapshot(self.root)
        code, out, _ = self.run_trial(client, "--prompt", "notes")
        self.assertEqual(code, 0)
        self.assertEqual(client.payloads[0]["messages"][0]["content"], self.prompt("notes"))
        self.assertTrue(out[0].endswith("gate not applied (no numbers)  prompt notes"))
        self.assertIn("   summary (machine-written): Call Mika tomorrow.", out)
        self.assertEqual(self.snapshot(self.root), before)
        self.assertFalse(self.state.exists() and self.files(self.state))

    def test_a_plain_run_drops_a_summary_with_a_family_word_that_is_not_in_the_span(self):
        _, out, _ = self.run_trial(FakeClient(answer([TRIP], gist="a trip")))
        self.assertIn("   CHECK: summary line dropped: family word wife is not in the span", out)
        self.assertNotIn("   summary (machine-written): I remember the trip to Praha with the wife in 2019.", out)


class PromptsRunTests(TrialBase):
    def reports(self):
        return sorted((self.state / "summary-trials").glob("*"))

    def both(self):
        return SequenceClient(answer([TRIP, NOTE_CALL], gist=VOICE_GIST),
                              answer([NOTE_CALL], gist="a call, a trip to Praha"))

    def test_each_prompt_is_sent_in_the_order_given(self):
        client = self.both()
        self.run_trial(client, "--prompt", "grouped,notes")
        sent = [p["messages"][0]["content"] for p in client.payloads]
        self.assertEqual(sent, [trial.build_payload(TEXT, "qwen3:14b", 8192, prompt_name=n)["messages"][0]["content"]
                                for n in ("grouped", "notes")])

    def test_the_terminal_shows_counts_and_never_a_word_of_a_line(self):
        code, out, err = self.run_trial(self.both(), "--prompt", "grouped,notes")
        self.assertEqual((code, err), (0, ""))
        grouped = ("items 2 (todo 1, memo 1)  span not in text 0  summaries dropped 1  gist dropped 0  "
                   "family words flagged 1  other names flagged 0  voice lines 2  unclear 0")
        notes = ("items 1 (todo 1)  span not in text 0  summaries dropped 0  gist dropped 0  "
                 "family words flagged 0  other names flagged 0  voice lines 0  unclear 0")
        self.assertEqual(out[:-1], [
            "prompts grouped, notes",
            f"{self.rec_id}  grouped  {grouped}",
            f"{self.rec_id}  notes    {notes}",
            "totals over 1 of 1 clips",
            f"total  grouped  {grouped}",
            f"total  notes    {notes}"])
        shown = "\n".join(out).casefold()
        for secret in ("praha", "mika", "wife", "soittaa", "remember", "talk"):
            self.assertNotIn(secret, shown)

    def test_the_report_is_private_and_holds_every_line_with_its_prompt(self):
        _, out, _ = self.run_trial(self.both(), "--prompt", "grouped,notes")
        [report] = self.reports()
        self.assertEqual(out[-1], f"private report (text and names): {report}")
        self.assertEqual(report.stat().st_mode & 0o777, 0o600)
        self.assertEqual(report.parent.stat().st_mode & 0o777, 0o700)
        text = report.read_text(encoding="utf-8")
        self.assertIn("summary (DROPPED): I remember the trip to Praha with the wife in 2019.", text)
        self.assertIn("CHECK: summary line dropped: family word wife is not in the span", text)
        self.assertIn(f"gist (machine-written): {VOICE_GIST}", text)
        self.assertIn("gist (machine-written): a call, a trip to Praha", text)
        self.assertIn("prompt grouped", text)
        self.assertIn("prompt notes", text)
        self.assertNotIn("diary entry", text)  # no prompt text

    def test_a_run_changes_nothing_in_the_archive_root_and_adds_one_report(self):
        before = self.snapshot(self.root)
        self.run_trial(self.both(), "--prompt", "grouped,notes")
        self.assertEqual(self.snapshot(self.root), before)
        self.assertEqual([p.name for p in self.files(self.state)], [p.name for p in self.reports()])
        self.assertEqual(len(self.reports()), 1)

    def test_a_server_that_dies_keeps_the_answers_in_the_report(self):
        client = SequenceClient(answer([NOTE_CALL]), trial.TrialError("gone"))
        code, out, _ = self.run_trial(client, "--prompt", "grouped,notes")
        self.assertEqual(code, 2)
        self.assertIn("Call Mika tomorrow.", self.reports()[0].read_text(encoding="utf-8"))
        self.assertFalse(any(line.startswith("total") for line in out))

    def test_a_clip_with_one_failed_prompt_is_left_out_of_the_totals(self):
        broken = {"message": {"content": "{"}, "prompt_eval_count": 1}
        code, out, _ = self.run_trial(SequenceClient(answer([NOTE_CALL]), broken), "--prompt", "grouped,notes")
        self.assertEqual(code, 2)
        self.assertIn("totals over 0 of 1 clips", out)
        self.assertFalse(any(line.startswith("total  ") for line in out))

    def test_an_http_error_body_is_not_printed(self):
        error = urllib.error.HTTPError("http://127.0.0.1", 500, "x", {}, io.BytesIO(b"echo Mikalle"))
        with mock.patch.object(urllib.request.OpenerDirector, "open", side_effect=error):
            code, _, err = self.run_trial(None, "--prompt", "grouped,notes")
        self.assertEqual(code, 2)
        self.assertIn("Ollama answered HTTP 500: (body not shown)", err)
        self.assertNotIn("Mikalle", err)

    def test_a_list_of_prompts_is_refused_with_name_list_or_numbers_or_a_bad_name(self):
        cases = (("grouped,notes", "--name-list", "on", "two or more prompts do not work with --name-list"),
                 ("grouped,notes", "--numbers", "two or more prompts do not work with --name-list or --numbers"),
                 ("grouped,nope", "unknown prompt variant 'nope'"),
                 ("notes,notes", "a prompt variant is named twice"))
        for prompts, *extra, message in cases:
            err = io.StringIO()
            with self.subTest(prompts=prompts, extra=extra), contextlib.redirect_stderr(err), \
                    self.assertRaises(SystemExit):
                trial.run([self.rec_id, "--archive", str(self.root), "--prompt", prompts, *extra],
                          client=never, out=print)
            self.assertIn(message, err.getvalue())
        self.assertEqual(self.reports(), [])


# ---- slice C (ADR 0005 amendment 2026-11-30): a default run shows type and span only ------------------------------

C_TEXT = ("Eilen oli kiva päivä ja sitten mentiin kauppaan. Pitää soittaa Mikalle huomenna. Ostetaanko maitoa?\n"
          "Muistan kun kävimme Prahassa.")
C_ITEMS = [
    # the model cut off "sitten" and capitalised the next word; the summary has a name that is not in the span
    {"type": "memory", "other_name": "", "span": "Mentiin kauppaan", "summary": "Went to the shop with Pekka.",
     "unsure": False},
    {"type": "todo", "other_name": "", "span": "soittaa Mikalle huomenna", "summary": "Call Mika on 5 May.",
     "unsure": True},
    {"type": "todo", "other_name": "", "span": "Ostetaanko maitoa?", "summary": "Buy milk.", "unsure": False},
    {"type": "other", "other_name": "place", "span": "kävimme Prahassa", "summary": "Trip to Prague.",
     "unsure": False},
    {"type": "memo", "other_name": "", "span": "kävimme Wienissä", "summary": "Vienna.", "unsure": False},
]
C_EXPECTED = [
    "1. [memory]",
    '   span: "Mentiin kauppaan"',
    "2. [todo]  UNSURE",
    '   span: "soittaa Mikalle huomenna"',
    "3. [NOT a todo: question]",
    '   span: "Ostetaanko maitoa?"',
    "   CHECK: todo from a question: a question is not a todo",
    "4. [other: place]",
    '   span: "kävimme Prahassa"',
    "5. [memo]",
    '   span: "kävimme Wienissä"',
    "   CHECK: span is NOT in the text (invented?)",
    "items 5; unsure 1; span not in text 1; merged 0; todo from a question 1",
]


class SpanCaseTests(unittest.TestCase):
    def test_a_cut_and_capitalised_span_passes_and_a_wrong_word_is_still_flagged(self):
        text = "Eilen oli kiva päivä ja sitten mentiin kauppaan."
        items = [{"type": "memory", "other_name": "", "span": "Mentiin kauppaan", "summary": "", "unsure": False},
                 {"type": "memo", "other_name": "", "span": "Mentiin apteekkiin", "summary": "", "unsure": False}]
        checked, merged = trial.check_items(items, text)
        self.assertEqual([i["span_ok"] for i in checked], [True, False])
        self.assertEqual(checked[0]["problems"], [])
        self.assertEqual(checked[1]["problems"], ["span is NOT in the text (invented?)"])
        self.assertEqual(merged, 0)


class DefaultRunCorrectionTests(TrialBase):
    def setUp(self):
        super().setUp()
        correct.add_correction(self.archive, self.rec_id, "tr-1", TEXT, C_TEXT)

    def test_the_default_run_sends_the_default_and_shows_type_and_span_only(self):
        client = FakeClient(answer(C_ITEMS, gist="shop, Pekka, Vienna"))
        code, out, err = self.run_trial(client, default_run=True)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(client.payloads[0]["messages"][0]["content"],
                         trial.PROMPTS["notes2"].format(schema=json.dumps(trial.SCHEMA)))
        self.assertEqual(client.payloads[0]["messages"][1]["content"], C_TEXT)
        self.assertTrue(out[0].startswith(f"{self.rec_id}  Correction co-"))
        self.assertTrue(out[0].endswith("  gate skipped (Correction)"))  # no prompt tag
        self.assertEqual(out[1:], C_EXPECTED)

    def test_no_line_names_a_gist_a_summary_or_a_guard_message(self):
        _, out, _ = self.run_trial(FakeClient(answer(C_ITEMS, gist="Trip with Pekka on 5 May")), default_run=True)
        joined = "\n".join(out).lower()
        for word in ("gist", "summary", "dropped", "pekka", "vienna", "machine-written", "name "):
            with self.subTest(word=word):
                self.assertNotIn(word, joined)

    def test_an_unclear_answer_gives_the_fixed_line_and_names_only_items(self):
        _, out, _ = self.run_trial(FakeClient(answer(C_ITEMS, quality="unclear", gist="x")), default_run=True)
        self.assertEqual(out[1:], ["text unclear, please listen", "(the model also returned items; ignored)"])
        _, out, _ = self.run_trial(FakeClient(answer([], quality="unclear", gist="x")), default_run=True)
        self.assertEqual(out[1:], ["text unclear, please listen"])

    def test_no_items_says_so_with_the_short_count_line(self):
        _, out, _ = self.run_trial(FakeClient(answer([])), default_run=True)
        self.assertEqual(out[1:], ["no items (the model found nothing worth keeping)",
                                   "items 0; unsure 0; span not in text 0; merged 0"])

    def test_explicit_prompt_notes_keeps_the_lines_of_today(self):
        item = {**C_ITEMS[1], "summary": "Call Mika tomorrow.", "unsure": False}
        client = FakeClient(answer([item], gist="a call"))
        _, out, _ = self.run_trial(client, "--prompt", "notes")
        self.assertTrue(out[0].endswith("gate skipped (Correction)  prompt notes"))
        self.assertEqual(out[1:], [
            "gist (machine-written): a call",
            "1. [todo]",
            "   summary (machine-written): Call Mika tomorrow.",
            '   span: "soittaa Mikalle huomenna"',
            "items 1; unsure 0; span not in text 0; summary dropped 0; merged 0"])

    def test_explicit_prompt_notes_still_drops_a_false_summary(self):
        _, out, _ = self.run_trial(FakeClient(answer(C_ITEMS[:1])), "--prompt", "notes")
        self.assertIn("   CHECK: summary line dropped: name Pekka is not in the span", out)


class DefaultRunTranscriptionTests(TrialBase):
    def original(self):
        sha = json.loads(self.path.read_text(encoding="utf-8"))["audio"]["sha256"]
        return self.root / "originals" / "sha256" / sha[:2] / f"{sha}.mp3"

    def run_default(self, *extra, distro=None):
        with mock.patch.dict(os.environ):
            os.environ.pop("WSL_DISTRO_NAME", None)
            if distro:
                os.environ["WSL_DISTRO_NAME"] = distro
            return self.run_trial(never, *extra, default_run=True)

    def test_the_listen_line_has_the_audio_path_and_no_model_is_called(self):
        code, out, err = self.run_default()
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(self.original().is_file())
        self.assertEqual(out, [f"{self.rec_id}  Transcription (machine caption) tr-1",
                               f"machine text only, listen to the clip: {self.original()}"])

    def test_the_windows_line_shows_only_under_wsl(self):
        _, out, _ = self.run_default(distro="TestDistro")
        win = "\\\\wsl.localhost\\TestDistro" + str(self.original().resolve()).replace("/", "\\")
        self.assertEqual(out[1:], [f"machine text only, listen to the clip: {self.original()}", f"Windows path: {win}"])
        _, out, _ = self.run_default()
        self.assertFalse(any("Windows path" in line for line in out))

    def test_think_has_no_effect_on_a_transcription(self):
        _, out, _ = self.run_default("--think")
        self.assertEqual(out[1], f"machine text only, listen to the clip: {self.original()}")
        self.assertEqual(len(out), 2)

    def test_a_missing_original_says_not_found_and_the_exit_code_is_2(self):
        original = self.original()
        original.parent.chmod(0o700)
        original.chmod(0o600)
        original.unlink()
        code, out, _ = self.run_default()
        self.assertEqual(code, 2)
        self.assertEqual(out, [f"{self.rec_id}  Transcription (machine caption) tr-1",
                               "audio NOT FOUND in the Archive root (run verify)"])

    def test_a_gate_failing_transcription_gets_the_listen_line_not_the_gate_line(self):
        self.set_text(TEXT, segments=[seg(0, 5, -1.5, 0.1), seg(5, 12, -1.5, 0.4)])
        self.assertIsNotNone(trial.gate_reason(trial.segment_numbers(json.loads(self.path.read_text(encoding="utf-8"))),
                                               trial.GATE))
        code, out, _ = self.run_default()
        self.assertEqual(code, 0)
        self.assertEqual(out, [f"{self.rec_id}  Transcription (machine caption) tr-1",
                               f"machine text only, listen to the clip: {self.original()}"])

    def test_a_record_with_no_text_says_no_text_yet(self):
        self.set_text("", with_entry=False)
        code, out, _ = self.run_default()
        self.assertEqual((code, out), (0, [f"{self.rec_id}  no text yet", "text unclear, please listen"]))

    def test_explicit_prompt_a2b_on_a_transcription_calls_the_model(self):
        client = FakeClient(answer([GOOD_ITEM]))
        _, out, _ = self.run_trial(client, "--prompt", "a2b")
        self.assertEqual(len(client.payloads), 1)
        self.assertIn("   summary (machine-written): Soittaa Mikalle huomenna.", out)

    def test_the_default_run_writes_nothing(self):
        def state():
            return self.snapshot(self.root), self.snapshot(self.state) if self.state.exists() else None
        before = state()
        self.run_default()  # Transcription: Listen line
        self.assertEqual(state(), before)
        correct.add_correction(self.archive, self.rec_id, "tr-1", TEXT, C_TEXT)
        before = state()
        self.run_trial(FakeClient(answer(C_ITEMS)), default_run=True)  # Correction: items
        self.assertEqual(state(), before)


class MachineTextTests(TrialBase):
    """--machine-text: the item test on machine text (LOG 2026-11-30). Gate and `notes` on the newest Transcription."""
    EXPECTED = ["1. [todo]", '   span: "soittaa Mikalle huomenna"', "items 1; unsure 0; span not in text 0; merged 0"]

    def test_with_a_correction_the_transcription_text_goes_to_the_model(self):
        correct.add_correction(self.archive, self.rec_id, "tr-1", TEXT, C_TEXT)
        client = FakeClient(answer([GOOD_ITEM], gist="Pekka"))
        code, out, err = self.run_trial(client, "--machine-text", default_run=True)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(client.payloads[0]["messages"][0]["content"],
                         trial.PROMPTS["notes2"].format(schema=json.dumps(trial.SCHEMA)))
        self.assertEqual(client.payloads[0]["messages"][1]["content"], TEXT)
        self.assertTrue(out[0].startswith(f"{self.rec_id}  Transcription (machine caption) tr-1  model "))
        self.assertTrue(out[0].endswith("  machine text test"))
        self.assertNotIn("skipped (Correction)", out[0])
        self.assertEqual(out[1:], self.EXPECTED)

    def test_without_a_correction_the_model_runs_instead_of_the_listen_line(self):
        client = FakeClient(answer([GOOD_ITEM]))
        _, out, _ = self.run_trial(client, "--machine-text", default_run=True)
        self.assertEqual(len(client.payloads), 1)
        self.assertEqual(out[1:], self.EXPECTED)
        self.assertFalse(any("listen to the clip" in line for line in out))

    def test_the_gate_still_stops_weak_machine_text_also_with_a_correction(self):
        self.set_text(TEXT, segments=[seg(0, 5, -1.5, 0.1), seg(5, 12, -1.5, 0.4)])
        correct.add_correction(self.archive, self.rec_id, "tr-1", TEXT, C_TEXT)
        code, out, _ = self.run_trial(never, "--machine-text", default_run=True)
        self.assertEqual(code, 0)
        self.assertEqual(out, [f"{self.rec_id}  Transcription (machine caption) tr-1  quality gate: "
                               "mean avg_logprob -1.50 is below -1.0", "text unclear, please listen"])

    def test_a_record_with_no_transcription_says_no_text_yet(self):
        self.set_text("", with_entry=False)
        code, out, _ = self.run_trial(never, "--machine-text", default_run=True)
        self.assertEqual((code, out), (0, [f"{self.rec_id}  no text yet", "text unclear, please listen"]))

    def test_it_does_not_work_with_numbers(self):  # two prompts work since ADR 0005 (o): notes,scenes
        with self.assertRaises(SystemExit):
            self.run_trial(never, "--machine-text", "--numbers", default_run=True)

    def test_with_the_name_list_the_transcription_text_goes_to_the_model(self):  # LOG 2026-12-01 Q4
        path = self.root / "name-list.txt"
        path.write_text(LIST_FILE, encoding="utf-8")
        os.chmod(path, 0o600)
        self.set_text(NAME_TEXT)
        correct.add_correction(self.archive, self.rec_id, "tr-1", NAME_TEXT, C_TEXT)
        client = FakeClient(answer([CALL], gist="a call"))
        code, out, err = self.run_trial(client, "--machine-text", "--name-list", "on", "--prompt", "notes")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(len(client.payloads), 1)
        self.assertEqual(client.payloads[0]["messages"][1]["content"], NAME_TEXT)
        self.assertIn("- Pekka: walrusnote {x}\n- mummi: otternote {x}\n", client.payloads[0]["messages"][0]["content"])
        [report] = sorted((self.state / "summary-trials").glob("*"))
        self.assertIn("Transcription (machine caption) tr-1", report.read_text(encoding="utf-8"))
        self.assertIn("machine text test", report.read_text(encoding="utf-8"))

    def test_with_prompt_notes_the_summary_lines_come_from_the_transcription(self):
        correct.add_correction(self.archive, self.rec_id, "tr-1", TEXT, C_TEXT)
        item = {**GOOD_ITEM, "summary": "Call Mika tomorrow."}
        client = FakeClient(answer([item], gist="a call"))
        code, out, _ = self.run_trial(client, "--machine-text", "--prompt", "notes")
        self.assertEqual(code, 0)
        self.assertEqual(client.payloads[0]["messages"][1]["content"], TEXT)
        self.assertTrue(out[0].startswith(f"{self.rec_id}  Transcription (machine caption) tr-1  model "))
        self.assertTrue(out[0].endswith("  prompt notes  machine text test"))
        self.assertEqual(out[1:], [
            "gist (machine-written): a call",
            "1. [todo]",
            "   summary (machine-written): Call Mika tomorrow.",
            '   span: "soittaa Mikalle huomenna"',
            "items 1; unsure 0; span not in text 0; summary dropped 0; merged 0"])

    def test_it_writes_nothing(self):
        correct.add_correction(self.archive, self.rec_id, "tr-1", TEXT, C_TEXT)
        before = self.snapshot(self.root), self.snapshot(self.state) if self.state.exists() else None
        self.run_trial(FakeClient(answer([GOOD_ITEM])), "--machine-text", default_run=True)
        self.assertEqual((self.snapshot(self.root), self.snapshot(self.state) if self.state.exists() else None), before)


class TextFileTests(TrialBase):
    """--text-file (Aalto ASR trial, LOG 2026-12-01): lowercase text with no punctuation replaces the Transcription."""

    ASR = "pitää soittaa mikalle huomenna ja ostaa maitoa kaupasta eilen soitin mikalle kolme kertaa"

    def write_texts(self, texts):
        path = self.root.parent / "asr-texts.json"
        path.write_text(json.dumps(texts), encoding="utf-8")
        return str(path)

    def test_the_file_text_goes_to_the_model_and_the_header_names_the_file(self):
        client = FakeClient(answer([{**GOOD_ITEM, "span": "soittaa mikalle huomenna"}]))
        code, out, _ = self.run_trial(client, "--machine-text", "--prompt", "notes",
                                      "--text-file", self.write_texts({self.rec_id: self.ASR}))
        self.assertEqual(code, 0)
        self.assertIn(self.ASR, json.dumps(client.payloads[0], ensure_ascii=False))
        self.assertNotIn("Mikalle huomenna ja", json.dumps(client.payloads[0], ensure_ascii=False))
        self.assertIn("text file asr-texts.json", out[0])
        self.assertIn("text file test", out[0])

    def test_the_name_list_path_also_sends_the_file_text(self):
        """Bug seen 2026-12-01: --name-list ignored --text-file and sent the Whisper text (LOG, run (k))."""
        (self.root / "name-list.txt").write_text("Mikko: a neighbour\n", encoding="utf-8")
        client = FakeClient(answer([]))
        self.run_trial(client, "--machine-text", "--prompt", "notes", "--name-list", "on",
                       "--text-file", self.write_texts({self.rec_id: self.ASR}))
        self.assertIn(self.ASR, json.dumps(client.payloads[0], ensure_ascii=False))

    def test_a_span_with_added_capitals_and_punctuation_is_found(self):
        item = {**GOOD_ITEM, "span": "Soittaa Mikalle, huomenna.", "summary": "Call Mikko tomorrow."}
        _, out, _ = self.run_trial(FakeClient(answer([item])), "--machine-text", "--prompt", "notes",
                                   "--text-file", self.write_texts({self.rec_id: self.ASR}))
        self.assertFalse(any("NOT in the text" in line for line in out))

    def test_a_name_and_a_number_word_in_lowercase_text_pass_the_guard(self):
        item = {**GOOD_ITEM, "type": "memory", "span": "soitin mikalle kolme kertaa",
                "summary": "I called Mika 3 times."}
        _, out, _ = self.run_trial(FakeClient(answer([item])), "--machine-text", "--prompt", "notes",
                                   "--text-file", self.write_texts({self.rec_id: self.ASR}))
        self.assertIn("   summary (machine-written): I called Mika 3 times.", out)

    def test_a_record_missing_from_the_file_is_an_error(self):
        code, _, err = self.run_trial(never, "--machine-text", "--prompt", "notes",
                                      "--text-file", self.write_texts({"rec-0000000000000000": "x"}))
        self.assertEqual(code, 2)
        self.assertIn("not in the --text-file", err)

    def test_the_option_needs_machine_text(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            self.run_trial(never, "--text-file", self.write_texts({self.rec_id: self.ASR}))

    def test_without_the_option_the_span_check_still_needs_the_punctuation_free_match_to_be_exact(self):
        item = {**GOOD_ITEM, "span": "soittaa Mikalle, huomenna"}
        _, out, _ = self.run_trial(FakeClient(answer([item])), "--machine-text", "--prompt", "notes")
        self.assertIn("   CHECK: span is NOT in the text (invented?)", out)


class CapitaliseNamesTests(TextFileTests):
    """--capitalise-names (LOG 2026-12-01): Name list words get a capital first letter before the model."""

    def write_list(self):
        (self.root / "name-list.txt").write_text("Mikko: a neighbour\nnapit: earbuds\n", encoding="utf-8")

    def test_forms_of_a_capitalised_list_word_get_a_capital_and_other_words_do_not(self):
        self.assertEqual(trial.capitalise_names("soitin mikolle ja mikon napit", ["Mikko", "napit"]),
                         "soitin Mikolle ja Mikon napit")

    def test_the_model_gets_the_capitalised_text(self):
        self.write_list()
        client = FakeClient(answer([]))
        self.run_trial(client, "--machine-text", "--prompt", "notes", "--capitalise-names",
                       "--text-file", self.write_texts({self.rec_id: "eilen soitin mikolle"}))
        self.assertIn("eilen soitin Mikolle", json.dumps(client.payloads[0], ensure_ascii=False))

    def test_with_the_name_list_arm_the_model_gets_the_capitalised_text(self):
        self.write_list()
        client = FakeClient(answer([]))
        code, _, err = self.run_trial(client, "--machine-text", "--prompt", "notes", "--name-list", "on",
                                      "--capitalise-names",
                                      "--text-file", self.write_texts({self.rec_id: "eilen soitin mikolle"}))
        self.assertEqual(code, 0, err)
        self.assertIn("eilen soitin Mikolle", json.dumps(client.payloads[0], ensure_ascii=False))

    def test_no_name_list_file_is_an_error(self):
        code, _, err = self.run_trial(never, "--machine-text", "--prompt", "notes", "--capitalise-names",
                                      "--text-file", self.write_texts({self.rec_id: "x"}))
        self.assertEqual(code, 2)
        self.assertIn("need a Name list", err)


class FixNamesTests(TrialBase):
    """--fix-names (LOG 2026-12-01): a capitalised near-miss of a Name list name becomes the name."""

    def test_a_one_letter_miss_becomes_the_name_and_keeps_its_ending(self):
        text, fixes = trial.fix_names("Zade kysyi ja Zaden kirja", ["Sade", "napit"])
        self.assertEqual(text, "Sade kysyi ja Saden kirja")
        self.assertEqual(fixes, [("Zade", "Sade"), ("Zaden", "Saden")])

    def test_accents_are_ignored_and_the_list_spelling_is_written(self):
        self.assertEqual(trial.fix_names("Markita soitti", ["Markéta"])[0], "Markéta soitti")

    def test_lowercase_words_and_the_right_name_are_not_touched(self):
        self.assertEqual(trial.fix_names("zade ja Saden kirja", ["Sade"]), ("zade ja Saden kirja", []))

    def test_short_names_are_not_used(self):
        self.assertEqual(trial.fix_names("Ami tuli", ["Ari"])[0], "Ami tuli")

    def test_the_model_gets_the_fixed_text(self):
        (self.root / "name-list.txt").write_text("Mikko: a neighbour\n", encoding="utf-8")
        self.set_text("Soitin Miikolle eilen.")
        client = FakeClient(answer([]))
        _, out, _ = self.run_trial(client, "--machine-text", "--prompt", "notes", "--fix-names")
        self.assertIn("Soitin Mikkolle eilen.", json.dumps(client.payloads[0], ensure_ascii=False))
        self.assertIn(f"{self.rec_id}  name fixes 1: Miikolle -> Mikkolle", out)


class ScenesTrialTests(TrialBase):
    """ADR 0005 amendment (o): the two-arm trial `notes,scenes`. Fictional text."""

    SCENE_TEXT = "Katso, tässä on traktori. Traktori sanoo brum brum. Huomenna pitää viedä auto katsastukseen."
    SCENE = {"type": "memory", "other_name": "", "span": "", "summary": "Looking at a tractor.", "unsure": False,
             "scene": True, "span_start": "Katso, tässä", "span_end": "brum brum"}
    INNER = {"type": "memo", "other_name": "", "span": "Traktori sanoo brum brum", "summary": "Tractor noise.",
             "unsure": False, "scene": False, "span_start": "", "span_end": ""}
    LOST = {**SCENE, "span_start": "Katso, mopo", "summary": "Looking at a moped."}

    def setUp(self):
        super().setUp()
        self.set_text(self.SCENE_TEXT)

    def arms(self, scene_items):
        return SequenceClient(answer([self.INNER], gist="tractor"), answer(scene_items, gist="tractor"))

    def report(self):
        [path] = sorted((self.state / "summary-trials").glob("*"))
        return path.read_text(encoding="utf-8")

    def test_the_scenes_arm_sends_the_scenes_prompt_and_schema(self):
        client = self.arms([self.SCENE, self.INNER])
        self.run_trial(client, "--prompt", "notes,scenes")
        notes, scenes = client.payloads
        self.assertIs(notes["format"], trial.items.SCHEMA)
        self.assertIs(scenes["format"], trial.items.SCHEMAS["scenes"])
        self.assertEqual(scenes["messages"][0]["content"],
                         trial.items.build_messages(self.SCENE_TEXT, (), "scenes")[0]["content"])

    def test_the_terminal_shows_scene_counts_and_no_text(self):
        code, out, err = self.run_trial(self.arms([self.SCENE, self.INNER]), "--prompt", "notes,scenes")
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(out[1].startswith(f"{self.rec_id}  notes   items 1 (memo 1)"))
        self.assertTrue(out[1].endswith("unclear 0  scenes 0  in scene 0  scene anchor 0"))
        self.assertTrue(out[2].startswith(f"{self.rec_id}  scenes  items 1 (memory 1)"))
        self.assertTrue(out[2].endswith("unclear 0  scenes 1  in scene 1  scene anchor 0"))
        shown = "\n".join(out).casefold()
        for secret in ("traktori", "tractor", "katso", "brum"):
            self.assertNotIn(secret, shown)

    def test_the_report_lists_the_scene_and_every_dropped_item_with_its_text(self):
        self.run_trial(self.arms([self.SCENE, self.INNER, self.LOST]), "--prompt", "notes,scenes")
        report = self.report()
        self.assertIn("[memory, scene]", report)
        self.assertIn('span: "Katso, tässä on traktori. Traktori sanoo brum brum"', report)
        self.assertIn("DROPPED inside a scene: [memo]  summary: Tractor noise.", report)
        self.assertIn('   span: "Traktori sanoo brum brum"', report)
        self.assertIn("DROPPED scene: an anchor is not in the text: [memory]  summary: Looking at a moped.", report)
        self.assertIn('span_start: "Katso, mopo"  span_end: "brum brum"', report)

    def test_without_a_scenes_arm_the_terminal_has_no_scene_counts(self):
        _, out, _ = self.run_trial(SequenceClient(answer([self.INNER]), answer([self.INNER])),
                                   "--prompt", "grouped,notes")
        self.assertFalse(any("scene" in line for line in out))

    def test_the_exact_trial_command_sends_the_transcription_to_both_arms(self):
        correct.add_correction(self.archive, self.rec_id, "tr-1", self.SCENE_TEXT, "Katso, tässä on mopo.")
        client = self.arms([self.SCENE, self.INNER])
        code, out, err = self.run_trial(client, "--machine-text", "--prompt", "notes,scenes")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual([p["messages"][1]["content"] for p in client.payloads], [self.SCENE_TEXT] * 2)
        self.assertNotIn("mopo", json.dumps(client.payloads))
        self.assertTrue(out[2].endswith("scenes 1  in scene 1  scene anchor 0"))

    def test_fix_names_is_refused_with_two_prompts(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), self.assertRaises(SystemExit):
            trial.run([self.rec_id, "--machine-text", "--fix-names", "--prompt", "notes,scenes",
                       "--archive", str(self.root)], client=never, out=[].append)
        self.assertIn("--fix-names does not work with two or more prompts", err.getvalue())
