"""The Todo-pass re-run, `va items --todo-rerun` (ADR 0008 Q12-Q17, slice T2). Fictional text, a fake helper.

No test makes a real send: every helper is tests/fake_privatemode_helper.py (tests/base.py blocks sockets).
The Records are written by hand as older runs would have left them; expected values are written out by hand.
"""

from __future__ import annotations

import json
import sys
from unittest import mock

from voice_archive import cloud, correct, importer, items, labels, records, sampling, todo_pass
from voice_archive.archive import ArchiveError

from .test_cloud import FAKE_HELPER, FAKE_KEY, CloudBase, cloud_out
from .test_items import LATE, MEMORY, TEXT, TODO
from .test_todo_pass import NEW, NOTES, PASS, PROVENANCE, todo

DROPPED = {"items_span": 0, "summary_lines": 0, "gist": 0, "todo_questions": 0, "duplicates": 0,
           "scene_anchor": 0, "in_scene": 0}
# Items an older run left. The ids have a gap (it-2 was never stored): added Todos must go after it-3.
OLD = [{"id": "it-1", "type": "todo", "other_name": None, "span": "soittaa Mikalle huomenna", "summary": "Old line",
        "unsure": False, "start": 0.0, "end": 4.0, "decision": "open", "scene": False},
       {"id": "it-3", "type": "memory", "other_name": None, "span": "kävimme Prahassa", "summary": None,
        "unsure": True, "start": 9.5, "end": 15.0, "decision": "open", "scene": False}]
BAD = {"stdout": "not json"}  # one Record's answer is unusable: the run goes on
DOWN = {"exit": 4}  # attestation: run-wide, no more sends


def old_run(prompt="notes2", where="cloud", transcription="tr-1", quality="good"):
    return {"created_at": "2026-12-05T10:00:00+02:00", "transcription_id": transcription, "where": where,
            "model": "glm-5.3-flash" if where == "cloud" else "qwen3:14b",
            "reasoning": "none" if where == "cloud" else None, "temperature": 0.2 if where == "cloud" else 0,
            "prompt": prompt, "name_list": False, "text_quality": quality, "gist": "old gist",
            "dropped": dict(DROPPED)}


class RerunBase(CloudBase):
    def seed(self, path=None, run=None, derived=OLD, state="done", **processing):
        path = path or self.path
        record = json.loads(path.read_text(encoding="utf-8"))
        record["derived_items"] = [dict(item) for item in derived]
        record["items_run"] = run or old_run()
        record["processing"] = {"transcription": "done", "items": state, **processing}
        records.validate_record(record)
        path.write_text(json.dumps(record), encoding="utf-8")
        return record

    def rerun(self, *scenarios, skip=frozenset()):
        plan = items.rerun_plan(self.archive, skip)
        return items.run_todo_rerun(self.archive, plan, self.route(*scenarios), notice=self.lines.append,
                                    sleep=lambda s: None, pass_skip=skip)

    def models(self):
        return [(c["stdin"]["model"], c["stdin"]["reasoning_effort"]) for c in self.calls()]

    def groups(self, skip=frozenset()):
        return dict(items.rerun_plan(self.archive, skip))

    def paths(self, count):
        """`count` Record files in the order the re-run works on them (file order, not import order)."""
        for n in range(1, count):
            self.make(f"r{n}.mp3", f"record {n}".encode())
        importer.import_folder(self.archive, self.src, now=LATE)
        paths = records.record_files(self.archive)
        self.assertEqual(len(paths), count)
        template = self.read()["transcriptions"][0]
        for path in paths:
            record = json.loads(path.read_text(encoding="utf-8"))
            record["transcriptions"] = [dict(template, audio_sha256=record["audio"]["sha256"])]
            record["processing"] = {"transcription": "done", "items": "pending"}
            path.write_text(json.dumps(record), encoding="utf-8")
        return paths


class GroupTests(RerunBase):
    def test_each_record_is_in_one_group_by_the_first_matching_rule(self):
        newer = dict(self.read()["transcriptions"][0], id="tr-2")
        cases = [
            ("add-only", {}, {}),
            ("full re-run", {"run": old_run("notes")}, {}),
            ("full re-run", {"run": old_run("notes", "local")}, {}),
            ("full re-run", {"run": old_run("notes", "local"), "state": "retry_cloud"}, {}),
            ("labelled", {}, {"skip": True}),
            ("items_local", {"run": old_run("notes", "local"), "items_local": True}, {}),
            ("decided", {"derived": [dict(OLD[0], decision="dismissed", decided_at="2026-12-06T10:00:00+02:00",
                                          decided_by="agent"), OLD[1]]}, {}),
            ("in the pass", {"todo_pass": "retry"}, {}),
            ("in the pass", {"run": dict(old_run(), todo_pass={"added": 0})}, {}),
            ("add-only", {"run": old_run(quality="empty", where="local"), "derived": []}, {"empty": True}),
            ("newer Transcription", {"run": old_run(quality="empty", where="local"), "derived": []},
             {"empty": True, "newer": True}),
            ("local notes2", {"run": old_run(quality="empty", where="local"), "derived": []}, {}),  # text not empty
            ("local notes2", {"run": old_run(where="local"), "state": "retry_cloud"}, {}),
            ("local notes2", {"run": old_run(where="local")}, {}),
            ("newer Transcription", {}, {"newer": True}),
            ("other prompt", {"run": old_run("scenes")}, {}),
            ("other prompt", {"run": {k: v for k, v in old_run().items() if k != "prompt"}}, {}),
        ]
        for expected, seed, extra in cases:
            with self.subTest(expected=expected, seed=seed):
                self.set_text("   " if extra.get("empty") else TEXT)
                self.seed(**seed)
                if extra.get("newer"):
                    record = self.read()
                    record["transcriptions"].append(newer)
                    self.write(record)
                skip = frozenset({self.rec_id}) if extra.get("skip") else frozenset()
                self.assertEqual(self.groups(skip), {self.rec_id: expected})

    def test_a_record_with_no_run_and_an_unreadable_file_are_listed(self):
        self.assertEqual(self.groups(), {self.rec_id: "no Items run"})
        other, other_path = self.add_record()
        other_path.write_text("{", encoding="utf-8")
        self.assertEqual(self.groups(), {self.rec_id: "no Items run", other_path.stem: "unreadable"})


class AddOnlyTests(RerunBase):
    def test_add_only_sends_the_pass_alone_and_keeps_every_item_as_it_was(self):
        before = self.seed()
        [outcome] = self.rerun(PASS)
        self.assertEqual(self.models(), [("glm-5.3", "low")])
        record = self.read()
        self.assertEqual(record["derived_items"][:2], OLD)
        self.assertEqual([(i["id"], i["type"], i["span"], i["todo_pass"]) for i in record["derived_items"][2:]],
                         [("it-4", "todo", "kävimme Prahassa", PROVENANCE),
                          ("it-5", "todo", "Ostetaan maitoa kaupasta", PROVENANCE)])
        run = dict(record["items_run"])
        info = run.pop("todo_pass")
        self.assertEqual(run, before["items_run"])
        self.assertEqual((info["prompt"], info["model"], info["reasoning"], info["added"]),
                         ("m4-todo-span-child", "glm-5.3", "low", 2))
        self.assertEqual(info["dropped"]["already_present"], 1)
        self.assertEqual(record["processing"], {"transcription": "done", "items": "done"})
        self.assertEqual((outcome.status, outcome.todo_pass, outcome.pass_added), ("done", "added", 2))
        change = json.loads((self.archive.root / "history" / "changes.jsonl").read_text(
            encoding="utf-8").splitlines()[-1])
        self.assertEqual((change["todo_rerun"], change["todo_pass"]["added"]), ("add-only", 2))
        records.validate_record(record)

    def test_the_pass_payload_holds_no_id_date_time_or_correction(self):
        self.seed()
        correct.add_correction(self.archive, self.rec_id, "tr-1", TEXT, "Mulle sopii, moi Pekka.", "")
        self.rerun(PASS)
        payload = self.calls()[0]["stdin"]
        self.assertEqual(payload["messages"][1], {"role": "user", "content": TEXT})
        sent = json.dumps(payload, ensure_ascii=False)
        record = self.read()
        for secret in (self.rec_id, record["audio"]["sha256"], record["audio"]["relative_path"], "t.mp3", "2026",
                       "12:00", "10:00", "Pekka", "Mulle sopii", "old gist", "Old line", FAKE_KEY, str(self.key)):
            self.assertNotIn(secret, sent)

    def test_an_empty_text_gets_an_empty_pass_result_and_no_send(self):
        self.set_text("   ", [])
        before = self.seed(run=old_run(quality="empty", where="local"), derived=[])
        [outcome] = self.rerun(PASS)
        self.assertEqual(self.calls(), [])
        record = self.read()
        run = dict(record["items_run"])
        info = run.pop("todo_pass")
        self.assertEqual(run, before["items_run"])
        self.assertEqual((info["text_quality"], info["added"], record["derived_items"]), ("empty", 0, []))
        self.assertEqual(record["processing"], {"transcription": "done", "items": "done"})
        self.assertEqual((outcome.status, outcome.todo_pass), ("done", "added"))
        records.validate_record(record)

    def test_the_pass_only_blocker_lets_an_empty_run_through_only_with_an_empty_text(self):
        record = self.seed(run=old_run(quality="empty", where="local"), derived=[])  # TEXT is not empty
        self.assertEqual(items.pass_only_blocker(record), "Items are from the local model; retry mark kept")
        self.set_text("  ", [])
        record = self.seed(run=old_run(quality="empty", where="local"), derived=[])
        self.assertIsNone(items.pass_only_blocker(record))

    def test_a_failed_pass_keeps_the_items_and_sets_the_mark_for_va_items_pending(self):
        self.seed()
        [outcome] = self.rerun(BAD)
        record = self.read()
        self.assertEqual(record["derived_items"], OLD)
        self.assertEqual(record["items_run"], old_run())
        self.assertEqual(record["processing"], {"transcription": "done", "items": "done", "todo_pass": "retry"})
        self.assertEqual((outcome.status, outcome.todo_pass), ("pending", "failed"))
        self.assertEqual(items.select_pending(self.archive, cloud_on=True, todo_pass_on=True), [self.rec_id])
        records.validate_record(record)

    def test_a_run_wide_failure_marks_its_record_and_leaves_the_rest_untouched(self):
        first_path, second_path = self.paths(2)
        self.seed(first_path)
        self.seed(second_path)
        untouched = second_path.read_bytes()
        outcomes = self.rerun(DOWN, PASS)
        self.assertEqual(len(self.calls()), 1)
        self.assertEqual([o.status for o in outcomes], ["pending", "not sent"])
        self.assertEqual(json.loads(first_path.read_text(encoding="utf-8"))["processing"]["todo_pass"], "retry")
        self.assertEqual(second_path.read_bytes(), untouched)

    def test_a_bad_answer_does_not_stop_the_next_record(self):
        for path in self.paths(2):
            self.seed(path)
        outcomes = self.rerun(BAD, PASS)
        self.assertEqual(len(self.calls()), 2)
        self.assertEqual([(o.status, o.todo_pass) for o in outcomes], [("pending", "failed"), ("done", "added")])

    def test_a_record_that_changed_after_the_plan_is_not_sent(self):
        self.seed()
        plan = items.rerun_plan(self.archive, frozenset())
        record = self.read()
        record["derived_items"][0].update(decision="accepted", decided_at="2026-12-11T10:00:00+02:00",
                                          decided_by="owner")
        self.write(record)
        before = self.path.read_bytes()
        [outcome] = items.run_todo_rerun(self.archive, plan, self.route(PASS), notice=self.lines.append,
                                         sleep=lambda s: None)
        self.assertEqual((outcome.status, self.calls()), ("pending", []))
        self.assertIn("now decided", outcome.detail)
        self.assertEqual(self.path.read_bytes(), before)

    def test_a_change_during_the_send_drops_the_answer(self):
        def decide(record):
            record["derived_items"][0].update(decision="accepted", decided_at="2026-12-11T10:00:00+02:00",
                                              decided_by="owner")

        def mark(record):  # another re-run set the mark; items_run stays the same
            record["processing"]["todo_pass"] = "retry"

        def new_run(record):  # a `va items --again` meanwhile: same prompt, same Transcription, a new run
            record["items_run"] = dict(old_run(), created_at="2026-12-11T09:00:00+02:00")

        for change in (decide, mark, new_run):
            with self.subTest(change=change.__name__):
                self.set_text(TEXT)
                self.seed()
                original = cloud.CloudRoute.call

                def call_and_change(route, *args, **kwargs):
                    reply = original(route, *args, **kwargs)
                    record = self.read()
                    change(record)
                    self.write(record)
                    return reply

                with mock.patch.object(cloud.CloudRoute, "call", call_and_change):
                    [outcome] = self.rerun(PASS)
                self.assertEqual(outcome.status, "pending")
                record = self.read()
                self.assertEqual(len(record["derived_items"]), 2)
                self.assertNotIn("todo_pass", record["items_run"])


class SkipTests(RerunBase):
    def test_skipped_groups_send_nothing_and_write_nothing(self):
        for seed, skip in (
                ({"derived": [dict(OLD[0], decision="accepted", decided_at="2026-12-06T10:00:00+02:00",
                                   decided_by="agent"), OLD[1]]}, False),
                ({}, True),
                ({"run": old_run("notes", "local"), "items_local": True}, False),
                ({"run": old_run("notes2", "local"), "state": "retry_cloud"}, False),
                ({"run": old_run("notes2", transcription="tr-0")}, False),
                ({"run": old_run("scenes")}, False)):
            with self.subTest(seed=seed, skip=skip):
                self.set_text(TEXT)
                self.capture.unlink(missing_ok=True)
                self.seed(**seed)
                before = self.snapshot(self.root)
                outcomes = self.rerun(NOTES, PASS, skip=frozenset({self.rec_id}) if skip else frozenset())
                self.assertEqual((outcomes, self.calls()), ([], []))
                self.assertEqual(self.snapshot(self.root), before)


class FullRerunTests(RerunBase):
    def test_a_cloud_notes_record_gets_notes2_and_then_the_pass(self):
        self.seed(run=old_run("notes"))
        [outcome] = self.rerun(NOTES, PASS)
        self.assertEqual(self.models(), [("glm-5.3-flash", "none"), ("glm-5.3", "low")])
        record = self.read()
        self.assertEqual([(i["id"], i["span"], "todo_pass" in i) for i in record["derived_items"]],
                         [("it-1", "soittaa Mikalle huomenna", False), ("it-2", "kävimme Prahassa", False),
                          ("it-3", "kävimme Prahassa", True), ("it-4", "Ostetaan maitoa kaupasta", True)])
        run = record["items_run"]
        self.assertEqual((run["prompt"], run["where"], run["model"], run["todo_pass"]["added"]),
                         ("notes2", "cloud", "glm-5.3-flash", 2))
        self.assertEqual(record["processing"], {"transcription": "done", "items": "done"})
        self.assertEqual((outcome.status, outcome.where, outcome.todo_pass), ("done", "cloud", "added"))
        change = json.loads((self.archive.root / "history" / "changes.jsonl").read_text(
            encoding="utf-8").splitlines()[-1])
        self.assertEqual(change["todo_rerun"], "full re-run")
        records.validate_record(record)

    def test_a_local_notes_record_without_the_flag_goes_to_the_cloud(self):
        for state in ("done", "retry_cloud"):
            with self.subTest(state=state):
                self.set_text(TEXT)
                self.capture.unlink(missing_ok=True)
                self.seed(run=old_run("notes", "local"), state=state)
                [outcome] = self.rerun(NOTES, PASS)
                self.assertEqual(self.models(), [("glm-5.3-flash", "none"), ("glm-5.3", "low")])
                self.assertEqual((outcome.where, self.read()["processing"]),
                                 ("cloud", {"transcription": "done", "items": "done"}))

    def test_a_failed_notes2_chat_keeps_the_record_byte_for_byte_and_never_asks_ollama(self):
        for scenario in (BAD, DOWN):
            for where in ("cloud", "local"):
                with self.subTest(scenario=scenario, where=where):
                    self.set_text(TEXT)
                    self.capture.unlink(missing_ok=True)
                    self.seed(run=old_run("notes", where))
                    before = self.path.read_bytes()
                    with mock.patch.object(items, "_answer", side_effect=AssertionError("local model called")):
                        [outcome] = self.rerun(scenario, PASS)
                    self.assertEqual(len(self.calls()), 1)
                    self.assertEqual((outcome.status, outcome.detail),
                                     ("pending", "cloud notes2 unavailable; existing Items kept"))
                    self.assertEqual(self.path.read_bytes(), before)

    def test_an_unclear_notes2_answer_keeps_good_old_items_and_sends_no_pass(self):
        self.seed(run=old_run("notes"))
        before = self.path.read_bytes()
        [outcome] = self.rerun({"stdout": cloud_out(quality="unclear", gist="")}, PASS)
        self.assertEqual(self.models(), [("glm-5.3-flash", "none")])
        self.assertEqual(outcome.status, "pending")
        self.assertEqual(self.path.read_bytes(), before)

    def test_a_changed_items_run_during_the_send_drops_both_answers(self):
        self.seed(run=old_run("notes"))
        original = cloud.CloudRoute.call
        changed = dict(old_run("notes"), created_at="2026-12-11T09:00:00+02:00")

        def call_and_change(route, *args, **kwargs):
            reply = original(route, *args, **kwargs)
            record = self.read()
            record["items_run"] = changed
            self.write(record)
            return reply

        with mock.patch.object(cloud.CloudRoute, "call", call_and_change):
            [outcome] = self.rerun(NOTES, PASS)
        self.assertEqual(outcome.status, "pending")
        record = self.read()
        self.assertEqual((record["items_run"], record["derived_items"]), (changed, OLD))
        self.assertEqual(record["processing"], {"transcription": "done", "items": "done"})

    def test_a_record_set_local_before_the_notes2_send_is_not_sent(self):
        self.seed(run=old_run("notes"))
        original = items.build_messages

        def build_and_set_local(*args, **kwargs):
            record = self.read()
            record["processing"]["items_local"] = True
            self.write(record)
            return original(*args, **kwargs)

        with mock.patch.object(items, "build_messages", build_and_set_local):
            [outcome] = self.rerun(NOTES, PASS)
        self.assertEqual((outcome.status, self.calls()), ("pending", []))
        self.assertEqual(self.read()["items_run"], old_run("notes"))

    def test_a_failed_pass_stores_the_notes2_items_and_sets_the_mark(self):
        self.seed(run=old_run("notes"))
        [outcome] = self.rerun(NOTES, BAD)
        record = self.read()
        self.assertEqual([i["span"] for i in record["derived_items"]], ["soittaa Mikalle huomenna", "kävimme Prahassa"])
        self.assertEqual((record["items_run"]["prompt"], record["processing"]),
                         ("notes2", {"transcription": "done", "items": "done", "todo_pass": "retry"}))
        self.assertEqual((outcome.status, outcome.todo_pass), ("done", "failed"))


class SecondRunTests(RerunBase):
    def test_a_second_run_sends_nothing(self):
        first_path, second_path, third_path = self.paths(3)
        self.seed(first_path)
        self.seed(second_path, run=old_run("notes"))
        self.seed(third_path)
        self.rerun(PASS, NOTES, PASS, BAD)  # the add-only, the full re-run (two chats), a failed add-only pass
        self.assertEqual(len(self.calls()), 4)
        self.assertEqual(sorted(self.groups().values()), ["in the pass"] * 3)
        self.capture.unlink()
        self.assertEqual(self.rerun(PASS), [])
        self.assertEqual(self.calls(), [])


class RerunCliTests(RerunBase):
    def config(self, text):
        (self.state / cloud.CONFIG_NAME).write_text(text, encoding="utf-8")

    def cli(self, *args, scenarios=(PASS,)):
        self.scenarios.write_text(json.dumps(list(scenarios)), encoding="utf-8")
        command = [sys.executable, str(FAKE_HELPER), str(self.scenarios), str(self.capture)]
        with mock.patch.object(items, "ollama_client", side_effect=AssertionError("Ollama set up")), \
                mock.patch.object(cloud, "default_helper_command", return_value=command):
            return self.run_cli("items", *args, "--archive", str(self.root))

    def two_records(self):
        """The first Record in file order is add-only, the second a full re-run. Returns their ids."""
        first_path, second_path = self.paths(2)
        self.seed(first_path)
        self.seed(second_path, run=old_run("notes"))
        return first_path.stem, second_path.stem

    def test_the_dry_run_needs_no_switch_sends_nothing_and_writes_nothing(self):
        add_only, full = self.two_records()
        for config in ("", "cloud = true\ntodo_pass = true\n"):
            with self.subTest(config=config):
                self.config(config)
                root, state = self.snapshot(self.root), self.snapshot(self.state)
                code, out, err = self.cli("--todo-rerun", "--dry-run")
                self.assertEqual(code, 0, err)
                self.assertEqual((self.snapshot(self.root), self.snapshot(self.state)), (root, state))
                self.assertEqual(self.calls(), [])
                self.assertIn("dry run: nothing sent, nothing written", out)
                self.assertIn(f"{add_only}  add-only\n{full}  full re-run\n", out)
                self.assertIn("2 Record(s): add-only 1, full re-run 1; skipped: no Items run 0, labelled 0, "
                              "items_local 0, decided 0, in the pass 0, newer Transcription 0, local notes2 0, "
                              "other prompt 0, unreadable 0", out)
                for word in ("Mikalle", "Prahassa", "old gist", "Old line"):
                    self.assertNotIn(word, out + err)

    def test_the_dry_run_lists_a_labelled_clip_as_labelled(self):
        self.seed()
        folder = sampling.labels_folder(self.archive)
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        (folder / labels.SAMPLE_NAME).write_text(json.dumps({"id": self.rec_id, "group": "test"}) + "\n",
                                                 encoding="utf-8")
        code, out, _ = self.cli("--todo-rerun", "--dry-run")
        self.assertEqual(code, 0)
        self.assertIn(f"{self.rec_id}  labelled\n", out)

    def test_the_run_needs_both_switches(self):
        self.two_records()
        for config in ("", "cloud = true\n", "todo_pass = true\n"):
            with self.subTest(config=config):
                self.config(config)
                code, _, err = self.cli("--todo-rerun")
                self.assertEqual((code, self.calls()), (2, []))
                self.assertIn("needs cloud = true and todo_pass = true", err)
                self.assertFalse(self.log.exists())

    def test_the_run_prints_counts_only_and_logs_one_line_per_send(self):
        self.two_records()
        self.config("cloud = true\ntodo_pass = true\n")
        code, out, err = self.cli("--todo-rerun", scenarios=(PASS, NOTES, PASS))
        self.assertEqual(code, 0, err)
        self.assertIn("2 Record(s) to send: cloud glm-5.3-flash (reasoning none) for notes2; Todo pass glm-5.3 "
                      "(reasoning low); no local fallback", out)
        self.assertIn("2 done", out)
        self.assertEqual([(line["model"], line["reasoning"]) for line in self.log_lines()],
                         [("glm-5.3", "low"), ("glm-5.3-flash", "none"), ("glm-5.3", "low")])
        for word in ("Mikalle", "maitoa", "Prahassa", "pass gist", "old gist", FAKE_KEY):
            self.assertNotIn(word, out + err + self.log.read_text(encoding="utf-8"))

    def test_a_failure_is_exit_1(self):
        self.two_records()
        self.config("cloud = true\ntodo_pass = true\n")
        code, out, _ = self.cli("--todo-rerun", scenarios=(DOWN,))
        self.assertEqual(code, 1)
        self.assertIn("1 Todo pass failed: retry mark set", out)
        self.assertIn("1 not sent: run va items --todo-rerun again", out)

    def test_nothing_to_send_is_exit_0(self):
        self.config("cloud = true\ntodo_pass = true\n")
        code, out, err = self.cli("--todo-rerun")
        self.assertEqual((code, self.calls()), (0, []), err)
        self.assertIn("0 Record(s) to send", out)

    def test_a_changed_prompt_is_exit_2_with_no_send_also_in_the_dry_run(self):
        self.two_records()
        self.config("cloud = true\ntodo_pass = true\n")
        for args in (("--todo-rerun",), ("--todo-rerun", "--dry-run")):
            with self.subTest(args=args):
                with mock.patch.dict(todo_pass.PROMPTS, {"m4-todo-span-child": "changed {schema}"}):
                    code, _, err = self.cli(*args)
                self.assertEqual((code, self.calls()), (2, []))
                self.assertIn("differs from the tested one", err)

    def test_wrong_flag_mixes_are_exit_2(self):
        self.seed()
        for args in (("--todo-rerun", "--pending"), ("--todo-rerun", "--again", self.rec_id),
                     ("--todo-rerun", self.rec_id), ("--todo-rerun", "--all"), ("--todo-rerun", "--limit", "1"),
                     ("--todo-rerun", "--cloud-only"), ("--dry-run", "--pending")):
            with self.subTest(args=args):
                code, _, err = self.cli(*args)
                self.assertEqual((code, self.calls()), (2, []), err)

    def test_a_changed_prompt_stops_the_run_before_any_send(self):
        self.seed()
        with mock.patch.dict(todo_pass.PROMPTS, {"m4-todo-span-child": "changed {schema}"}):
            with self.assertRaises(ArchiveError):
                self.rerun(PASS)
        self.assertEqual(self.calls(), [])
        self.assertFalse(self.log.exists())

    def test_the_run_without_a_cloud_route_is_refused(self):
        self.seed()
        with self.assertRaises(ArchiveError):
            items.run_todo_rerun(self.archive, items.rerun_plan(self.archive, frozenset()), None)
        self.assertEqual(self.read()["processing"], {"transcription": "done", "items": "done"})

    def test_the_fixture_spans_match_the_t1_answers(self):
        # The add-only expectations rely on these: SAME equals OLD it-1, ON_MEMORY equals the OLD memory Span.
        self.assertEqual((TODO["span"], MEMORY["span"]), (OLD[0]["span"], OLD[1]["span"]))
        self.assertEqual(todo(NEW["span"])["type"], "todo")
