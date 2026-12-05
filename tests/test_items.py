"""src/voice_archive/items.py and `va items` (ADR 0006, slice 1b). Fictional text, a fake Ollama.

No test reaches a network or a real Ollama (sockets are blocked in the base class).
"""

from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.request
from datetime import datetime
from io import BytesIO
from unittest import mock

from voice_archive import archive as arch
from voice_archive import correct, importer, items, records, sampling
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
    def test_library_includes_current_gist_without_hashing_or_exporting_the_transcription(self):
        self.run_items(FakeOllama(answer([TODO])))
        with mock.patch("voice_archive.verify.store.hash_file", side_effect=AssertionError("opened Original")):
            code, out, _ = self.run_cli("list", "--library", "--archive", str(self.root))
        self.assertEqual(code, 0)
        [row] = json.loads(out)
        self.assertEqual(row["id"], self.rec_id)
        self.assertEqual(row["gist"], "phone call, shopping")
        self.assertEqual(row["item_counts"], {"todo": 1, "memo": 0, "memory": 0})
        self.assertNotIn(TODO["span"], out)
        _, plain, _ = self.run_cli("list", "--json", "--archive", str(self.root))
        self.assertNotIn("gist", json.loads(plain)[0])
        self.assertNotIn("item_counts", json.loads(plain)[0])

        record = self.read()
        record["transcriptions"].append(dict(record["transcriptions"][0], id="tr-2"))
        self.write(record)
        _, stale, _ = self.run_cli("list", "--library", "--archive", str(self.root))
        self.assertIsNone(json.loads(stale)[0]["gist"])

    def test_library_keeps_older_records_and_ignores_a_non_string_gist(self):
        self.run_items(FakeOllama(answer()))
        record = self.read()
        record["items_run"]["gist"] = {"unrecognized": "private value"}
        self.write(record)
        code, malformed, _ = self.run_cli("list", "--library", "--archive", str(self.root))
        self.assertEqual(code, 0)
        self.assertIsNone(json.loads(malformed)[0]["gist"])

        record["schema_version"] = 2
        del record["transcriptions"]
        del record["items_run"]
        self.write(record)
        code, old, _ = self.run_cli("list", "--library", "--archive", str(self.root))
        self.assertEqual(code, 0)
        [row] = json.loads(old)
        self.assertEqual(row["id"], self.rec_id)
        self.assertIsNone(row["gist"])
        self.assertEqual(row["item_counts"], {"todo": 0, "memo": 0, "memory": 0})

    def test_library_counts_saved_edits_and_skips_dismissed_items(self):
        self.run_items(FakeOllama(answer([TODO, MEMORY])))
        record = self.read()
        record["derived_items"][0].update(type="memo", decision="edited")
        record["derived_items"][1]["decision"] = "dismissed"
        self.write(record)
        code, out, _ = self.run_cli("list", "--library", "--archive", str(self.root))
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)[0]["item_counts"], {"todo": 0, "memo": 1, "memory": 0})

    def test_library_identifies_the_source_even_when_no_items_were_extracted(self):
        def source():
            code, out, _ = self.run_cli("list", "--library", "--archive", str(self.root))
            self.assertEqual(code, 0)
            return json.loads(out)[0]["items_source"]

        self.assertIsNone(source())
        self.run_items(FakeOllama(answer()))
        self.assertEqual(source(), "local")
        record = self.read()
        record["processing"]["items_local"] = True
        self.write(record)
        self.assertEqual(source(), "local_only")
        del record["processing"]["items_local"]
        record["processing"]["items"] = "retry_cloud"
        self.write(record)
        self.assertEqual(source(), "retry_cloud")
        record["processing"]["items"] = "done"
        record["items_run"]["where"] = "cloud"
        self.write(record)
        self.assertEqual(source(), "cloud")

    def test_library_does_not_label_an_empty_transcription_as_local_model_output(self):
        self.set_text("")
        self.run_items(never)
        code, out, _ = self.run_cli("list", "--library", "--archive", str(self.root))
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)[0]["items_source"], "empty")

    def summary_rows(self):
        code, out, _ = self.run_cli("list", "--lines", "--archive", str(self.root))
        self.assertEqual(code, 0)
        return json.loads(out)

    def test_lines_list_every_item_with_current_text_decision_and_flags(self):
        self.assertEqual(self.summary_rows(), [])
        self.run_items(FakeOllama(answer([TODO, MEMORY])))
        record = self.read()
        record["derived_items"][0].update(type="memo", summary="Phone Mikalle.", decision="edited",
                                          model={"type": "todo", "other_name": None, "summary": TODO["summary"]})
        record["derived_items"][1].update(decision="dismissed", summary=None, scene=True)
        self.write(record)
        before = self.path.read_bytes()
        with mock.patch("voice_archive.verify.store.hash_file", side_effect=AssertionError("opened Original")):
            edited, dismissed = self.summary_rows()
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(edited["record_id"], self.rec_id)
        self.assertEqual((edited["item_id"], edited["type"], edited["summary"], edited["decision"]),
                         ("it-1", "memo", "Phone Mikalle.", "edited"))
        self.assertEqual(edited["model_summary"], TODO["summary"])
        self.assertEqual(edited["span"], TODO["span"])
        self.assertEqual(edited["flags"], [])
        self.assertEqual(edited["topics"], "phone call, shopping")
        self.assertEqual(edited["recorded_at_candidate"], record["time"]["recorded_at_candidate"])
        self.assertIsInstance(edited["start"], float)
        self.assertEqual(dismissed["decision"], "dismissed")
        self.assertIsNone(dismissed["summary"])
        self.assertIsNone(dismissed["model_summary"])
        self.assertEqual(dismissed["flags"], ["unsure", "scene", "no line"])

    def test_lines_mark_only_open_items_stale_after_a_newer_correction_or_transcription(self):
        self.run_items(FakeOllama(answer([TODO, MEMORY])))
        record = self.read()
        record["derived_items"][1]["decision"] = "accepted"
        self.write(record)
        self.assertEqual([row["flags"] for row in self.summary_rows()], [[], ["unsure"]])
        based_on, shown = correct.prepare(self.archive, self.rec_id)
        correct.add_correction(self.archive, self.rec_id, based_on, shown, "Korjattu teksti.")
        todo, memory = self.summary_rows()
        self.assertEqual(todo["flags"], ["stale"])
        self.assertEqual(memory["flags"], ["unsure"])

        record = self.read()
        newer = dict(record["transcriptions"][0], id="tr-2", created_at="2099-01-01T12:00:00+02:00")
        record["transcriptions"].append(newer)
        record["items_run"]["transcription_id"] = "tr-2"
        self.write(record)
        self.assertEqual([row["flags"] for row in self.summary_rows()], [[], ["unsure"]])
        record["items_run"]["transcription_id"] = "tr-1"
        self.write(record)
        self.assertEqual([row["flags"] for row in self.summary_rows()], [["stale"], ["unsure"]])

    def test_lines_skip_records_without_an_items_run_and_keep_undated_records(self):
        self.run_items(FakeOllama(answer([TODO])))
        record = self.read()
        record["time"]["recorded_at_candidate"] = None
        self.write(record)
        [row] = self.summary_rows()
        self.assertIsNone(row["recorded_at_candidate"])
        del record["items_run"]
        record["processing"]["items"] = "pending"
        self.write(record)
        self.assertEqual(self.summary_rows(), [])

    def test_a_good_answer_stores_items_the_run_and_the_state(self):
        [outcome] = self.run_items(FakeOllama(answer([TODO, MEMORY])))
        self.assertEqual((outcome.status, outcome.items), ("done", 2))
        record = self.read()
        self.assertEqual(record["processing"]["items"], "done")
        self.assertEqual(record["derived_items"], [
            {"id": "it-1", "type": "todo", "other_name": "", "span": "soittaa Mikalle huomenna",
             "summary": "Call Mikalle tomorrow.", "unsure": False, "start": 0.0, "end": 4.0, "decision": "open",
             "scene": False, "due": "huomenna"},
            {"id": "it-2", "type": "memory", "other_name": "", "span": "kävimme Prahassa",
             "summary": "Visited Prahassa.", "unsure": True, "start": 9.5, "end": 15.0, "decision": "open",
             "scene": False}])
        run = record["items_run"]
        self.assertEqual((run["where"], run["model"], run["prompt"], run["transcription_id"], run["name_list"]),
                         ("local", "qwen3:14b", "notes2", "tr-1", False))
        self.assertEqual((run["text_quality"], run["gist"], run["reasoning"], run["temperature"]),
                         ("good", "phone call, shopping", "none", 0))
        self.assertEqual(run["dropped"], {"items_span": 0, "summary_lines": 0, "gist": 0, "todo_questions": 0,
                                          "duplicates": 0, "scene_anchor": 0, "in_scene": 0})
        records.validate_record(record)

    def test_event_time_uses_current_clock_check_and_keeps_source_words(self):
        span = "Palauta kirjat ennen perjantaita."
        self.set_text(span)
        proposed = {**TODO, "span": span, "summary": "Return the books before Friday."}
        self.run_items(FakeOllama(answer([proposed])))
        stored = self.read()
        self.assertEqual(stored["derived_items"][0].get("due"), "ennen perjantaita")
        # Wednesday 18 November 2026. Friday was 20 November; this fixture was imported on Saturday.
        stored["sources"][0]["imported_at"] = "2026-11-21T11:00:00+02:00"
        stored["time"].update(recorded_at_candidate="2026-11-18T16:00:00+02:00",
                              recorded_at_status="clock-checked", recorded_at_conflict=False)
        self.write(stored)
        shown = self.show()
        self.assertIn('  Event time (as said): "ennen perjantaita" (2026-11-20, computed from Recorded time)'
                      ' (window passed before import)', shown)
        for status, conflict in (("clock-assumed", False), ("clock-checked", True)):
            with self.subTest(status=status, conflict=conflict):
                stored["time"].update(recorded_at_status=status, recorded_at_conflict=conflict)
                self.write(stored)
                shown = self.show()
                self.assertIn('  Event time (as said): "ennen perjantaita" (Recorded time untrusted)', shown)
                self.assertFalse(any("computed from Recorded time" in line for line in shown))
                self.assertFalse(any("window passed before import" in line for line in shown))

    def show(self):
        code, out, err = self.run_cli("show", self.rec_id, "--archive", str(self.root))
        self.assertEqual(code, 0, err)
        return out.splitlines()

    def test_changed_window_drops_summary_but_keeps_todo(self):
        span = "Palauta kirjat ensi viikolla."
        self.set_text(span)
        proposed = {**TODO, "span": span, "summary": "Return the books this week."}
        [outcome] = self.run_items(FakeOllama(answer([proposed])))
        [stored] = self.read()["derived_items"]
        self.assertEqual(stored["span"], span)
        self.assertIsNone(stored["summary"])
        self.assertEqual(outcome.dropped["summary_lines"], 1)

    def test_event_time_accepts_uppercase_ordinals(self):
        span = "File by 1ST June 2026."
        self.set_text(span)
        proposed = {**TODO, "span": span, "summary": "File by 1ST June 2026."}
        [outcome] = self.run_items(FakeOllama(answer([proposed])))
        self.assertEqual(outcome.status, "done")
        self.assertEqual(self.read()["derived_items"][0]["due"], "by 1ST June 2026")

    def test_vague_words_cannot_supply_a_deadline(self):
        span = "Palauta kirjat joskus myöhemmin."
        self.set_text(span)
        proposed = {**TODO, "span": span, "summary": "Return the books next week.", "due": "next week"}
        self.run_items(FakeOllama(answer([proposed])))
        [stored] = self.read()["derived_items"]
        self.assertNotIn("due", stored)
        self.assertIsNone(stored["summary"])
        self.assertFalse(any("Event time" in line for line in self.show()))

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
        data = b"Zorblax: a made-up place\n"
        (self.archive.root / names.FILE).write_bytes(data)
        client = FakeOllama(answer([]))
        self.run_items(client)
        self.assertNotIn("Name list.", client.payloads[0]["messages"][0]["content"])
        self.assertFalse(self.read()["items_run"]["name_list"])
        self.assertEqual(self.read()["items_run"]["name_list_sha256"], hashlib.sha256(data).hexdigest())

    def test_gate_requires_the_name_list_before_calling_any_model(self):
        digest = hashlib.sha256(b"Mika: fictional neighbour\n").hexdigest()
        with self.assertRaisesRegex(arch.ArchiveError, "differs from the gate digest"):
            items.run_items(self.archive, [self.rec_id], False, never, name_list_sha256=digest)
        (self.archive.root / names.FILE).write_text("Mika: other note\n", encoding="utf-8")
        with self.assertRaisesRegex(arch.ArchiveError, "differs from the gate digest"):
            items.run_items(self.archive, [self.rec_id], False, never, name_list_sha256=digest)
        self.assertIsNone(self.read().get("items_run"))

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

    def test_batch_keeps_pre_pilot_unread_records_unless_excluded(self):
        record = self.read()
        record["sources"].append(dict(record["sources"][0], imported_at="2026-12-07T10:00:00+02:00"))
        self.write(record)
        args = ("--pending", "--keep-unread-before", "2026-12-06")
        code, out, _ = self.cli(*args)
        self.assertEqual(code, 0)
        self.assertIn("0 Record(s) to run", out)
        self.assertEqual(self.read()["processing"]["items"], "pending")

        folder = sampling.labels_folder(self.archive)
        folder.mkdir()
        (folder / sampling.EXCLUDED_NAME).write_text(self.rec_id + "\n", encoding="utf-8")
        code, out, _ = self.cli(*args, client=FakeOllama(answer()))
        self.assertEqual(code, 0)
        self.assertIn("1 done", out)

    def test_batch_includes_a_record_first_imported_on_the_cutoff(self):
        record = self.read()
        record["sources"][0]["imported_at"] = "2026-12-06T00:01:00+02:00"
        self.write(record)
        code, out, _ = self.cli("--pending", "--keep-unread-before", "2026-12-06", client=FakeOllama(answer()))
        self.assertEqual(code, 0)
        self.assertIn("1 done", out)

    def test_batch_keeps_a_new_explicitly_sampled_test_record(self):
        record = self.read()
        record["sources"][0]["imported_at"] = "2026-12-07T10:00:00+02:00"
        self.write(record)
        folder = sampling.labels_folder(self.archive)
        folder.mkdir()
        (folder / sampling.FILE_NAME).write_text(
            json.dumps({"id": self.rec_id, "group": "test"}) + "\n", encoding="utf-8")
        code, out, _ = self.cli("--pending", "--keep-unread-before", "2026-12-06")
        self.assertEqual(code, 0)
        self.assertIn("0 Record(s) to run", out)
        self.assertEqual(self.read()["processing"]["items"], "pending")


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


# ---- scenes (ADR 0005 amendment (o)): one memory per scene of speech to a child. Fictional text. -------------

SCENE_SEGMENTS = [
    {"start": 0.0, "end": 5.0, "text": " Katso, tässä on traktori.", "avg_logprob": -0.2, "no_speech_prob": 0.01},
    {"start": 5.0, "end": 10.0, "text": " Traktori sanoo brum brum.", "avg_logprob": -0.2, "no_speech_prob": 0.01},
    {"start": 10.0, "end": 16.0, "text": " Nyt syödään puuroa, avaa suu.", "avg_logprob": -0.2, "no_speech_prob": 0.01},
    {"start": 16.0, "end": 22.0, "text": " Huomenna pitää viedä auto katsastukseen.", "avg_logprob": -0.2,
     "no_speech_prob": 0.01},
]
SCENE_TEXT = " ".join(s["text"].strip() for s in SCENE_SEGMENTS)
SCENE = {"type": "memory", "other_name": "", "span": "", "summary": "Looking at a tractor and eating porridge.",
         "unsure": False, "scene": True, "span_start": "Katso, tässä on", "span_end": "avaa suu"}
INNER = {"type": "memo", "other_name": "", "span": "Traktori sanoo brum brum", "summary": "The tractor goes brum.",
         "unsure": False, "scene": False, "span_start": "", "span_end": ""}
OUTSIDE = {"type": "todo", "other_name": "", "span": "Huomenna pitää viedä auto katsastukseen",
           "summary": "Take the car to the inspection.", "unsure": False, "scene": False, "span_start": "",
           "span_end": ""}
SCENE_SPAN = "Katso, tässä on traktori. Traktori sanoo brum brum. Nyt syödään puuroa, avaa suu"


class PromptPinTests(ItemsBase):
    """`notes` is the product default and the baseline arm: adding `scenes` must not change a byte of it."""

    def test_the_old_prompts_and_the_schema_are_unchanged(self):
        pinned = {
            "notes": "6c6be98d8e4f04a6820ce2c677a0746960893e8ba4c5465efd966364bbf3eca8",
            "a2b": "50c4dd1ba0ed8d166b0ee7bb85e2996834126944510fde51ed3c0887fbe56711",
            "grouped": "c50237fedb1c0c2c5ea07d3d54d994470132c3461251299c78e9778eed9f4ab6",
            "notes_fi": "3d69c8fb27124c151d11835774be54ffbb7cc9b7e1dda27771103621ec8613df",
            "fewshot": "a3bb6e0f5b59f44095d68bc8eebba15fc836cced3743000f15fe56fba937afba",
        }
        for name, digest in pinned.items():
            self.assertEqual(hashlib.sha256(items.PROMPTS[name].encode()).hexdigest(), digest, name)
            self.assertIs(items.SCHEMAS[name], items.SCHEMA)
        self.assertEqual(hashlib.sha256(json.dumps(items.SCHEMA).encode()).hexdigest(),
                         "9ed37fc539ba37ad9429c50778ac1b13f06b74dd687366b911beff45993d15ea")

    def test_the_default_is_notes2(self):
        self.assertEqual(items.DEFAULT_PROMPT, "notes2")

    def test_notes3_changes_only_the_memory_and_memo_lines_of_notes2(self):
        old = items.PROMPTS["notes2"].splitlines()
        new = items.PROMPTS["notes3"].splitlines()
        self.assertEqual([line for line in new if line not in old], [
            "- memory: something that happened, including what a child says or does, even with the speaker's comment",
            "  on it.",
            "- memo: an idea, opinion, plan idea or fact to keep that is not an account of something that happened."])
        self.assertEqual(len([line for line in old if line not in new]), 3)
        self.assertEqual(len(new), len(old))

    def test_only_scenes_has_the_new_type_lines_and_the_scene_fields(self):
        scenes = items.PROMPTS["scenes"]
        self.assertIn("a family moment recorded as it happens", scenes)
        self.assertIn("the speaker's own thought, idea or note to self", scenes)
        self.assertIn('"span_start"', scenes)
        self.assertNotIn("a family moment recorded as it happens", items.PROMPTS["notes"])
        fields = items.SCHEMAS["scenes"]["properties"]["items"]["items"]
        self.assertEqual(set(fields["required"]) - set(items.SCHEMA["properties"]["items"]["items"]["required"]),
                         {"scene", "span_start", "span_end"})

    def test_the_scenes_prompt_sends_the_scenes_schema(self):
        system = items.build_messages(SCENE_TEXT, (), "scenes")[0]["content"]
        self.assertIn('"span_end"', system)
        with mock.patch.object(items, "DEFAULT_PROMPT", "scenes"):
            payload = items.local_payload(SCENE_TEXT, (), "qwen3:14b")
        self.assertIs(payload["format"], items.SCHEMAS["scenes"])
        self.assertIn('"span_end"', payload["messages"][0]["content"])


class ParseSceneTests(ItemsBase):
    def test_an_item_without_scene_keys_is_fine(self):
        data = items.parse_answer(json.dumps({"text_quality": "good", "gist": "", "items": [TODO]}))
        self.assertEqual(data["items"], [TODO])

    def test_a_scene_with_a_bad_anchor_type_is_a_bad_answer(self):
        for bad in ({**SCENE, "scene": "yes"}, {**SCENE, "span_end": None}, {**SCENE, "span_start": 3}):
            with self.assertRaises(items.BadAnswer):
                items.parse_answer(json.dumps({"text_quality": "good", "gist": "", "items": [bad]}))


class SceneTests(ItemsBase):
    def setUp(self):
        super().setUp()
        self.set_text(SCENE_TEXT, SCENE_SEGMENTS)
        patcher = mock.patch.object(items, "DEFAULT_PROMPT", "scenes")
        patcher.start()
        self.addCleanup(patcher.stop)

    def stored(self, found):
        [outcome] = self.run_items(FakeOllama(answer(found, gist="tractor, porridge, car")))
        self.assertEqual(outcome.status, "done")
        record = self.read()
        records.validate_record(record)
        return record["derived_items"], record["items_run"]["dropped"]

    def test_a_scene_becomes_one_memory_with_a_built_span_and_times(self):
        stored, dropped = self.stored([SCENE, INNER, OUTSIDE])
        self.assertEqual([(i["type"], i["scene"]) for i in stored], [("memory", True), ("todo", False)])
        scene = stored[0]
        self.assertEqual((scene["span"], scene["start"], scene["end"]), (SCENE_SPAN, 0.0, 16.0))
        self.assertEqual(scene["summary"], SCENE["summary"])
        self.assertNotIn("span_start", scene)
        self.assertNotIn("span_end", scene)
        self.assertEqual((dropped["in_scene"], dropped["scene_anchor"]), (1, 0))
        self.assertEqual(self.read()["items_run"]["prompt"], "scenes")

    def test_a_scene_is_always_a_memory(self):
        stored, _ = self.stored([{**SCENE, "type": "memo", "other_name": "x"}])
        self.assertEqual((stored[0]["type"], stored[0]["other_name"]), ("memory", ""))

    def test_an_anchor_not_in_the_text_drops_only_the_scene(self):
        stored, dropped = self.stored([{**SCENE, "span_start": "Katso, tässä on mopo"}, INNER, OUTSIDE])
        self.assertEqual([i["type"] for i in stored], ["memo", "todo"])
        self.assertEqual((dropped["scene_anchor"], dropped["in_scene"]), (1, 0))
        self.assertIn("scene anchor 1", self.lines[0])

    def test_an_end_anchor_before_the_start_anchor_drops_the_scene(self):
        stored, dropped = self.stored([{**SCENE, "span_start": "avaa suu", "span_end": "Katso"}])
        self.assertEqual((stored, dropped["scene_anchor"]), ([], 1))

    def test_an_empty_anchor_drops_the_scene(self):
        stored, dropped = self.stored([{**SCENE, "span_end": "  "}])
        self.assertEqual((stored, dropped["scene_anchor"]), ([], 1))

    def test_the_first_end_match_after_the_start_wins(self):
        stored, _ = self.stored([{**SCENE, "span_end": "traktori"}])
        self.assertEqual(stored[0]["span"], "Katso, tässä on traktori")

    def test_one_sentence_scene_with_the_same_start_and_end_anchor(self):
        stored, _ = self.stored([{**SCENE, "span_start": "avaa suu", "span_end": "avaa suu",
                                  "summary": "Eating porridge."}])
        self.assertEqual((stored[0]["span"], stored[0]["start"], stored[0]["end"]), ("avaa suu", 10.0, 16.0))

    def test_anchors_ignore_case_and_white_space(self):
        stored, _ = self.stored([{**SCENE, "span_start": "katso,  TÄSSÄ on"}])
        self.assertEqual(stored[0]["span"], SCENE_SPAN)

    def test_of_two_overlapping_scenes_the_longer_stays(self):
        short = {**SCENE, "span_start": "Traktori sanoo", "span_end": "puuroa", "summary": "Tractor and porridge."}
        stored, dropped = self.stored([short, SCENE])
        self.assertEqual([i["span"] for i in stored], [SCENE_SPAN])
        self.assertEqual(dropped["duplicates"], 1)

    def test_two_separate_scenes_both_stay(self):
        first = {**SCENE, "span_end": "brum brum", "summary": "Looking at a tractor."}
        second = {**SCENE, "span_start": "Nyt syödään", "summary": "Eating porridge."}
        stored, _ = self.stored([first, second])
        self.assertEqual([(i["start"], i["end"]) for i in stored], [(0.0, 10.0), (10.0, 16.0)])

    def test_an_item_only_partly_inside_a_scene_stays(self):
        across = {**INNER, "type": "todo", "span": "avaa suu. Huomenna pitää", "summary": "Open."}
        stored, dropped = self.stored([SCENE, across])
        self.assertEqual([i["scene"] for i in stored], [True, False])
        self.assertEqual(dropped["in_scene"], 0)

    def test_the_guard_checks_the_scene_summary_against_the_whole_scene(self):
        stored, dropped = self.stored([{**SCENE, "summary": "Ate porridge with Pekka."}])
        self.assertIsNone(stored[0]["summary"])
        self.assertEqual(dropped["summary_lines"], 1)

    def test_a_text_that_changes_length_when_folded_drops_the_scene(self):
        text = "Katso, Straße on tässä. Avaa suu."
        self.set_text(text)
        stored, dropped = self.stored([{**SCENE, "span_start": "Katso", "span_end": "Avaa suu",
                                        "summary": "Looking."}])
        self.assertEqual((stored, dropped["scene_anchor"]), ([], 1))

    def test_the_output_line_counts_in_scene_drops(self):
        self.stored([SCENE, INNER])
        self.assertIn("in scene 1", self.lines[0])
        self.assertNotIn("brum", self.lines[0])

    def test_show_labels_a_scene(self):
        self.stored([SCENE, OUTSIDE])
        _, out, _ = self.run_cli("show", self.rec_id, "--archive", str(self.root))
        self.assertIn("it-1  [memory, scene]", out)
        self.assertIn("it-2  [todo]", out)
        self.assertIn("audio 0:00-0:16", out)

    def test_show_reads_an_old_item_without_the_scene_key(self):
        self.stored([OUTSIDE])
        record = self.read()
        del record["derived_items"][0]["scene"]
        self.write(record)
        _, out, _ = self.run_cli("show", self.rec_id, "--archive", str(self.root))
        self.assertIn("it-1  [todo]", out)
