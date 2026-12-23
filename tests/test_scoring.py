"""ADR 0005 (u) and (v) scoring with fabricated Records only."""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import unittest
from unittest import mock

from voice_archive import cli, records, task_export
from voice_archive.scoring_dates import unsupported_fields

from .test_labels import MARKER, LabelsBase, line, memory, memo, todo

IMPORTED = "2026-03-05T12:00:00+02:00"
RUN = "2026-03-05T12:05:00+02:00"


def item(number, span, kind="todo", summary=None, **extra):
    return {"id": f"it-{number}", "type": kind, "span": span, "summary": summary, "decision": "open", **extra}


class Scoring(LabelsBase):
    def store_items(self, rec_id, items, *, engine="cloud", model=None, created_at=RUN, **changes):
        path = records.find_record_path(self.archive, rec_id)
        record = records.load_record(path)
        record["sources"][0]["imported_at"] = IMPORTED
        record["sources"][0]["file_mtime_raw"] = "2022-01-01T00:00:00+00:00"
        record["processing"]["items"] = "done"
        record["derived_items"] = items
        run = {"created_at": created_at, "transcription_id": "tr-1", "where": engine, "prompt": "notes2",
               "model": model or {"local": "qwen3:14b", "cloud": "glm-5.3-flash"}[engine], "text_quality": "good",
               "reasoning": "none"}
        run.update(changes)
        record["items_run"] = run
        path.write_text(json.dumps(record), encoding="utf-8")
        return path

    def freeze(self, rows, development=()):
        self.sample(list(development), [row["id"] for row in rows])
        self.digest = hashlib.sha256(self.write("test", rows)).hexdigest()

    def score(self, *args, sha=None):
        code, out, err = self.run_cli("score", "--archive", str(self.root),
                                      "--test-sha256", sha or self.digest, *args)
        for marker in (MARKER, "viikolla", "perjantaina", "toothbrush", str(self.root)):
            self.assertNotIn(marker, out + err)
        return code, json.loads(out or err)

    def test_cli_measures_overlap_precision_and_typed_recall_without_changes(self):
        text = f"abcdefghij. {MARKER} viikolla. pqrstuvxyz. toothbrush."
        a = self.add((text,))
        b = self.add(("Empty of Labels.",))
        dev = self.add(("Development.",))
        path = self.store_items(a, [
            item(1, "ABCDE"),
            item(2, f"{MARKER} viikolla", "todo"),
            item(3, "pqrs", "memo"),
            item(4, "toothbrush", "other"),
        ])
        self.store_items(b, [])
        self.freeze([
            line(a, [todo("abcdefghij"), memory(f"{MARKER} viikolla"), memo("pqrstuvxyz")]),
            line(b, []),
        ], development=[dev])
        self.write("development", ["invalid development file"])
        before = self.snapshot(self.root)
        with mock.patch.object(records, "load_record", wraps=records.load_record) as load:
            code, out = self.score()
        self.assertEqual(code, 0)
        self.assertEqual(out["recall"]["explicit_todo"], {"labels": 1, "span_hits": 1, "typed_hits": 1})
        self.assertEqual(out["recall"]["memory"], {"labels": 1, "span_hits": 1, "typed_hits": 0})
        self.assertEqual(out["recall"]["memo"], {"labels": 1, "span_hits": 0, "typed_hits": 0})
        self.assertEqual(out["precision"], {"hits": 2, "items": 4, "false_positives": 2})
        self.assertEqual(out["false_positive_ids"], [{"record_id": a, "item_id": "it-3"},
                                                     {"record_id": a, "item_id": "it-4"}])
        self.assertEqual(out["import_lag"]["imported_to_items"], {"count": 2, "median_seconds": 300,
                                                                   "max_seconds": 300})
        self.assertEqual(out["import_lag"]["without_trusted_recorded_time"], 2)
        self.assertIsNone(out["exported_todos"])
        self.assertIsNone(out["extraction_mark"]["pass"])
        self.assertEqual(self.snapshot(self.root), before)
        self.assertEqual(load.call_count, 2)
        self.assertIn(mock.call(path), load.call_args_list)

    def test_one_item_earns_one_label_and_matching_can_reassign(self):
        text = "abcdefghij and klmnopqrst and uvwxyz0123"
        a = self.add((text,))
        self.store_items(a, [item(1, text), item(2, "klmnopqrst")])
        self.freeze([line(a, [todo("klmnopqrst"), todo("abcdefghij"), todo("uvwxyz0123", explicit="vague")])])
        _, out = self.score()
        self.assertEqual(out["recall"]["todo"], {"labels": 3, "span_hits": 3, "typed_hits": 2})
        self.assertEqual(out["recall"]["explicit_todo"]["typed_hits"], 2)
        self.assertEqual(out["precision"]["hits"], 2)

    def test_edited_and_dismissed_items_use_model_values(self):
        a = self.add((f"{MARKER} viikolla.",))
        self.store_items(a, [
            item(1, MARKER, "memo", "Invented date 2026-04-15"),
            item(2, "viikolla", "todo"),
        ])
        path = records.find_record_path(self.archive, a)
        record = records.load_record(path)
        record["derived_items"][0].update(decision="edited", model={"type": "todo", "summary": None})
        record["derived_items"][1]["decision"] = "dismissed"
        path.write_text(json.dumps(record), encoding="utf-8")
        self.freeze([line(a, [todo(MARKER), todo("viikolla")])])
        _, out = self.score()
        self.assertEqual(out["recall"]["todo"]["typed_hits"], 2)
        self.assertEqual(out["unsupported_date_fields"], 0)

    def gate_fixture(self, explicit, count, hits, extras=0, engine="cloud", wrong_types=0, clip_count=20):
        spans = [f"Step tag{i:02d}." for i in range(count)]
        false_spans = [f"Noise tag{i:02d}." for i in range(extras)]
        a = self.add((" ".join(spans + false_spans),))
        picks = [item(i + 1, span, "memo" if i < wrong_types else "todo")
                 for i, span in enumerate(spans[:hits] + false_spans)]
        self.store_items(a, picks, engine=engine)
        rows = [line(a, [todo(span, explicit="explicit" if i < explicit else "vague")
                         for i, span in enumerate(spans)])]
        for _ in range(clip_count - 1):
            rec_id = self.add(("No Label here.",))
            self.store_items(rec_id, [], engine=engine)
            rows.append(line(rec_id, []))
        self.freeze(rows)

    def test_explicit_gate_exactly_70_recall_and_50_precision(self):
        self.gate_fixture(10, 12, 7, extras=7)
        code, out = self.score()
        self.assertEqual(code, 0)
        self.assertEqual(out["extraction_mark"], {"recall_explicit": True, "pass": True})

    def test_wrong_type_and_low_precision_fail_independently(self):
        for extras, wrong_types in ((0, 1), (8, 0)):
            with self.subTest(extras=extras, wrong_types=wrong_types):
                self.gate_fixture(10, 10, 7, extras=extras, wrong_types=wrong_types)
                code, out = self.score()
                self.assertEqual(code, 1)
                self.assertFalse(out["extraction_mark"]["pass"])

    def test_q17_uses_all_todos_when_explicit_todos_are_below_ten(self):
        for hits, expected in ((7, True), (6, False)):
            with self.subTest(hits=hits):
                self.gate_fixture(3, 10, hits)
                code, out = self.score()
                self.assertEqual(code, int(not expected))
                self.assertEqual(out["extraction_mark"], {"recall_explicit": False, "pass": expected})

    def test_q17_small_holdout_and_local_comparison_have_no_mark(self):
        for explicit, total, engine in ((9, 9, "cloud"), (10, 10, "local")):
            with self.subTest(engine=engine):
                self.gate_fixture(explicit, total, 1, extras=3, engine=engine)
                code, out = self.score("--engine", engine)
                self.assertEqual(code, 0)
                self.assertEqual(out["extraction_mark"], {"recall_explicit": None, "pass": None})
                self.assertEqual(out["precision"]["false_positives"], 3)

    def test_a_frozen_subset_has_counts_only_even_with_ten_todos(self):
        self.gate_fixture(10, 10, 10, clip_count=1)
        code, out = self.score()
        self.assertEqual(code, 0)
        self.assertIsNone(out["extraction_mark"]["pass"])

    def test_nineteen_perfect_clips_do_not_issue_a_verdict(self):
        self.gate_fixture(10, 10, 10, clip_count=19)
        code, out = self.score()
        self.assertEqual(code, 0)
        self.assertEqual(out["extraction_mark"], {"recall_explicit": None, "pass": None})
        self.assertEqual(out["recall"]["explicit_todo"]["typed_hits"], 10)

    def test_help_distinguishes_successful_command_from_extraction_mark(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), self.assertRaises(SystemExit) as result:
            cli.main(["score", "--help"])
        self.assertEqual(result.exception.code, 0)
        help_text = " ".join(output.getvalue().split())
        for phrase in ("extraction_mark.pass", "null value means counts only", "19-clip Holdout",
                       "Exit 0 alone gives no verdict", "ADR 0008"):
            self.assertIn(phrase, help_text)

    def test_corrupt_missing_stale_or_wrong_run_never_returns_metrics(self):
        a = self.add(("Fix the shelf.",))
        self.freeze([line(a, [todo("Fix the shelf.")])])
        code, out = self.score()
        self.assertEqual((code, out["error"], out["record_ids"]), (2, "missing_items_run", [a]))
        self.store_items(a, [item(1, "Fix the shelf.")], transcription_id="tr-old")
        self.assertEqual(self.score()[1].get("error"), "stale_items_run")
        self.store_items(a, [], engine="local")
        self.assertEqual(self.score()[1].get("error"), "wrong_items_run")
        self.store_items(a, [], prompt="notes3")
        self.assertEqual(self.score()[1].get("error"), "wrong_items_run")
        self.store_items(a, [], reasoning="max")
        self.assertEqual(self.score()[1].get("error"), "wrong_items_run")
        self.store_items(a, [item(1, "Made up.")])
        self.assertEqual(self.score()[1].get("error"), "invalid_scoring_record")

    def test_unclear_and_empty_are_real_runs_but_cannot_supply_a_hit(self):
        a = self.add(("Fix the shelf.",))
        b = self.add(("",))
        self.freeze([line(a, [todo("Fix the shelf.")]), line(b, [])])
        self.store_items(a, [], text_quality="unclear")
        self.store_items(b, [], engine="local", text_quality="empty")
        code, out = self.score()
        self.assertEqual(code, 0)
        self.assertEqual(out["precision"]["items"], 0)
        self.assertEqual(out["recall"]["todo"]["typed_hits"], 0)

    def test_freeze_is_checked_before_reading_any_record(self):
        a = self.add(("Fix the shelf.",))
        self.freeze([line(a, [todo("Fix the shelf.")])])
        self.write("test", [line(a, [todo("Fix the shelf.")], skipped=1)])
        with mock.patch.object(records, "load_record", side_effect=AssertionError("unexpected read")):
            code, out = self.score()
        self.assertEqual(code, 2)
        self.assertNotIn("precision", out)

    def test_incomplete_bad_label_and_private_error_key_are_refused(self):
        a = self.add(("Fix the shelf.",))
        b = self.add(("Paint the shelf.",))
        for rows, sample in (([line(a, [])], [a, b]),
                             ([{**line(a, []), MARKER: True}], [a]),
                             ([line(a, [todo("No such Span")])], [a])):
            with self.subTest(rows=rows):
                self.sample([], sample)
                self.digest = hashlib.sha256(self.write("test", rows)).hexdigest()
                code, out = self.score()
                self.assertEqual(code, 2)
                self.assertNotIn("precision", out)

    def test_clock_offset_trust_conflicts_and_lag_aggregates(self):
        rows = []
        dates = (
            ("clock-checked", False, "2026-03-05T11:58:00+02:00", "2026-03-05T12:03:00+02:00"),
            ("clock-checked", False, "2026-03-05T08:54:00-01:00", "2026-03-05T10:09:00+00:00"),
            ("unverified", False, "2026-03-05T08:00:00+02:00", "2026-03-05T12:06:00+02:00"),
            ("clock-checked", True, "2026-03-05T08:00:00+02:00", "2026-03-05T12:04:00+02:00"),
            ("clock-checked", False, None, RUN),
        )
        for status, conflict, recorded, run in dates:
            rec_id = self.add(("Only a sound.",))
            path = self.store_items(rec_id, [], created_at=run)
            record = records.load_record(path)
            record["time"].update(recorded_at_candidate=recorded, recorded_at_status=status,
                                  recorded_at_conflict=conflict)
            path.write_text(json.dumps(record), encoding="utf-8")
            rows.append(line(rec_id, []))
        self.freeze(rows)
        _, out = self.score()
        self.assertEqual(out["import_lag"], {
            "recorded_to_imported": {"count": 2, "median_seconds": 240, "max_seconds": 360},
            "without_trusted_recorded_time": 3,
            "imported_to_items": {"count": 5, "median_seconds": 300, "max_seconds": 540},
        })

    def test_exports_measure_only_exported_todos_and_require_the_same_run(self):
        a = self.add(("Fix the shelf. Buy the toothbrush. Read a page.",))
        self.store_items(a, [item(1, "Fix the shelf."), item(2, "Buy the toothbrush."), item(3, "Read a page.")])
        self.freeze([line(a, [todo("Fix the shelf.")])])
        path = self.tmp / "exports.json"
        entries = [{"record_id": a, "item_id": f"it-{n}", "items_run_created_at": RUN} for n in (1, 2)]
        path.write_text(json.dumps({"weeks": 4, "items": entries}), encoding="utf-8")
        code, out = self.score("--exports", str(path))
        self.assertEqual(code, 0)
        self.assertEqual(out["exported_todos"], {
            "weeks": 4, "todos": 2, "todos_per_week": 0.5, "false_positives": 1, "false_positive_share": 0.5,
        })
        for bad in ([entries[0], entries[0]], [{**entries[0], "items_run_created_at": IMPORTED}],
                    [{**entries[0], "item_id": MARKER}]):
            path.write_text(json.dumps({"weeks": 4, "items": bad}), encoding="utf-8")
            self.assertEqual(self.score("--exports", str(path))[1].get("error"), "invalid_export_evidence")

    def test_date_support_uses_only_item_span_and_covered_due_phrases(self):
        a = self.add(("Soita kirjastoon. Käy tallilla. Palauta kirjat perjantaina. Ensi viikolla on koe.",))
        self.store_items(a, [item(1, "Soita kirjastoon.", summary="Call on Friday"),
                             item(2, "Käy tallilla.", summary="Visit next week", due="ensi viikolla"),
                             item(3, "Palauta kirjat perjantaina.", summary="Return books on Friday")])
        self.freeze([line(a, [todo("Soita kirjastoon."), todo("Käy tallilla.", due="Ensi viikolla"),
                              todo("Palauta kirjat perjantaina.", due="perjantaina")])])
        code, out = self.score()
        self.assertEqual(code, 1)
        self.assertEqual(out["unsupported_date_fields"], 1)
        self.assertEqual(out["unsupported_date_item_ids"], [{"record_id": a, "item_id": "it-1"}])

    def test_gate_writes_the_same_todos_to_tasks_and_export_evidence(self):
        a = self.add(("Use the library. Wash the toothbrush. A green bike.",))
        dev = self.add(("Dev only.",))
        self.store_items(dev, [item(1, "Dev only.")])
        path = self.store_items(a, [
            item(1, "Use the library.", summary="Call the library"),
            item(2, "Wash the toothbrush.", unsure=True),
            item(3, "A green bike.", "memory", "A green bike"),
        ])
        sha = records.load_record(path)["audio"]["sha256"]
        original = self.root / "originals" / "sha256" / sha[:2] / f"{sha}.wav"
        original.parent.mkdir(exist_ok=True)
        original.write_bytes(b"synthetic audio")
        self.freeze([line(a, [todo("Use the library.")])], development=[dev])
        before = self.snapshot(self.root)
        code, out = self.score("--tasks-weeks", "2")
        self.assertEqual(code, 0)
        self.assertEqual(out["exported_todos"], {
            "weeks": 2, "todos": 2, "todos_per_week": 1.0, "false_positives": 1, "false_positive_share": 0.5,
        })
        folder = self.state / out["tasks_export"]
        self.assertEqual(folder.stat().st_mode & 0o777, 0o700)
        tasks = folder / "tasks.md"
        exports = folder / "exports.json"
        self.assertEqual(tasks.stat().st_mode & 0o777, 0o600)
        self.assertEqual(exports.stat().st_mode & 0o777, 0o600)
        audio = f"  - [Original audio](../../archive/originals/sha256/{sha[:2]}/{sha}.wav#t=0.0,1.0)"
        self.assertEqual(tasks.read_text(encoding="utf-8").splitlines(), [
            "# Suggested", "", f"- Call the library — machine-written Item, glm-5.3-flash, `{a} / it-1`",
            "  - Span (machine caption): Use the library.", audio,
            f"- Wash the toothbrush. (unsure) — machine-written Item, glm-5.3-flash, `{a} / it-2`",
            audio,
        ])
        self.assertEqual(json.loads(exports.read_text(encoding="utf-8")), {"weeks": 2, "items": [
            {"record_id": a, "item_id": "it-1", "items_run_created_at": RUN},
            {"record_id": a, "item_id": "it-2", "items_run_created_at": RUN},
        ]})
        _, reread = self.score("--exports", str(exports))
        self.assertEqual(reread["exported_todos"], out["exported_todos"])
        self.assertEqual(self.snapshot(self.root), before)

    def test_gate_refuses_to_export_reviewed_items(self):
        a = self.add(("Call the library.",))
        self.store_items(a, [item(1, "Call the library.", decision="dismissed")])
        self.freeze([line(a, [todo("Call the library.")])])
        code, out = self.score("--tasks-weeks", "1")
        self.assertEqual((code, out["error"]), (2, "reviewed_items_in_export"))
        self.assertEqual(list(self.state.glob("m4-tasks-*")), [])

    def test_gate_exports_the_span_when_the_summary_fails_the_date_check(self):
        a = self.add(("Call the library.",))
        self.store_items(a, [item(1, "Call the library.", summary="Call the library on Friday.")])
        self.freeze([line(a, [todo("Call the library.")])])
        code, out = self.score("--write-tasks")
        self.assertEqual(code, 1)
        self.assertEqual(out["unsupported_date_fields"], 1)
        self.assertEqual(out["exported_todos"]["todos"], 1)
        self.assertIsNone(out["exported_todos"]["todos_per_week"])
        self.assertEqual(out["exported_todos"]["false_positive_share"], 0.0)
        tasks = self.state / out["tasks_export"] / "tasks.md"
        self.assertEqual(tasks.read_text(encoding="utf-8").splitlines()[-1],
                         f"- Call the library. — machine-written Item, glm-5.3-flash, `{a} / it-1`")
        _, reread = self.score("--exports", str(tasks.with_name("exports.json")))
        self.assertEqual(reread["exported_todos"], out["exported_todos"])

    def test_gate_cleans_up_if_writing_the_evidence_fails(self):
        a = self.add(("Call the library.",))
        self.store_items(a, [item(1, "Call the library.")])
        self.freeze([line(a, [todo("Call the library.")])])
        write = task_export.atomic_write_bytes

        def fail_second(path, data):
            if path.name == "exports.json":
                self.assertEqual(list(self.state.glob("m4-tasks-*")), [])
                raise OSError("test failure")
            return write(path, data)

        with mock.patch.object(task_export, "atomic_write_bytes", side_effect=fail_second):
            code, out = self.score("--tasks-weeks", "1")
        self.assertEqual((code, out["error"]), (2, "tasks_export_failed"))
        self.assertEqual(list(self.state.glob("m4-tasks-*")), [])
        self.assertEqual(list(self.state.glob(".m4-tasks-*")), [])

    def test_gate_refuses_to_write_tasks_inside_the_archive(self):
        a = self.add(("Call the library.",))
        self.store_items(a, [item(1, "Call the library.")])
        self.freeze([line(a, [todo("Call the library.")])])
        before = self.snapshot(self.root)
        with mock.patch.dict("os.environ", {"VOICE_ARCHIVE_STATE": str(self.root / "state")}):
            code, out = self.score("--write-tasks")
        self.assertEqual((code, out["error"]), (2, "tasks_export_failed"))
        self.assertEqual(self.snapshot(self.root), before)

    def test_gate_requires_the_name_list_digest_when_requested(self):
        a = self.add(("Call the library.",))
        digest = "a" * 64
        self.freeze([line(a, [todo("Call the library.")])])
        self.store_items(a, [item(1, "Call the library.")], name_list=False, name_list_sha256=digest)
        code, out = self.score("--name-list-sha256", digest)
        self.assertEqual(code, 0)
        self.assertTrue(out["name_list_verified"])
        self.store_items(a, [item(1, "Call the library.")])
        code, out = self.score("--name-list-sha256", digest, "--write-tasks")
        self.assertEqual((code, out["error"]), (2, "wrong_name_list"))
        self.assertEqual(list(self.state.glob("m4-tasks-*")), [])


class DateFaults(unittest.TestCase):
    def test_counts_summary_and_due_independently(self):
        span = "Return the books before Friday."
        for summary, due, expected in (
            ("Return the books before Friday.", "before Friday", 0),
            ("Return the books before Friday.", "by Friday", 1),
            ("Return the books after Friday.", "before Friday", 1),
            ("Return the books after Friday.", "by Friday", 2),
            ("Return the books before Friday.", "sometime later", 1),
        ):
            with self.subTest(summary=summary, due=due):
                self.assertEqual(unsupported_fields({"span": span, "summary": summary, "due": due}, []), expected)

    def test_planted_faults_are_flagged(self):
        for span, summary, due, expected in (
            ("perjantaina", "Do it on June 12, 2026", "2026-06-12", 2),
            ("12.6.2026", "Due June 13, 2026", None, 1),
            ("4/6/2026", "Due June 4, 2026", None, 1),
            ("4/6/2026", "Due 4/6/2026", None, 0),
            ("ennen perjantaita", "After Friday", None, 1),
            ("ennen perjantaita", "Before Friday", None, 0),
            ("aikaisintaan huomenna", "by tomorrow", None, 1),
            ("aikaisintaan huomenna", "no earlier than tomorrow", None, 0),
            ("starting on 2026-11-20", "on 2026-11-20", None, 1),
            ("Friday onwards", "on Friday", None, 1),
            ("Come Friday at 2; Saturday before 2 pm.", "Come Friday before 2 pm.", None, 1),
            ("nejpozdějİ pátek", "by Friday", None, 0),
            ("in " + "9" * 4500 + " days", "in two days", None, 1),
            ("joskus myöhemmin", None, "soon", 1),
            ("perjantaina kello 14.30", "Friday at 2:30 pm", None, 0),
            ("perjantaina kello 14.30", "Friday at 2:40 pm", None, 1),
            ("ensi perjantaina", "last Friday", None, 1),
            ("next month", "this month", None, 1),
            ("12.6.2026, 13.7.2026", "Due June 13, 2026", None, 1),
            ("příští týden", "next week", None, 0),
            ("huomenna", "Call the day after tomorrow", None, 1),
            ("Only a sound", "Submit this weekend", None, 1),
            ("ensi kesänä", "last summer", None, 1),
            ("maanantaina kello 5 ja tiistaina kello 7", "Monday at 7", None, 1),
            ("lauantaina", "Saturday morning", None, 1),
            ("lauantaina aamulla", "Saturday morning", None, 0),
            ("kello 9", "at quarter past nine", None, 1),
            ("keskipäivällä", "at half past noon", None, 1),
            ("at half past noon", "at noon", None, 1),
            ("keskiyöllä", "at quarter to midnight", None, 1),
            ("keskipäivällä", "at half-past noon", None, 1),
            ("keskiyöllä", "at quarter-to midnight", None, 1),
            ("at half past noon", "at half-past noon", None, 0),
        ):
            with self.subTest(span=span, summary=summary, due=due):
                self.assertEqual(unsupported_fields({"span": span, "summary": summary, "due": due}, []), expected)
