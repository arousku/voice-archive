"""The Todo pass in `va items` (ADR 0008, slice T1). Fictional text, a fake helper, a fake Ollama.

No test makes a real send: every helper is tests/fake_privatemode_helper.py (tests/base.py blocks sockets).
The expected values are written out by hand, not taken from the code under test.
"""

from __future__ import annotations

import hashlib
import json
import sys
from unittest import mock

from voice_archive import cloud, correct, items, labels, local, records, sampling, todo_pass, verify
from voice_archive.archive import ArchiveError

from .test_cloud import FAKE_HELPER, FAKE_KEY, CloudBase, cloud_out
from .test_items import MEMORY, SEGMENTS, TEXT, TODO, FakeOllama, answer, never

# The ADR 0008 Q7 digest, copied from the ADR (not from the module).
ADR_SHA256 = "70aaae555e79e62f5091bc84cbb1a2576e2a0e261ea7bbeb0ea8d3ea1542c8eb"
PROVENANCE = {"prompt": "m4-todo-span-child", "model": "glm-5.3", "reasoning": "low"}


def todo(span, summary="Do it later", unsure=False):
    return {"type": "todo", "other_name": "", "span": span, "summary": summary, "unsure": unsure}


SAME = todo("soittaa Mikalle huomenna", "Phone Mikalle tomorrow")  # the notes2 TODO Span
ON_MEMORY = todo("kävimme Prahassa", "Go to Prahassa")  # the notes2 MEMORY Span: kept (Memory not compared)
NEW = todo("Ostetaan maitoa kaupasta", "Buy milk from the shop")
MEMO = {"type": "memo", "other_name": "", "span": "Muistan kun kävimme Prahassa", "summary": "Prague", "unsure": False}
INEXACT = todo("ostetaan maitoa")  # case differs from the text: the literal-Span rule drops it
NOTES = {"stdout": cloud_out([TODO, MEMORY])}
PASS = {"stdout": cloud_out([SAME, ON_MEMORY, NEW, MEMO, INEXACT], gist="pass gist", tokens=(900, 120))}


class PassBase(CloudBase):
    def run_pass(self, *scenarios, client=never, ids=None, again=False, on=True, skip=frozenset(), cloud_only=False):
        return items.run_items(self.archive, ids or [self.rec_id], again, client, notice=self.lines.append,
                               sleep=lambda s: None, cloud=self.route(*scenarios), todo_pass=on, pass_skip=skip,
                               cloud_only=cloud_only)

    def models(self):
        return [(c["stdin"]["model"], c["stdin"]["reasoning_effort"]) for c in self.calls()]

    def set_processing(self, **changes):
        record = self.read()
        record["processing"].update(changes)
        self.write(record)

    def failed_pass(self):
        """A done cloud Record with the notes2 Items and the retry mark."""
        [outcome] = self.run_pass(NOTES, {"exit": 6})
        self.assertEqual(outcome.todo_pass, "failed")
        self.capture.unlink()
        self.lines.clear()


class PassRunTests(PassBase):
    def test_a_new_cloud_record_gets_the_pass_merged_into_its_notes2_items(self):
        [outcome] = self.run_pass(NOTES, PASS)
        record = self.read()
        self.assertEqual([(i["id"], i["type"], i["span"]) for i in record["derived_items"]],
                         [("it-1", "todo", "soittaa Mikalle huomenna"), ("it-2", "memory", "kävimme Prahassa"),
                          ("it-3", "todo", "kävimme Prahassa"), ("it-4", "todo", "Ostetaan maitoa kaupasta")])
        self.assertNotIn("todo_pass", record["derived_items"][0])
        self.assertNotIn("todo_pass", record["derived_items"][1])
        self.assertEqual([i["todo_pass"] for i in record["derived_items"][2:]], [PROVENANCE, PROVENANCE])
        self.assertEqual(record["derived_items"][3]["summary"], "Buy milk from the shop")
        run = record["items_run"]
        self.assertEqual((run["prompt"], run["model"], run["reasoning"], run["gist"]),
                         ("notes2", "glm-5.3-flash", "none", "phone call, shopping"))
        info = run["todo_pass"]
        self.assertEqual((info["prompt"], info["prompt_sha256"], info["model"], info["reasoning"],
                          info["temperature"], info["text_quality"], info["added"]),
                         ("m4-todo-span-child", ADR_SHA256, "glm-5.3", "low", 0.2, "good", 2))
        self.assertEqual((info["dropped"]["non_todo_or_inexact"], info["dropped"]["already_present"]), (2, 1))
        self.assertEqual(record["processing"], {"transcription": "done", "items": "done"})
        self.assertEqual((outcome.status, outcome.todo_pass, outcome.pass_added), ("done", "added", 2))
        self.assertEqual(self.lines, [f"{self.rec_id}  cloud glm-5.3-flash  items 4  dropped span 0 line 0  "
                                      "tokens 410/95  todo pass +2 (dropped non-todo 2, present 1)  tokens 900/120"])
        records.validate_record(record)

    def test_the_pass_payload_is_glm_5_3_low_and_holds_no_id_date_time_or_correction(self):
        correct.add_correction(self.archive, self.rec_id, "tr-1", TEXT, "Mulle sopii, moi Pekka.", "")
        self.run_pass(NOTES, PASS)
        self.assertEqual(self.models(), [("glm-5.3-flash", "none"), ("glm-5.3", "low")])
        payload = self.calls()[1]["stdin"]
        self.assertEqual(payload["temperature"], 0.2)
        self.assertEqual(payload["response_format"]["json_schema"]["schema"], items.SCHEMA)
        system, user = payload["messages"]
        self.assertEqual(user, {"role": "user", "content": TEXT})
        self.assertTrue(system["content"].startswith("Read one machine-made transcript of a voice recording."))
        self.assertIn("return explicit and vague Todos.", system["content"])
        sent = json.dumps(payload, ensure_ascii=False)
        record = self.read()
        for secret in (self.rec_id, record["audio"]["sha256"], record["audio"]["relative_path"], "t.mp3",
                       "2026", "12:00", "Pekka", "Mulle sopii", FAKE_KEY, str(self.key)):
            self.assertNotIn(secret, sent)

    def test_each_send_has_one_log_line_with_its_own_model_and_no_text(self):
        self.run_pass(NOTES, PASS)
        lines = self.log_lines()
        self.assertEqual([(l["record"], l["model"], l["reasoning"], l["error"]) for l in lines],
                         [(self.rec_id, "glm-5.3-flash", "none", None), (self.rec_id, "glm-5.3", "low", None)])
        raw = self.log.read_text(encoding="utf-8")
        for word in ("Mikalle", "maitoa", "Prahassa", "pass gist", FAKE_KEY):
            self.assertNotIn(word, raw)

    def test_the_change_log_line_has_counts_and_no_text(self):
        self.run_pass(NOTES, PASS)
        raw = (self.archive.root / "history" / "changes.jsonl").read_text(encoding="utf-8")
        line = json.loads(raw.splitlines()[-1])
        self.assertEqual(line["todo_pass"]["added"], 2)
        for word in ("Mikalle", "maitoa", "Prahassa", "pass gist"):
            self.assertNotIn(word, raw)

    def test_the_switch_off_sends_only_notes2(self):
        [outcome] = self.run_pass(NOTES, PASS, on=False)
        self.assertEqual(self.models(), [("glm-5.3-flash", "none")])
        record = self.read()
        self.assertNotIn("todo_pass", record["items_run"])
        self.assertNotIn("todo_pass", record["processing"])  # not in scope: no mark
        self.assertEqual(outcome.todo_pass, "")

    def test_the_pass_switch_without_the_cloud_sends_nothing(self):
        [outcome] = items.run_items(self.archive, [self.rec_id], False, FakeOllama(answer([TODO])),
                                    notice=self.lines.append, sleep=lambda s: None, todo_pass=True)
        self.assertEqual((outcome.where, self.calls()), ("local", []))
        self.assertNotIn("todo_pass", self.read()["processing"])

    def test_an_items_local_record_gets_no_pass(self):
        self.set_processing(items_local=True)
        [outcome] = self.run_pass(NOTES, PASS, client=FakeOllama(answer([TODO])))
        self.assertEqual((outcome.status, outcome.where, outcome.todo_pass, self.calls()), ("done", "local", "", []))
        self.assertEqual(self.read()["processing"], {"transcription": "done", "items": "done", "items_local": True})

    def test_a_local_answer_gets_no_pass_and_the_mark(self):
        [outcome] = self.run_pass({"exit": 3}, PASS, client=FakeOllama(answer([TODO])))
        self.assertEqual(self.models(), [("glm-5.3-flash", "none")])  # the notes2 attempt only
        record = self.read()
        self.assertEqual(record["processing"], {"transcription": "done", "items": "retry_cloud", "todo_pass": "retry"})
        self.assertNotIn("todo_pass", record["items_run"])
        self.assertEqual(outcome.todo_pass, "waits")
        records.validate_record(record)

    def test_a_cloud_retry_of_a_local_answer_runs_both_chats_and_clears_the_mark(self):
        self.run_pass({"exit": 3}, client=FakeOllama(answer([TODO])))
        self.capture.unlink()
        [outcome] = self.run_pass(NOTES, PASS)
        self.assertEqual(self.models(), [("glm-5.3-flash", "none"), ("glm-5.3", "low")])
        record = self.read()
        self.assertEqual(record["processing"], {"transcription": "done", "items": "done"})
        self.assertEqual(len(record["derived_items"]), 4)

    def test_an_empty_text_sends_nothing_and_has_an_empty_pass_result(self):
        self.set_text("   ", [])
        [outcome] = self.run_pass(NOTES, PASS)
        self.assertEqual(self.calls(), [])
        record = self.read()
        self.assertEqual((record["items_run"]["todo_pass"]["text_quality"], record["items_run"]["todo_pass"]["added"]),
                         ("empty", 0))
        self.assertNotIn("todo_pass", record["processing"])

    def test_the_pass_runs_after_an_unclear_notes2_answer_and_keeps_its_quality(self):
        self.run_pass({"stdout": cloud_out(quality="unclear", gist="")}, {"stdout": cloud_out([NEW])})
        run = self.read()["items_run"]
        self.assertEqual((run["text_quality"], run["todo_pass"]["text_quality"], run["todo_pass"]["added"]),
                         ("unclear", "good", 1))

    def test_a_question_todo_and_a_bad_summary_line_are_handled_as_in_notes2(self):
        text = "Soitetaanko Mikalle huomenna? Ostetaan maitoa kaupasta."
        self.set_text(text, [{"start": 0.0, "end": 5.0, "text": text, "avg_logprob": -0.2, "no_speech_prob": 0.0}])
        question = todo("Soitetaanko Mikalle huomenna?", "Call Mikalle tomorrow")
        guarded = todo("Ostetaan maitoa kaupasta", "Buy milk for Pekka on Friday")
        self.run_pass({"stdout": cloud_out([])}, {"stdout": cloud_out([question, guarded])})
        record = self.read()
        self.assertEqual([(i["span"], i["summary"]) for i in record["derived_items"]],
                         [("Ostetaan maitoa kaupasta", None)])
        dropped = record["items_run"]["todo_pass"]["dropped"]
        self.assertEqual((dropped["todo_questions"], dropped["summary_lines"]), (1, 1))


class PassFailureTests(PassBase):
    def test_a_failed_pass_keeps_the_notes2_items_and_sets_the_mark(self):
        for scenario in ({"exit": 6}, {"exit": 5}, {"stdout": cloud_out([NEW], finish="length")},
                         {"stdout": "not json"}):
            with self.subTest(scenario=scenario):
                self.reset()
                [outcome] = self.run_pass(NOTES, scenario)
                record = self.read()
                self.assertEqual([i["span"] for i in record["derived_items"]],
                                 ["soittaa Mikalle huomenna", "kävimme Prahassa"])
                self.assertEqual(record["processing"],
                                 {"transcription": "done", "items": "done", "todo_pass": "retry"})
                self.assertNotIn("todo_pass", record["items_run"])
                self.assertEqual((outcome.status, outcome.where, outcome.todo_pass), ("done", "cloud", "failed"))
                self.assertIn("todo pass failed: retry mark set", self.lines[-1])
                records.validate_record(record)

    def test_a_run_wide_pass_failure_sends_the_rest_of_the_run_local_with_the_mark(self):
        second, second_path = self.add_record()
        outcomes = self.run_pass(NOTES, {"exit": 4}, PASS, client=FakeOllama(answer([TODO])),
                                 ids=[self.rec_id, second])
        self.assertEqual(len(self.calls()), 2)  # notes2 and the failed pass of the first Record; nothing after
        self.assertIn("WARNING: Privatemode attestation failed; not retried.", self.lines)
        self.assertEqual([o.where for o in outcomes], ["cloud", "local"])
        other = json.loads(second_path.read_text(encoding="utf-8"))
        self.assertEqual(other["processing"], {"transcription": "done", "items": "retry_cloud", "todo_pass": "retry"})

    def test_a_run_wide_failure_stops_the_retry_of_a_marked_record_later_in_the_run(self):
        self.failed_pass()  # the marked `done` Record
        pending, _ = self.add_record()
        marked, sends = self.path.read_bytes(), len(self.log_lines())
        outcomes = self.run_pass({"exit": 4}, PASS, client=FakeOllama(answer([TODO])), ids=[pending, self.rec_id])
        self.assertEqual([o.record_id for o in outcomes], [pending, self.rec_id])
        self.assertEqual((len(self.calls()), len(self.log_lines()) - sends), (1, 1))  # the failed notes2 only
        self.assertEqual((outcomes[1].status, outcomes[1].detail),
                         ("pending", "cloud down in this run; retry mark kept"))
        self.assertEqual(self.path.read_bytes(), marked)

    def test_a_bad_pass_answer_does_not_stop_the_next_record(self):
        second, _ = self.add_record()
        self.run_pass(NOTES, {"stdout": "not json"}, NOTES, PASS, ids=[self.rec_id, second])
        self.assertEqual(len(self.calls()), 4)

    def test_cloud_only_stores_the_cloud_notes2_items_and_keeps_the_mark_when_the_pass_fails(self):
        self.run_pass({"exit": 3}, client=FakeOllama(answer([MEMORY])))
        self.capture.unlink()
        [outcome] = self.run_pass(NOTES, {"exit": 6}, again=True, cloud_only=True)
        record = self.read()
        self.assertEqual((record["items_run"]["where"], len(record["derived_items"])), ("cloud", 2))
        self.assertEqual(record["processing"], {"transcription": "done", "items": "done", "todo_pass": "retry"})


class PassScopeTests(PassBase):
    def test_again_on_a_record_from_before_the_switch_sends_notes2_only(self):
        self.run_pass(NOTES, on=False)
        self.capture.unlink()
        self.run_pass(NOTES, PASS, again=True)
        self.assertEqual(self.models(), [("glm-5.3-flash", "none")])
        record = self.read()
        self.assertNotIn("todo_pass", record["items_run"])
        self.assertNotIn("todo_pass", record["processing"])

    def test_a_retry_cloud_record_from_before_the_switch_gets_notes2_only(self):
        self.run_pass({"exit": 3}, client=FakeOllama(answer([TODO])), on=False)
        self.capture.unlink()
        self.run_pass(NOTES, PASS)
        self.assertEqual(self.models(), [("glm-5.3-flash", "none")])

    def test_again_on_a_record_in_the_pass_replaces_the_items_of_both_chats(self):
        self.run_pass(NOTES, PASS)
        self.capture.unlink()
        self.run_pass({"stdout": cloud_out([MEMORY])}, {"stdout": cloud_out([todo("Pitää soittaa")])}, again=True)
        self.assertEqual(len(self.calls()), 2)
        self.assertEqual([(i["type"], i["span"]) for i in self.read()["derived_items"]],
                         [("memory", "kävimme Prahassa"), ("todo", "Pitää soittaa")])

    def test_again_with_the_switch_off_on_a_record_in_the_pass_sets_the_mark(self):
        self.run_pass(NOTES, PASS)
        self.capture.unlink()
        self.run_pass(NOTES, again=True, on=False)
        self.assertEqual(len(self.calls()), 1)
        self.assertEqual(self.read()["processing"]["todo_pass"], "retry")

    def test_a_labelled_clip_gets_no_pass_and_no_mark(self):
        self.run_pass(NOTES, PASS, skip=frozenset({self.rec_id}))
        self.assertEqual(self.models(), [("glm-5.3-flash", "none")])
        self.assertNotIn("todo_pass", self.read()["processing"])


class PassRetryTests(PassBase):
    def test_the_retry_sends_the_pass_only_and_adds_to_the_stored_items(self):
        self.failed_pass()
        created = self.read()["items_run"]["created_at"]
        self.assertEqual(items.select_pending(self.archive, cloud_on=True, todo_pass_on=True), [self.rec_id])
        [outcome] = self.run_pass(PASS)
        self.assertEqual(self.models(), [("glm-5.3", "low")])
        record = self.read()
        self.assertEqual([i["id"] for i in record["derived_items"]], ["it-1", "it-2", "it-3", "it-4"])
        self.assertEqual(record["processing"], {"transcription": "done", "items": "done"})
        self.assertEqual((record["items_run"]["created_at"], record["items_run"]["todo_pass"]["added"]), (created, 2))
        self.assertEqual((outcome.status, outcome.detail, outcome.todo_pass), ("done", "todo pass only", "added"))
        records.validate_record(record)

    def test_a_failed_retry_keeps_the_record_and_the_mark(self):
        self.failed_pass()
        before = self.path.read_bytes()
        [outcome] = self.run_pass({"exit": 6})
        self.assertEqual((outcome.status, outcome.todo_pass), ("pending", "failed"))
        self.assertEqual(self.path.read_bytes(), before)

    def test_pending_selects_a_marked_record_only_with_both_switches(self):
        self.failed_pass()
        self.assertEqual(items.select_pending(self.archive), [])
        self.assertEqual(items.select_pending(self.archive, cloud_on=True), [])
        self.assertEqual(items.select_pending(self.archive, todo_pass_on=True), [])

    def test_pending_leaves_out_a_marked_record_with_a_decided_item_or_a_newer_transcription(self):
        self.failed_pass()
        record = self.read()
        record["derived_items"][0].update(decision="accepted", decided_at="2026-12-11T10:00:00+02:00",
                                          decided_by="agent")
        self.write(record)
        self.assertEqual(items.select_pending(self.archive, cloud_on=True, todo_pass_on=True), [])
        [outcome] = self.run_pass(PASS)
        self.assertEqual((outcome.status, self.calls()), ("skipped", []))
        record["derived_items"][0] = {k: v for k, v in record["derived_items"][0].items()
                                      if k not in ("decided_at", "decided_by")} | {"decision": "open"}
        record["transcriptions"].append(dict(record["transcriptions"][0], id="tr-2"))
        self.write(record)
        self.assertEqual(items.select_pending(self.archive, cloud_on=True, todo_pass_on=True), [])
        [outcome] = self.run_pass(PASS)
        self.assertEqual((outcome.status, self.calls()), ("skipped", []))
        self.assertIn("newer Transcription", outcome.detail)

    def test_the_retry_with_the_switch_off_sends_nothing(self):
        self.failed_pass()
        [outcome] = self.run_pass(PASS, on=False)
        self.assertEqual((outcome.status, self.calls()), ("skipped", []))
        self.assertEqual(self.read()["processing"]["todo_pass"], "retry")


class PromptGuardTests(PassBase):
    def test_the_prompt_template_has_the_adr_digest(self):
        prompt = todo_pass.PROMPTS["m4-todo-span-child"]
        self.assertEqual(hashlib.sha256(prompt.encode("utf-8")).hexdigest(), ADR_SHA256)
        self.assertEqual((todo_pass.PROMPT_SHA256, todo_pass.MODEL, todo_pass.REASONING), (ADR_SHA256, "glm-5.3", "low"))

    def test_a_changed_prompt_stops_the_run_before_any_send(self):
        changed = todo_pass.PROMPTS["m4-todo-span-child"].replace("Todo", "To-do", 1)
        with mock.patch.dict(todo_pass.PROMPTS, {"m4-todo-span-child": changed}):
            with self.assertRaises(ArchiveError):
                self.run_pass(NOTES, PASS)
        self.assertEqual(self.calls(), [])
        self.assertFalse(self.log.exists())
        self.assertEqual(self.read()["processing"]["items"], "pending")

    def test_the_guard_does_not_run_with_the_pass_off(self):
        with mock.patch.dict(todo_pass.PROMPTS, {"m4-todo-span-child": "changed"}):
            self.run_pass(NOTES, on=False)
        self.assertEqual(len(self.calls()), 1)


class MergeTests(PassBase):
    def test_an_equal_todo_span_is_skipped_after_squash_and_case_fold_and_a_memory_is_not_compared(self):
        baseline = [{"id": "it-2", "type": "todo", "span": "Buy  Milk"},
                    {"id": "it-5", "type": "memory", "span": "call grandma"}]
        additions = [{"type": "todo", "span": "buy milk"}, {"type": "todo", "span": "Call Grandma"},
                     {"type": "todo", "span": " call\ngrandma "}]
        merged = todo_pass.merge_todos(baseline, additions)
        self.assertEqual([(i["id"], i["span"]) for i in merged],
                         [("it-2", "Buy  Milk"), ("it-5", "call grandma"), ("it-6", "Call Grandma")])

    def test_the_literal_span_rule_keeps_exact_todos_only(self):
        returned = [todo("Ostetaan maitoa"), todo("ostetaan maitoa"), todo("Ostetaan  maitoa"), todo("  "),
                    dict(MEMO, span="Ostetaan maitoa")]
        self.assertEqual([i["span"] for i in todo_pass.keep_todos(returned, "Ostetaan maitoa kaupasta.")],
                         ["Ostetaan maitoa"])


class MarkRecordTests(PassBase):
    def test_the_mark_is_valid_only_as_retry_with_items_done_and_not_local(self):
        self.failed_pass()
        record = self.read()
        records.validate_record(record)
        for change in ({"todo_pass": "done"}, {"todo_pass": True}, {"items_local": True}):
            with self.subTest(change=change):
                bad = json.loads(json.dumps(record))
                bad["processing"].update(change)
                with self.assertRaises(records.RecordError):
                    records.validate_record(bad)
        bad = json.loads(json.dumps(record))
        bad["processing"]["items"] = "pending"
        bad.pop("items_run")
        with self.assertRaises(records.RecordError):
            records.validate_record(bad)

    def test_va_local_clears_the_mark(self):
        self.failed_pass()
        local.set_local(self.archive, [self.rec_id])
        processing = self.read()["processing"]
        self.assertEqual(processing, {"transcription": "done", "items": "done", "items_local": True})

    def test_show_names_the_todo_pass_model_on_its_items(self):
        self.run_pass(NOTES, PASS)
        lines = items.show_lines(self.archive, self.read())
        self.assertIn("machine-written, glm-5.3-flash; Todo pass glm-5.3", lines[0])
        self.assertEqual([l for l in lines if l.startswith("it-")],
                         ["it-1  [todo]", "it-2  [memory]  UNSURE", "it-3  [todo, Todo pass glm-5.3]",
                          "it-4  [todo, Todo pass glm-5.3]"])


    def test_the_summary_lines_rows_flag_the_todo_pass_items(self):
        self.run_pass(NOTES, PASS)
        rows = verify.lines_inventory(self.archive)
        self.assertEqual([("todo pass" in row["flags"]) for row in rows], [False, False, True, True])


class PassCliTests(PassBase):
    def config(self, text):
        (self.state / cloud.CONFIG_NAME).write_text(text, encoding="utf-8")

    def cli(self, *args, client=never, scenarios=(NOTES, PASS)):
        self.scenarios.write_text(json.dumps(list(scenarios)), encoding="utf-8")
        command = [sys.executable, str(FAKE_HELPER), str(self.scenarios), str(self.capture)]
        with mock.patch.object(items, "ollama_client", return_value=client), \
                mock.patch.object(cloud, "default_helper_command", return_value=command):
            return self.run_cli("items", *args, "--archive", str(self.root))

    def test_the_switch_is_off_by_default(self):
        self.assertFalse(cloud.load_config(self.state / "none.toml").todo_pass)
        self.config("cloud = true\n")
        code, out, err = self.cli("--pending")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.models(), [("glm-5.3-flash", "none")])
        self.assertNotIn("Todo pass", out)

    def test_the_pass_switch_without_cloud_sends_nothing(self):
        self.config("todo_pass = true\n")
        code, out, err = self.cli("--pending", client=FakeOllama(answer([TODO])))
        self.assertEqual((code, self.calls()), (0, []))
        self.assertFalse(self.log.exists())

    def test_both_switches_run_the_pass_and_print_counts_only(self):
        self.config("cloud = true\ntodo_pass = true\n")
        code, out, err = self.cli("--pending")
        self.assertEqual(code, 0, err)
        self.assertIn("1 Record(s), cloud glm-5.3-flash (reasoning none); Todo pass glm-5.3 (reasoning low), "
                      "fallback local model qwen3:14b", out)
        self.assertIn("todo pass +2", out)
        for word in ("Mikalle", "maitoa", "Prahassa", "pass gist", FAKE_KEY):
            self.assertNotIn(word, out + err)

    def test_a_failed_pass_is_exit_1_and_a_wrong_type_is_exit_2(self):
        self.config("cloud = true\ntodo_pass = true\n")
        code, out, _ = self.cli("--pending", scenarios=(NOTES, {"exit": 6}))
        self.assertEqual(code, 1)
        self.assertIn("1 Todo pass failed: retry mark set", out)
        self.config('cloud = true\ntodo_pass = "yes"\n')
        code, _, err = self.cli("--pending")
        self.assertEqual(code, 2)
        self.assertIn("todo_pass must be a bool", err)

    def test_a_record_in_the_labels_sample_or_excluded_list_gets_no_pass(self):
        self.config("cloud = true\ntodo_pass = true\n")
        folder = sampling.labels_folder(self.archive)
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        for name, body in ((labels.SAMPLE_NAME, json.dumps({"id": self.rec_id, "group": "development"}) + "\n"),
                           (sampling.EXCLUDED_NAME, "")):
            (folder / name).write_text(body, encoding="utf-8")
        code, _, err = self.cli("--pending")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.models(), [("glm-5.3-flash", "none")])
        self.reset()
        (folder / labels.SAMPLE_NAME).unlink()
        (folder / sampling.EXCLUDED_NAME).write_text(self.rec_id + "\n", encoding="utf-8")
        self.cli("--pending")
        self.assertEqual(self.models(), [("glm-5.3-flash", "none")])
        self.assertNotIn("todo_pass", self.read()["processing"])

    def test_pending_never_retries_a_record_that_was_labelled_after_the_mark(self):
        self.failed_pass()
        self.config("cloud = true\ntodo_pass = true\n")
        folder = sampling.labels_folder(self.archive)
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        before, sends = self.path.read_bytes(), len(self.log_lines())
        for name, body in ((labels.SAMPLE_NAME, json.dumps({"id": self.rec_id, "group": "development"}) + "\n"),
                           (sampling.EXCLUDED_NAME, self.rec_id + "\n")):
            with self.subTest(list=name):
                (folder / labels.SAMPLE_NAME).write_text("", encoding="utf-8")
                (folder / sampling.EXCLUDED_NAME).write_text("", encoding="utf-8")
                (folder / name).write_text(body, encoding="utf-8")
                code, out, err = self.cli("--pending")
                self.assertEqual(code, 0, err)
                self.assertIn("not in the Todo pass", out)
                self.assertEqual((self.calls(), len(self.log_lines())), ([], sends))
                self.assertEqual(self.path.read_bytes(), before)

    def test_a_changed_prompt_is_exit_2_with_no_send(self):
        self.config("cloud = true\ntodo_pass = true\n")
        with mock.patch.dict(todo_pass.PROMPTS, {"m4-todo-span-child": "changed {schema}"}):
            code, _, err = self.cli("--pending")
        self.assertEqual((code, self.calls()), (2, []))
        self.assertIn("differs from the tested one", err)
