"""src/voice_archive/items.py and `va items` (ADR 0006, slice 1b). Fictional text, a fake Ollama.

No test reaches a network or a real Ollama (sockets are blocked in the base class).
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from datetime import datetime
from io import BytesIO
from unittest import mock

from voice_archive import archive as arch
from voice_archive import correct, importer, items, records
from voice_archive import name_list as names

from .base import EET, ArchiveTestCase

LATE = datetime(2026, 11, 20, 12, 0, 0, tzinfo=EET)
SEGMENTS = [
    {"start": 0.0, "end": 4.0, "text": " Pitää soittaa Mikalle huomenna.", "avg_logprob": -0.2, "no_speech_prob": 0.01},
    {"start": 4.0, "end": 9.5, "text": " Ostetaan maitoa kaupasta.", "avg_logprob": -0.2, "no_speech_prob": 0.01},
    {"start": 9.5, "end": 15.0, "text": " Muistan kun kävimme Prahassa.", "avg_logprob": -0.2, "no_speech_prob": 0.01},
]
TEXT = " ".join(s["text"].strip() for s in SEGMENTS)
TODO = {"type": "todo", "other_name": "", "span": "soittaa Mikalle huomenna",
        "summary": "Call Mikalle tomorrow.", "unsure": False}
MEMORY = {"type": "memory", "other_name": "", "span": "kävimme Prahassa",
          "summary": "Visited Prahassa.", "unsure": True}


def answer(found=(), quality="good", gist="phone call, shopping", **extra):
    response = {"message": {"role": "assistant",
                            "content": json.dumps({"text_quality": quality, "gist": gist, "items": list(found)})},
                "prompt_eval_count": 300, "eval_count": 80, "done_reason": "stop"}
    response.update(extra)
    return response


class FakeOllama:
    def __init__(self, response=None, error=None):
        self.response, self.error, self.payloads = response, error, []

    def __call__(self, payload):
        self.payloads.append(payload)
        if self.error:
            raise self.error
        return self.response


def never(payload):
    raise AssertionError("the model must not be called")


class ItemsBase(ArchiveTestCase):
    def setUp(self):
        super().setUp()
        self.make("t.mp3", b"template")
        importer.import_folder(self.archive, self.src, now=LATE)
        [self.path] = records.record_files(self.archive)
        self.rec_id = self.read()["id"]
        self.set_text(TEXT, SEGMENTS)
        self.lines = []

    def read(self):
        return json.loads(self.path.read_text(encoding="utf-8"))

    def write(self, record):
        self.path.write_text(json.dumps(record), encoding="utf-8")

    def set_text(self, text, segments=()):
        record = self.read()
        record["processing"] = {"transcription": "done", "items": "pending"}
        record["transcriptions"] = [{
            "id": "tr-1", "created_at": "2026-11-20T12:00:00+02:00", "engine": "dummy", "engine_version": "0",
            "model": "m", "model_sha256": "0" * 64, "device": "cpu", "compute_type": "none", "settings": {},
            "audio_sha256": record["audio"]["sha256"], "elapsed_seconds": 1.0, "text": text,
            "segments": [dict(s) for s in segments]}]
        self.write(record)

    def run_items(self, client, ids=None, again=False):
        return items.run_items(self.archive, ids or [self.rec_id], again, client, notice=self.lines.append,
                               sleep=lambda s: None)


class StoreTests(ItemsBase):
    def test_a_good_answer_stores_items_the_run_and_the_state(self):
        [outcome] = self.run_items(FakeOllama(answer([TODO, MEMORY])))
        self.assertEqual((outcome.status, outcome.items), ("done", 2))
        record = self.read()
        self.assertEqual(record["processing"]["items"], "done")
        self.assertEqual(record["derived_items"], [
            {"id": "it-1", "type": "todo", "other_name": "", "span": "soittaa Mikalle huomenna",
             "summary": "Call Mikalle tomorrow.", "unsure": False, "start": 0.0, "end": 4.0, "decision": "open"},
            {"id": "it-2", "type": "memory", "other_name": "", "span": "kävimme Prahassa",
             "summary": "Visited Prahassa.", "unsure": True, "start": 9.5, "end": 15.0, "decision": "open"}])
        run = record["items_run"]
        self.assertEqual((run["where"], run["model"], run["prompt"], run["transcription_id"], run["name_list"]),
                         ("local", "qwen3:14b", "notes", "tr-1", False))
        self.assertEqual((run["text_quality"], run["gist"], run["reasoning"], run["temperature"]),
                         ("good", "phone call, shopping", "none", 0))
        self.assertEqual(run["dropped"], {"items_span": 0, "summary_lines": 0, "gist": 0, "todo_questions": 0,
                                          "duplicates": 0})
        records.validate_record(record)

    def test_the_output_line_has_counts_and_no_text(self):
        self.run_items(FakeOllama(answer([TODO])))
        self.assertEqual(self.lines, [f"{self.rec_id}  local qwen3:14b  items 1  dropped span 0 line 0  tokens 300/80"])

    def test_the_change_log_has_no_text(self):
        self.run_items(FakeOllama(answer([TODO])))
        log = (self.archive.root / "changes.jsonl").read_text(encoding="utf-8") if (
            self.archive.root / "changes.jsonl").exists() else self.all_changes()
        self.assertIn('"command": "items"', log)
        for word in ("Mikalle", "soittaa", "maitoa"):
            self.assertNotIn(word, log)

    def all_changes(self):
        return "".join(p.read_text(encoding="utf-8") for p in self.archive.root.rglob("*.jsonl"))

    def test_a_span_that_is_not_in_the_text_drops_the_whole_item(self):
        invented = {**TODO, "span": "soittaa Pekalle maanantaina"}
        [outcome] = self.run_items(FakeOllama(answer([invented, MEMORY])))
        self.assertEqual(outcome.items, 1)
        record = self.read()
        self.assertEqual([i["id"] for i in record["derived_items"]], ["it-1"])
        self.assertEqual(record["derived_items"][0]["type"], "memory")
        self.assertEqual(record["items_run"]["dropped"]["items_span"], 1)
        self.assertIn("dropped span 1 line 0", self.lines[0])

    def test_a_guard_failure_drops_only_the_summary_line(self):
        wrong = {**TODO, "summary": "Call Mikalle on Friday at 8."}  # a day and a number that the span lacks
        self.run_items(FakeOllama(answer([wrong])))
        record = self.read()
        [item] = record["derived_items"]
        self.assertIsNone(item["summary"])
        self.assertEqual((item["type"], item["span"]), ("todo", "soittaa Mikalle huomenna"))
        self.assertEqual(record["items_run"]["dropped"]["summary_lines"], 1)
        self.assertIn("dropped span 0 line 1", self.lines[0])

    def test_a_gist_with_an_invented_name_is_dropped(self):
        self.run_items(FakeOllama(answer([TODO], gist="call to Zorblax")))
        record = self.read()
        self.assertIsNone(record["items_run"]["gist"])
        self.assertEqual(record["items_run"]["dropped"]["gist"], 1)

    def test_a_todo_from_a_question_and_a_duplicate_are_dropped(self):
        self.set_text("Pitääkö soittaa Mikalle huomenna? Muistan kun kävimme Prahassa.")
        question = {**TODO, "span": "Pitääkö soittaa Mikalle huomenna?"}
        inner = {**MEMORY, "span": "kävimme Prahassa"}
        outer = {**MEMORY, "span": "Muistan kun kävimme Prahassa."}
        self.run_items(FakeOllama(answer([question, inner, outer])))
        record = self.read()
        self.assertEqual([i["span"] for i in record["derived_items"]], ["Muistan kun kävimme Prahassa."])
        dropped = record["items_run"]["dropped"]
        self.assertEqual((dropped["todo_questions"], dropped["duplicates"]), (1, 1))

    def test_an_unclear_answer_is_done_with_no_items(self):
        self.run_items(FakeOllama(answer([TODO], quality="unclear")))
        record = self.read()
        self.assertEqual((record["processing"]["items"], record["derived_items"]), ("done", []))
        self.assertEqual((record["items_run"]["text_quality"], record["items_run"]["gist"]), ("unclear", None))

    def test_an_empty_text_is_done_without_a_model_call(self):
        self.set_text("   ")
        [outcome] = self.run_items(never)
        self.assertEqual((outcome.status, outcome.items), ("done", 0))
        self.assertEqual(self.read()["items_run"]["text_quality"], "empty")


class TimeTests(ItemsBase):
    def test_a_span_across_two_segments_gets_the_first_start_and_the_last_end(self):
        span = "huomenna. Ostetaan maitoa"
        self.run_items(FakeOllama(answer([{**TODO, "span": span, "summary": "Shopping."}])))
        [item] = self.read()["derived_items"]
        self.assertEqual((item["start"], item["end"]), (0.0, 9.5))

    def test_a_span_in_the_middle_segment_gets_that_segment(self):
        self.run_items(FakeOllama(answer([{**TODO, "span": "ostetaan maitoa", "summary": "Buy milk."}])))
        [item] = self.read()["derived_items"]
        self.assertEqual((item["start"], item["end"]), (4.0, 9.5))

    def test_segments_that_do_not_add_up_to_the_text_give_the_edges_of_the_whole_text(self):
        self.set_text(TEXT + " Lisää.", SEGMENTS)
        self.run_items(FakeOllama(answer([TODO])))
        [item] = self.read()["derived_items"]
        self.assertEqual((item["start"], item["end"]), (0.0, 15.0))

    def test_no_segments_give_no_times(self):
        self.set_text(TEXT, ())
        self.run_items(FakeOllama(answer([TODO])))
        [item] = self.read()["derived_items"]
        self.assertEqual((item["start"], item["end"]), (None, None))


class RequestTests(ItemsBase):
    def test_the_model_gets_the_transcription_never_a_correction(self):
        correct.add_correction(self.archive, self.rec_id, "tr-1", TEXT, "Mulle sopii, moi Pekka.", "")
        client = FakeOllama(answer([]))
        self.run_items(client)
        [payload] = client.payloads
        self.assertEqual(payload["messages"][1], {"role": "user", "content": TEXT})
        self.assertNotIn("Pekka", json.dumps(payload))

    def test_the_payload_has_the_schema_temperature_zero_and_no_thinking(self):
        client = FakeOllama(answer([]))
        self.run_items(client)
        [payload] = client.payloads
        self.assertEqual((payload["model"], payload["stream"], payload["format"], payload["think"]),
                         ("qwen3:14b", False, items.SCHEMA, False))
        self.assertEqual(payload["options"], {"temperature": 0, "num_ctx": 8192})

    def test_the_messages_hold_no_record_id_date_time_or_file_name(self):
        client = FakeOllama(answer([]))
        self.run_items(client)
        messages = json.dumps(client.payloads[0]["messages"])
        record = self.read()
        for secret in (self.rec_id, record["audio"]["sha256"], record["audio"]["relative_path"], "t.mp3",
                       record["sources"][0]["imported_at"][:10], "2026-11-20", "2026"):
            self.assertNotIn(secret, messages)

    def test_a_name_list_entry_goes_in_only_when_its_word_is_in_the_text(self):
        (self.archive.root / names.FILE).write_text("Mika: the neighbour\nZorblax: a made-up place\n", encoding="utf-8")
        client = FakeOllama(answer([]))
        self.run_items(client)
        system = client.payloads[0]["messages"][0]["content"]
        self.assertIn("- Mika: the neighbour", system)
        self.assertNotIn("Zorblax", system)
        self.assertTrue(self.read()["items_run"]["name_list"])

    def test_without_a_matching_entry_the_prompt_has_no_name_block(self):
        (self.archive.root / names.FILE).write_text("Zorblax: a made-up place\n", encoding="utf-8")
        client = FakeOllama(answer([]))
        self.run_items(client)
        self.assertNotIn("Name list.", client.payloads[0]["messages"][0]["content"])
        self.assertFalse(self.read()["items_run"]["name_list"])

    def test_the_name_list_guards_a_summary_line(self):
        (self.archive.root / names.FILE).write_text("Mika: the neighbour\n", encoding="utf-8")
        wrong = {**TODO, "summary": "Call Mika tomorrow."}  # the span has Mikalle: a form of Mika
        self.run_items(FakeOllama(answer([wrong])))
        self.assertEqual(self.read()["derived_items"][0]["summary"], "Call Mika tomorrow.")
        also = {**TODO, "span": "ostetaan maitoa", "summary": "Buy milk from Mika."}
        self.run_items(FakeOllama(answer([also])), again=True)
        self.assertIsNone(self.read()["derived_items"][0]["summary"])


class FailureTests(ItemsBase):
    def assert_untouched(self, before):
        self.assertEqual(self.read(), before)

    def test_ollama_down_leaves_the_record_pending(self):
        before = self.read()
        [outcome] = self.run_items(FakeOllama(error=items.ItemsError("cannot reach Ollama at x. Is it running?")))
        self.assertEqual(outcome.status, "pending")
        self.assert_untouched(before)
        self.assertIn("pending", self.lines[0])

    def test_a_bad_json_answer_leaves_the_record_pending(self):
        before = self.read()
        [outcome] = self.run_items(FakeOllama({"message": {"content": "not json"}, "prompt_eval_count": 1}))
        self.assertEqual(outcome.status, "pending")
        self.assert_untouched(before)
        self.assertNotIn("not json", " ".join(self.lines))

    def test_an_answer_with_no_message_leaves_the_record_pending(self):
        [outcome] = self.run_items(FakeOllama({"done": True}))
        self.assertEqual(outcome.status, "pending")

    def test_a_cut_answer_leaves_the_record_pending(self):
        [outcome] = self.run_items(FakeOllama(answer([TODO], done_reason="length")))
        self.assertEqual(outcome.status, "pending")

    def test_a_prompt_that_fills_the_context_leaves_the_record_pending(self):
        [outcome] = self.run_items(FakeOllama(answer([TODO], prompt_eval_count=7500)))
        self.assertEqual(outcome.status, "pending")
        self.assertIn("may be cut", outcome.detail)

    def test_one_failure_does_not_stop_the_next_record(self):
        self.make("u.mp3", b"second", folder=self.src)
        importer.import_folder(self.archive, self.src, now=LATE)
        other = next(p for p in records.record_files(self.archive) if p != self.path)
        record = json.loads(other.read_text(encoding="utf-8"))
        record["processing"] = {"transcription": "done", "items": "pending"}
        record["transcriptions"] = [{**self.read()["transcriptions"][0], "id": "tr-2",
                                     "audio_sha256": record["audio"]["sha256"]}]
        other.write_text(json.dumps(record), encoding="utf-8")
        calls = []

        def client(payload):
            calls.append(payload)
            if len(calls) == 1:
                raise items.ItemsError("cannot reach Ollama")
            return answer([TODO])
        outcomes = self.run_items(client, ids=[self.rec_id, record["id"]])
        self.assertEqual(sorted(o.status for o in outcomes), ["done", "pending"])

    def test_a_transcription_that_arrives_during_the_call_keeps_the_record_pending(self):
        def client(payload):
            record = self.read()
            record["transcriptions"].append({**record["transcriptions"][0], "id": "tr-2"})
            self.write(record)
            return answer([TODO])
        [outcome] = self.run_items(client)
        self.assertEqual(outcome.status, "pending")
        self.assertEqual(self.read()["processing"]["items"], "pending")
        self.assertIn("newer Transcription", outcome.detail)

    def test_a_missing_record_is_an_error(self):
        [outcome] = self.run_items(never, ids=["rec-0000000000000000"])
        self.assertEqual(outcome.status, "error")

    def test_a_schema_3_record_blocks_the_run(self):
        record = self.read()
        record["schema_version"] = 3
        del record["processing"]["items"], record["derived_items"]
        self.write(record)
        with self.assertRaises(arch.ArchiveError):
            self.run_items(never)


class SelectionTests(ItemsBase):
    def test_a_done_record_is_skipped_without_again(self):
        self.run_items(FakeOllama(answer([TODO])))
        [outcome] = self.run_items(never)
        self.assertEqual((outcome.status, outcome.detail), ("skipped", "Items already done"))

    def test_again_replaces_the_items(self):
        self.run_items(FakeOllama(answer([TODO])))
        self.run_items(FakeOllama(answer([MEMORY])), again=True)
        self.assertEqual([(i["id"], i["type"]) for i in self.read()["derived_items"]], [("it-1", "memory")])

    def test_again_keeps_a_record_with_a_decided_item(self):
        self.run_items(FakeOllama(answer([TODO])))
        record = self.read()
        record["derived_items"][0]["decision"] = "accepted"
        self.write(record)
        [outcome] = self.run_items(never, again=True)
        self.assertEqual(outcome.status, "skipped")
        self.assertIn("decision", outcome.detail)
        self.assertEqual(self.read(), record)

    def test_a_record_with_no_transcription_is_skipped(self):
        record = self.read()
        record["transcriptions"], record["processing"]["transcription"] = [], "pending"
        self.write(record)
        [outcome] = self.run_items(never, again=True)
        self.assertEqual((outcome.status, outcome.detail), ("skipped", "no Transcription yet"))

    def test_select_pending_picks_done_transcriptions_with_pending_items_and_honours_the_limit(self):
        self.assertEqual(items.select_pending(self.archive), [self.rec_id])
        self.assertEqual(items.select_pending(self.archive, limit=0), [])
        record = self.read()
        self.set_text("", ())
        record["processing"] = {"transcription": "pending", "items": "pending"}
        record["transcriptions"] = []
        self.write(record)
        self.assertEqual(items.select_pending(self.archive), [])
        self.set_text(TEXT, SEGMENTS)
        self.run_items(FakeOllama(answer([])))
        self.assertEqual(items.select_pending(self.archive), [])

    def test_an_unreadable_record_is_selected_so_the_run_reports_it(self):
        self.path.write_text("{not json", encoding="utf-8")
        self.assertEqual(items.select_pending(self.archive), [self.rec_id])
        [outcome] = self.run_items(never)
        self.assertEqual(outcome.status, "error")


class HostTests(ItemsBase):
    def test_a_host_that_is_not_this_machine_is_refused(self):
        for host in ("http://203.0.113.5:11434", "https://127.0.0.1:11434", "http://example.com"):
            with self.assertRaises(items.ItemsError):
                items.check_host(host)
        self.assertEqual(items.check_host("http://localhost:11434/"), "http://localhost:11434")
        with self.assertRaises(items.ItemsError):
            items.ollama_client("http://203.0.113.5:11434")

    def test_a_connection_error_names_the_host_and_no_body(self):
        client = items.ollama_client()
        with mock.patch.object(urllib.request.OpenerDirector, "open", side_effect=urllib.error.URLError("refused")):
            with self.assertRaises(items.ItemsError) as caught:
                client({"model": "m"})
        self.assertIn("Is it running", str(caught.exception))

    def test_an_http_error_body_is_not_shown(self):
        error = urllib.error.HTTPError("http://127.0.0.1:11434/api/chat", 500, "boom", {}, BytesIO(b"SECRET prompt text"))
        client = items.ollama_client()
        with mock.patch.object(urllib.request.OpenerDirector, "open", side_effect=error):
            with self.assertRaises(items.ItemsError) as caught:
                client({"model": "m"})
        self.assertEqual(str(caught.exception), "Ollama answered HTTP 500")

    def test_a_redirect_is_not_followed(self):
        handler = items._NoRedirect()
        self.assertIsNone(handler.redirect_request(None, None, 302, "Found", {}, "http://203.0.113.5/"))


class CliTests(ItemsBase):
    def cli(self, *args, client=None):
        with mock.patch.object(items, "ollama_client", return_value=client or never):
            return self.run_cli("items", *args, "--archive", str(self.root))

    def test_exactly_one_of_pending_or_again(self):
        for args in ((), ("--pending", "--again", self.rec_id)):
            code, _, err = self.cli(*args, client=never)
            self.assertEqual(code, 2, args)
            self.assertIn("exactly one of --pending or --again", err)

    def test_flag_rules(self):
        for args, message in (
                (("--again",), "--again needs Record ids or --all"),
                (("--again", self.rec_id, "--all"), "--again needs Record ids or --all"),
                (("--pending", self.rec_id), "--pending takes no Record ids"),
                (("--pending", "--all"), "--pending takes no Record ids"),
                (("--again", self.rec_id, "--limit", "2"), "--limit works only with --pending")):
            code, _, err = self.cli(*args)
            self.assertEqual(code, 2, args)
            self.assertIn(message, err)

    def test_pending_run_prints_counts_and_never_text(self):
        code, out, _ = self.cli("--pending", client=FakeOllama(answer([TODO])))
        self.assertEqual(code, 0)
        self.assertIn(f"{self.rec_id}  local qwen3:14b  items 1  dropped span 0 line 0  tokens 300/80", out)
        self.assertIn("1 done", out)
        for word in ("Mikalle", "soittaa", "maitoa", "phone call"):
            self.assertNotIn(word, out)

    def test_a_record_that_stays_pending_gives_exit_1(self):
        code, out, _ = self.cli("--pending", client=FakeOllama(error=items.ItemsError("cannot reach Ollama")))
        self.assertEqual(code, 1)
        self.assertIn("1 pending", out)

    def test_nothing_to_do_is_exit_0(self):
        self.cli("--pending", client=FakeOllama(answer([])))
        code, out, _ = self.cli("--pending")
        self.assertEqual(code, 0)
        self.assertIn("0 Record(s) to run", out)

    def test_again_all_runs_every_record(self):
        self.cli("--pending", client=FakeOllama(answer([TODO])))
        code, out, _ = self.cli("--again", "--all", client=FakeOllama(answer([MEMORY])))
        self.assertEqual(code, 0)
        self.assertEqual(self.read()["derived_items"][0]["type"], "memory")

    def test_limit_with_pending(self):
        code, out, _ = self.cli("--pending", "--limit", "1", client=FakeOllama(answer([])))
        self.assertEqual(code, 0)
        self.assertIn("1 Record(s), local model qwen3:14b", out)


class ShowTests(ItemsBase):
    def test_show_lists_the_items_with_the_machine_mark_and_an_audio_time(self):
        self.run_items(FakeOllama(answer([TODO, MEMORY])))
        code, out, _ = self.run_cli("show", self.rec_id, "--archive", str(self.root))
        self.assertEqual(code, 0)
        self.assertIn("machine-written, qwen3:14b, local model", out)
        self.assertIn("it-1  [todo]", out)
        self.assertIn("it-2  [memory]  UNSURE", out)
        self.assertIn("  summary: Call Mikalle tomorrow.", out)
        self.assertIn('  span: "soittaa Mikalle huomenna"', out)
        self.assertIn("audio 0:00-0:04", out)
        self.assertIn("audio 0:09-0:15", out)
        self.assertIn("gist: phone call, shopping", out)

    def test_show_marks_a_dropped_summary_line(self):
        wrong = {**TODO, "summary": "Call Mikalle on Friday at 8."}
        self.run_items(FakeOllama(answer([wrong])))
        _, out, _ = self.run_cli("show", self.rec_id, "--archive", str(self.root))
        self.assertIn("summary: (none; dropped by the check)", out)
        self.assertNotIn("Friday", out)

    def test_show_says_so_when_there_are_no_items(self):
        self.run_items(FakeOllama(answer([])))
        _, out, _ = self.run_cli("show", self.rec_id, "--archive", str(self.root))
        self.assertIn("no Items", out)

    def test_show_has_no_items_block_before_a_run(self):
        _, out, _ = self.run_cli("show", self.rec_id, "--archive", str(self.root))
        self.assertNotIn("Items (", out)
