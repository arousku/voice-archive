"""src/voice_archive/review.py (ADR 0007, slice R1): queue, decide, undo. Fictional text, a fake Ollama.

Expected Items are written out by hand, not built by the code under test.
"""

from __future__ import annotations

import json

from voice_archive import archive as arch
from voice_archive import importer, items, records, review

from .base import ArchiveTestCase
from .test_items import LATE, MEMORY, TODO, FakeOllama, ItemsBase, answer, never

AT = "2026-12-04T10:00:00+02:00"
LATER = "2026-12-04T10:05:00+02:00"
TODO_STORED = {"id": "it-1", "type": "todo", "other_name": "", "span": "soittaa Mikalle huomenna",
               "summary": "Call Mikalle tomorrow.", "unsure": False, "start": 0.0, "end": 4.0, "decision": "open",
               "scene": False, "due": "huomenna"}
MEMORY_STORED = {"id": "it-2", "type": "memory", "other_name": "", "span": "kävimme Prahassa",
                 "summary": "Visited Prahassa.", "unsure": True, "start": 9.5, "end": 15.0, "decision": "open",
                 "scene": False}
TEXT_WORDS = ("Mikalle", "soittaa", "Prahassa", "Call", "Visited", "Phone", "Ring")


class ReviewBase(ItemsBase):
    def setUp(self):
        super().setUp()
        self.run_items(FakeOllama(answer([TODO, MEMORY])))
        self.assertEqual(self.read()["derived_items"], [TODO_STORED, MEMORY_STORED])  # the fixture is what we think
        self.run_at = self.read()["items_run"]["created_at"]

    def seen(self, item=TODO_STORED):
        return review.Seen(self.run_at, item["type"], item["span"])

    def decide(self, decision, item=TODO_STORED, now=AT, by="owner", **kwargs):
        return review.decide(self.archive, self.rec_id, item["id"], self.seen(item), decision, by=by,
                             lock_wait=0, sleep=lambda s: None, now=lambda: now, **kwargs)

    def log(self):
        path = self.root / "history" / "changes.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

    def written(self):
        return self.path.read_bytes(), len(self.log())

    def assert_refused(self, call, message):
        before = self.written()
        with self.assertRaises(review.ReviewError) as caught:
            call()
        self.assertIn(message, str(caught.exception))
        self.assertEqual(self.written(), before, "a refused decision wrote something")

    def assert_verify_ok(self):
        code, out, _ = self.run_cli("verify", "--archive", str(self.root))
        self.assertEqual(code, 0, out)


class DecideTests(ReviewBase):
    def test_accept_sets_only_the_decision_and_its_time(self):
        before = self.read()
        self.decide("accepted")
        after = self.read()
        self.assertEqual(after["derived_items"], [{**TODO_STORED, "decision": "accepted", "decided_at": AT, "decided_by": "owner"},
                                                  MEMORY_STORED])
        self.assertEqual({k: v for k, v in after.items() if k != "derived_items"},
                         {k: v for k, v in before.items() if k != "derived_items"})
        self.assert_verify_ok()

    def test_dismiss_sets_only_the_decision_and_its_time(self):
        self.decide("dismissed", item=MEMORY_STORED)
        self.assertEqual(self.read()["derived_items"],
                         [TODO_STORED, {**MEMORY_STORED, "decision": "dismissed", "decided_at": AT,
                                       "decided_by": "owner"}])
        self.assert_verify_ok()

    def test_an_edit_keeps_the_models_values_and_never_the_span(self):
        self.decide("edited", new_type="memo", new_summary="  Phone Mikalle.  ")
        self.assertEqual(self.read()["derived_items"][0], {
            "id": "it-1", "type": "memo", "other_name": "", "span": "soittaa Mikalle huomenna",
            "summary": "Phone Mikalle.", "unsure": False, "start": 0.0, "end": 4.0, "decision": "edited",
            "scene": False, "due": "huomenna", "decided_at": AT, "decided_by": "owner",
            "model": {"type": "todo", "other_name": "", "summary": "Call Mikalle tomorrow."}})
        self.assert_verify_ok()

    def test_an_edit_of_the_type_only_keeps_the_summary_line(self):
        self.decide("edited", item=MEMORY_STORED, new_type="memo")
        item = self.read()["derived_items"][1]
        self.assertEqual((item["type"], item["summary"], item["model"]["type"]),
                         ("memo", "Visited Prahassa.", "memory"))

    def test_an_other_item_moves_to_a_type_and_loses_its_label(self):
        other = {**TODO, "type": "other", "other_name": "recipe"}
        self.run_items(FakeOllama(answer([other])), again=True)
        self.run_at = self.read()["items_run"]["created_at"]
        stored = {**TODO_STORED, "type": "other", "other_name": "recipe"}
        self.decide("edited", item=stored, new_type="memo")
        item = self.read()["derived_items"][0]
        self.assertEqual((item["type"], item["other_name"], item["model"]),
                         ("memo", "", {"type": "other", "other_name": "recipe", "summary": "Call Mikalle tomorrow."}))

    def test_an_other_item_may_stay_other_with_a_new_line(self):
        other = {**TODO, "type": "other", "other_name": "recipe"}
        self.run_items(FakeOllama(answer([other])), again=True)
        self.run_at = self.read()["items_run"]["created_at"]
        stored = {**TODO_STORED, "type": "other", "other_name": "recipe"}
        self.decide("edited", item=stored, new_type="other", new_summary="Ring Mikalle.")
        item = self.read()["derived_items"][0]
        self.assertEqual((item["type"], item["other_name"], item["summary"]), ("other", "recipe", "Ring Mikalle."))

    def test_bad_edits_write_nothing(self):
        for kwargs, message in (
                ({"new_type": "other"}, "type must be one of memory, todo, memo;"),
                ({"new_type": "task"}, "type must be one of"),
                ({"new_type": None}, "type must be one of"),
                ({"new_type": "todo"}, "the edit changes nothing"),
                ({"new_type": "todo", "new_summary": " Call Mikalle tomorrow. "}, "the edit changes nothing"),
                ({"new_type": "memo", "new_summary": "   "}, "an empty Summary line"),
                ({"new_type": "memo", "new_summary": "Phone\nMikalle."}, "one line")):
            with self.subTest(kwargs=kwargs):
                self.assert_refused(lambda: self.decide("edited", **kwargs), message)

    def test_accept_and_dismiss_cannot_change_the_type_or_the_line(self):
        for decision in ("accepted", "dismissed"):
            self.assert_refused(lambda: self.decide(decision, new_type="memo"), "only an edit")
            self.assert_refused(lambda: self.decide(decision, new_summary="Phone."), "only an edit")

    def test_an_unknown_decision_writes_nothing(self):
        for decision in ("open", "done", ""):
            self.assert_refused(lambda: self.decide(decision), "unknown decision")


class StaleTests(ReviewBase):
    def test_a_new_items_run_makes_the_decision_stale(self):
        record = self.read()
        record["items_run"]["created_at"] = "2026-12-04T09:59:59+02:00"  # set by hand: not a quick rerun
        self.write(record)
        self.assert_refused(lambda: self.decide("accepted"), "has new Items")

    def test_a_new_item_under_the_same_id_and_run_time_is_refused(self):
        # A rerun in the same second keeps created_at and reuses it-1: the type and Span tell the Items apart.
        for change in ({"type": "memo"}, {"span": "Ostetaan maitoa"}):
            with self.subTest(change=change):
                record = self.read()
                record["derived_items"][0] = {**TODO_STORED, **change}
                self.write(record)
                self.assert_refused(lambda: self.decide("accepted"), "not the Item the page showed")

    def test_a_decided_item_is_refused(self):
        self.decide("dismissed")
        self.assert_refused(lambda: self.decide("accepted", now=LATER), "already has a decision")
        self.assertEqual(self.read()["derived_items"][0]["decision"], "dismissed")

    def test_a_missing_item_and_a_missing_record_are_refused(self):
        self.assert_refused(lambda: review.decide(self.archive, self.rec_id, "it-9", self.seen(), "accepted",
                                                  by="owner", lock_wait=0), "has no Item it-9")
        self.assert_refused(lambda: review.decide(self.archive, "rec-0000000000000000", "it-1", self.seen(),
                                                  "accepted", by="owner", lock_wait=0), "no such Record")

    def test_a_held_lock_writes_nothing(self):
        with arch.writer_lock(self.archive):
            self.assert_refused(lambda: self.decide("accepted"), "the archive is busy")


class ChangeLogTests(ReviewBase):
    def test_each_decision_adds_one_line_with_ids_and_no_text(self):
        count = len(self.log())
        self.decide("edited", new_type="memo", new_summary="Phone Mikalle.")
        self.decide("dismissed", item=MEMORY_STORED)
        lines = self.log()[count:]
        self.assertEqual(lines, [
            {"at": AT, "command": "review", "record": self.rec_id, "item": "it-1", "items_run": self.run_at,
             "decision": "edited", "by": "owner", "type_from": "todo", "type_to": "memo", "summary_changed": True},
            {"at": AT, "command": "review", "record": self.rec_id, "item": "it-2", "items_run": self.run_at,
             "decision": "dismissed", "by": "owner", "type_from": "memory", "type_to": "memory",
             "summary_changed": False}])
        raw = (self.root / "history" / "changes.jsonl").read_text(encoding="utf-8")
        for word in TEXT_WORDS:
            self.assertNotIn(word, raw)


class UndoTests(ReviewBase):
    def test_undo_of_an_edit_gives_back_the_models_item(self):
        before = self.read()
        receipt = self.decide("edited", new_type="memo", new_summary="Phone Mikalle.")
        review.undo(self.archive, receipt, lock_wait=0, now=lambda: LATER)
        self.assertEqual(self.read()["derived_items"], [TODO_STORED, MEMORY_STORED])
        self.assertEqual(self.read(), before)
        self.assertEqual(self.log()[-1], {"at": LATER, "command": "review-undo", "record": self.rec_id,
                                          "item": "it-1", "items_run": self.run_at, "decision": "edited",
                                          "decided_by": "owner", "by": "owner", "type_from": "memo",
                                          "type_to": "todo"})
        self.assert_verify_ok()

    def test_undo_of_accept_and_dismiss(self):
        for decision in ("accepted", "dismissed"):
            receipt = self.decide(decision)
            review.undo(self.archive, receipt, lock_wait=0)
            self.assertEqual(self.read()["derived_items"], [TODO_STORED, MEMORY_STORED])

    def test_undo_of_an_older_decision_is_refused(self):
        old = self.decide("accepted")
        review.undo(self.archive, old, lock_wait=0)
        self.decide("dismissed", now=LATER)
        self.assert_refused(lambda: review.undo(self.archive, old, lock_wait=0), "changed since that decision")
        self.assertEqual(self.read()["derived_items"][0]["decision"], "dismissed")

    def test_undo_of_the_same_decision_made_again_later_is_refused(self):
        old = self.decide("accepted")
        review.undo(self.archive, old, lock_wait=0)
        self.decide("accepted", now=LATER)
        self.assert_refused(lambda: review.undo(self.archive, old, lock_wait=0), "changed since that decision")
        self.assertEqual(self.read()["derived_items"][0]["decided_at"], LATER)

    def test_undo_after_a_new_items_run_is_refused(self):
        receipt = self.decide("accepted")
        record = self.read()
        record["items_run"]["created_at"] = "2026-12-04T09:59:59+02:00"
        self.write(record)
        self.assert_refused(lambda: review.undo(self.archive, receipt, lock_wait=0), "has new Items")

    def test_undo_of_an_open_item_is_refused(self):
        receipt = self.decide("accepted")
        review.undo(self.archive, receipt, lock_wait=0)
        self.assert_refused(lambda: review.undo(self.archive, receipt, lock_wait=0), "changed since")


class RerunTests(ReviewBase):
    def test_items_again_skips_a_record_with_a_decision_made_by_review(self):
        self.decide("edited", new_type="memo", new_summary="Phone Mikalle.")
        before = self.read()
        [outcome] = self.run_items(never, again=True)
        self.assertEqual(outcome.status, "skipped")
        self.assertIn("decision", outcome.detail)
        self.assertEqual(self.read(), before)
        self.assertEqual(before["derived_items"][1], MEMORY_STORED)  # its open Item stays too (Q5)


class ShowTests(ReviewBase):
    def show(self):
        code, out, _ = self.run_cli("show", self.rec_id, "--archive", str(self.root))
        self.assertEqual(code, 0)
        return out

    def test_an_edited_item_is_marked_as_the_owners(self):
        self.decide("edited", new_type="memo", new_summary="Phone Mikalle.")
        out = self.show()
        self.assertIn("machine-written, qwen3:14b, local model; 1 edited by the owner;", out)
        self.assertIn(f"it-1  [memo]  EDITED by the owner {AT}\n", out)
        self.assertIn("  summary (owner): Phone Mikalle.\n", out)
        self.assertIn("  model suggested: [todo] Call Mikalle tomorrow.\n", out)
        self.assertIn('  span: "soittaa Mikalle huomenna"', out)

    def test_an_edit_of_the_type_only_keeps_the_plain_summary_label(self):
        self.decide("edited", new_type="memo")
        out = self.show()
        self.assertIn("  summary: Call Mikalle tomorrow.\n", out)
        self.assertIn("  model suggested: [todo] Call Mikalle tomorrow.\n", out)

    def test_accepted_and_dismissed_items_are_marked(self):
        self.decide("accepted")
        self.decide("dismissed", item=MEMORY_STORED)
        out = self.show()
        self.assertIn(f"it-1  [todo]  ACCEPTED by the owner {AT}\n", out)
        self.assertIn(f"it-2  [memory]  UNSURE  DISMISSED by the owner {AT}\n", out)
        self.assertNotIn("edited by the owner", out)
        self.assertNotIn("model suggested", out)


# ---- the queue: four Records whose file order, string order and time order all differ ---------------------

def stored_item(n, decision="open"):
    item = {"id": f"it-{n}", "type": "memo", "other_name": "", "span": f"lause {n}", "summary": f"Line {n}.",
            "unsure": False, "start": None, "end": None, "decision": decision, "scene": False}
    if decision != "open":
        item["decided_at"] = AT
        item["decided_by"] = "owner"
    return item


class QueueTests(ArchiveTestCase):
    def setUp(self):
        super().setUp()
        for name, data in (("a.mp3", b"first"), ("b.mp3", b"second"), ("c.mp3", b"third"), ("d.mp3", b"fourth"),
                           ("e.mp3", b"fifth")):
            self.make(name, data)
        importer.import_folder(self.archive, self.src, now=LATE)
        self.paths = records.record_files(self.archive)
        self.ids = [path.stem for path in self.paths]  # file order
        # (Recorded time, Items) per file. 01:00+00:00 is after 03:30+03:00 (00:30 UTC), but sorts first as a string.
        plan = [(None, [stored_item(1)]),
                ("2025-06-01T01:00:00+00:00", [stored_item(1)]),
                ("2025-06-01T03:30:00+03:00", [stored_item(1, "accepted"), stored_item(2), stored_item(3)]),
                ("2024-01-01T10:00:00+02:00", [stored_item(1)]),
                ("2023-01-01T10:00:00+02:00", None)]  # no Items run yet
        for path, (recorded_at, found) in zip(self.paths, plan):
            record = json.loads(path.read_text(encoding="utf-8"))
            record["time"]["recorded_at_candidate"] = recorded_at
            if found is not None:
                record["processing"] = {"transcription": "done", "items": "done"}
                record["transcriptions"] = [{
                    "id": "tr-1", "created_at": "2026-11-20T12:00:00+02:00", "engine": "dummy", "engine_version": "0",
                    "model": "m", "model_sha256": "0" * 64, "device": "cpu", "compute_type": "none", "settings": {},
                    "audio_sha256": record["audio"]["sha256"], "elapsed_seconds": 1.0, "text": "lause",
                    "segments": []}]
                record["items_run"] = {"created_at": f"2026-12-01T0{len(found)}:00:00+02:00"}
                record["derived_items"] = found
            records.validate_record(record)
            path.write_text(json.dumps(record), encoding="utf-8")

    def order(self, result):
        return [(e.record_id, e.item_id) for e in result.entries]

    def test_open_items_oldest_recording_first_and_no_recorded_time_last(self):
        ids = self.ids
        self.assertEqual(self.order(review.queue(self.archive)),
                         [(ids[3], "it-1"), (ids[2], "it-2"), (ids[2], "it-3"), (ids[1], "it-1"), (ids[0], "it-1")])

    def test_an_entry_carries_the_run_time_and_the_item(self):
        entry = [e for e in review.queue(self.archive).entries if e.record_id == self.ids[2]][0]
        self.assertEqual(entry.seen, review.Seen("2026-12-01T03:00:00+02:00", "memo", "lause 2"))
        self.assertEqual(entry.item, stored_item(2))

    def test_one_id_limits_the_queue(self):
        self.assertEqual(self.order(review.queue(self.archive, self.ids[2])),
                         [(self.ids[2], "it-2"), (self.ids[2], "it-3")])
        self.assertEqual(review.queue(self.archive, self.ids[4]).entries, [])
        with self.assertRaises(review.ReviewError):
            review.queue(self.archive, "rec-0000000000000000")

    def test_an_unreadable_record_is_reported_not_dropped(self):
        self.paths[1].write_text("{not json", encoding="utf-8")
        result = review.queue(self.archive)
        self.assertEqual(result.unreadable, [self.paths[1].name])
        self.assertEqual(len(result.entries), 4)

    def test_a_decision_from_the_queue_leaves_the_queue(self):
        first = review.queue(self.archive).entries[0]
        review.decide(self.archive, first.record_id, first.item_id, first.seen, "accepted", by="owner",
                       lock_wait=0)
        self.assertNotIn((first.record_id, first.item_id), self.order(review.queue(self.archive)))
        self.assertEqual(len(review.queue(self.archive).entries), 4)

    def test_an_old_schema_record_blocks_the_queue(self):
        record = json.loads(self.paths[0].read_text(encoding="utf-8"))
        record["schema_version"] = 2
        for key in ("transcriptions", "corrections", "derived_items", "items_run"):
            record.pop(key, None)
        record["processing"] = {"transcription": "pending"}
        self.paths[0].write_text(json.dumps(record), encoding="utf-8")
        with self.assertRaises(arch.ArchiveError):
            review.queue(self.archive)


# ---- amendment B1-B3: the agent's decisions and `va decide` --------------------------------------------------

class AgentTests(ReviewBase):
    def test_an_agent_decision_is_stored_logged_and_shown_as_the_agents(self):
        self.decide("edited", by="agent", new_type="memo", new_summary="Phone Mikalle.")
        self.assertEqual(self.read()["derived_items"][0]["decided_by"], "agent")
        self.assertEqual(self.log()[-1]["by"], "agent")
        _, out, _ = self.run_cli("show", self.rec_id, "--archive", str(self.root))
        self.assertIn("; 1 edited by the agent;", out)
        self.assertIn(f"it-1  [memo]  EDITED by the agent {AT}\n", out)
        self.assertIn("  summary (agent): Phone Mikalle.\n", out)
        self.assertNotIn("owner", out)

    def test_an_unknown_decider_writes_nothing(self):
        for by in ("", "model", "Owner"):
            self.assert_refused(lambda: self.decide("accepted", by=by), "by must be owner or agent")

    def test_the_agent_reopens_its_own_decision_with_the_models_values(self):
        self.decide("edited", by="agent", new_type="memo", new_summary="Phone Mikalle.")
        removed = review.reopen(self.archive, self.rec_id, "it-1", self.run_at, by="agent", lock_wait=0,
                                now=lambda: LATER)
        self.assertEqual(removed, "edited")
        self.assertEqual(self.read()["derived_items"], [TODO_STORED, MEMORY_STORED])
        self.assertEqual(self.log()[-1], {"at": LATER, "command": "review-undo", "record": self.rec_id,
                                          "item": "it-1", "items_run": self.run_at, "decision": "edited",
                                          "decided_by": "agent", "by": "agent", "type_from": "memo",
                                          "type_to": "todo"})
        self.assert_verify_ok()

    def test_the_agent_never_reopens_the_owners_decision(self):
        self.decide("dismissed", by="owner")
        self.assert_refused(lambda: review.reopen(self.archive, self.rec_id, "it-1", self.run_at, by="agent",
                                                  lock_wait=0), "the owner's decision")
        review.reopen(self.archive, self.rec_id, "it-1", self.run_at, by="owner", lock_wait=0)
        self.assertEqual(self.read()["derived_items"][0], TODO_STORED)

    def test_reopen_refuses_an_open_item_and_an_old_run(self):
        self.assert_refused(lambda: review.reopen(self.archive, self.rec_id, "it-1", self.run_at, by="owner",
                                                  lock_wait=0), "is open")
        self.decide("accepted", by="agent")
        self.assert_refused(lambda: review.reopen(self.archive, self.rec_id, "it-1", "2026-12-04T09:59:59+02:00",
                                                  by="agent", lock_wait=0), "has new Items")

    def test_undo_needs_the_same_decider(self):
        receipt = self.decide("accepted", by="agent")
        record = self.read()
        record["derived_items"][0]["decided_by"] = "owner"  # as if the owner had made the same decision
        self.write(record)
        self.assert_refused(lambda: review.undo(self.archive, receipt, lock_wait=0), "changed since")


class DecideCliTests(ReviewBase):
    def cli(self, *args):
        return self.run_cli("decide", self.rec_id, *args, "--archive", str(self.root))

    def test_accept_edit_dismiss_and_reopen_print_ids_and_no_text(self):
        for args, line in (
                (("it-1", "edit", "--type", "memo", "--summary", "Phone Mikalle."), "it-1  edited by the agent"),
                (("it-2", "dismiss"), "it-2  dismissed by the agent"),
                (("it-2", "reopen"), "it-2  reopened (dismissed removed) by the agent"),
                (("it-2", "accept"), "it-2  accepted by the agent")):
            with self.subTest(args=args):
                code, out, err = self.cli(*args, "--by", "agent", "--run", self.run_at)
                self.assertEqual((code, out, err), (0, f"{self.rec_id}  {line}\n", ""))
        items_now = self.read()["derived_items"]
        self.assertEqual([(i["type"], i["summary"], i["decision"], i["decided_by"]) for i in items_now],
                         [("memo", "Phone Mikalle.", "edited", "agent"),
                          ("memory", "Visited Prahassa.", "accepted", "agent")])
        self.assert_verify_ok()

    def test_an_old_run_is_refused_with_exit_1_and_writes_nothing(self):
        before = self.written()
        code, out, err = self.cli("it-1", "accept", "--by", "agent", "--run", "2026-12-04T09:59:59+02:00")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("refused:", err)
        self.assertEqual(self.written(), before)

    def test_a_refusal_prints_no_text(self):
        code, _, err = self.cli("it-1", "edit", "--type", "todo", "--summary", "Call Mikalle tomorrow.",
                                "--by", "agent", "--run", self.run_at)
        self.assertEqual(code, 1)
        for word in TEXT_WORDS:
            self.assertNotIn(word, err)

    def test_flag_rules(self):
        for args, message in (
                (("it-1", "accept", "--type", "memo"), "--type and --summary work only with edit"),
                (("it-1", "dismiss", "--summary", "x"), "--type and --summary work only with edit"),
                (("it-1", "edit", "--summary", "x"), "edit needs --type")):
            with self.subTest(args=args):
                before = self.written()
                code, _, err = self.cli(*args, "--by", "agent", "--run", self.run_at)
                self.assertEqual(code, 2)
                self.assertIn(message, err)
                self.assertEqual(self.written(), before)

    def test_by_and_run_are_required(self):
        for args in (("it-1", "accept", "--run", "x"), ("it-1", "accept", "--by", "agent")):
            with self.subTest(args=args), self.assertRaises(SystemExit):
                self.cli(*args)

    def test_a_missing_item_is_refused(self):
        code, _, err = self.cli("it-9", "accept", "--by", "agent", "--run", self.run_at)
        self.assertEqual(code, 1)
        self.assertIn("has no Item it-9", err)
