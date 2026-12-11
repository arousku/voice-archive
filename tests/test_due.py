import json
import unittest

from voice_archive.due import event_time_line
from voice_archive.items import build_result, parse_answer
from voice_archive.scoring_dates import spoken_window


class EventTimeTests(unittest.TestCase):
    def setUp(self):
        self.record = {
            "time": {"recorded_at_candidate": "2026-11-18T16:00:00+02:00", "recorded_at_status": "clock-checked",
                     "recorded_at_conflict": False},
            "sources": [{"imported_at": "2026-11-18T21:59:00+00:00"}],
        }

    def show(self, span, phrase, **changes):
        item = {"type": "todo", "unsure": False, "span": span, "due": phrase, **changes}
        return event_time_line(item, self.record)

    def test_phrase_must_describe_a_single_fixed_window(self):
        for span in ("Palauta kirjat pian.", "Palauta kirjat joskus myöhemmin.",
                     "Maybe return the books by Friday.", "Do not return the books on Friday.",
                     "Return the books by Friday or on Monday.", "Ask about the Friday session.",
                     "Tell them what happened before Friday.", "Kerro mitä tapahtui ennen perjantaita.",
                     "Palauta kirjat aikaisintaan huomenna.", "Return the books no earlier than tomorrow.",
                     "Return the books around Friday.", "Return the books starting on 2026-11-20.",
                     "Return the books no sooner than tomorrow.", "Return the books on Friday onwards."):
            with self.subTest(span=span):
                self.assertIsNone(spoken_window(span))

    def test_explicit_fixed_window_keeps_original_qualifier(self):
        for span, phrase in (("Palauta kirjat ennen perjantaita.", "ennen perjantaita"),
                             ("Palauta kirjat perjantaihin mennessä.", "perjantaihin mennessä"),
                             ("Return the books by next month.", "by next month"),
                             ("Return the books tomorrow.", "tomorrow"),
                             ("Vrať knihy do pátku.", "do pátku")):
            with self.subTest(span=span):
                self.assertEqual(spoken_window(span), phrase)

    def test_same_weekday_and_long_window_stay_as_said(self):
        self.assertIn("(ambiguous day)", self.show("Return the books by Wednesday.", "by Wednesday"))
        self.assertIn("(no exact day)", self.show("Return the books by next week.", "by next week"))
        self.assertIn("(no exact day)", self.show("Call the library on Friday.", "on Friday"))
        self.assertIn("(no exact day)", self.show("Return the books by 4/6/2026.", "by 4/6/2026"))

    def test_late_check_respects_offset_and_full_day(self):
        span, phrase = "Return the books by 2026-11-18.", "by 2026-11-18"
        line = '  Event time (as said): "by 2026-11-18"'
        self.assertEqual(self.show(span, phrase), line)
        self.record["sources"][0]["imported_at"] = "2026-11-18T22:00:00+00:00"
        self.assertEqual(self.show(span, phrase), line + " (window passed before import)")

    def test_before_a_day_ends_at_its_start(self):
        self.record["sources"][0]["imported_at"] = "2026-11-20T08:00:00+02:00"
        line = self.show("Return the books before Friday.", "before Friday")
        self.assertIn("window passed before import", line)

    def test_offset_at_a_clock_change_is_uncertain(self):
        self.record["time"]["recorded_at_candidate"] = "2026-10-24T11:00:00+03:00"
        self.record["sources"][0]["imported_at"] = "2026-10-25T21:30:00+00:00"
        line = self.show("Palauta kirjat huomenna.", "huomenna")
        self.assertIn("2026-10-25", line)
        self.assertNotIn("window passed before import", line)

    def test_invalid_calendar_date_stays_as_said(self):
        self.assertIn("(ambiguous day)", self.show("Return the books by 2026-02-30.", "by 2026-02-30"))

    def test_no_display_for_wrong_type_dismissal_uncertainty_or_invented_phrase(self):
        span = "Call the library on Friday."
        self.assertIsNone(self.show(span, "on Monday"))
        self.assertIsNone(self.show(span, "on Friday", type="memo"))
        self.assertIsNone(self.show(span, "on Friday", decision="dismissed"))
        self.assertIsNone(self.show(span, "on Friday", unsure=True))

    def test_computed_friday_requires_a_checked_clock_with_an_offset(self):
        span = "Return the books by Friday."
        phrase = "by Friday"
        line = '  Event time (as said): "by Friday"'
        self.record["sources"][0]["imported_at"] = "2026-11-19T13:00:00+00:00"
        self.record["time"]["file_mtime_raw"] = "2026-11-21T07:00:00+00:00"
        self.assertEqual(self.show(span, phrase), line + " (2026-11-20, computed from Recorded time)")
        checked = self.record["time"].copy()
        for fault in (
            {"recorded_at_status": "unverified"},
            {"recorded_at_conflict": True},
            {"recorded_at_candidate": "2026-11-18T16:00:00"},
        ):
            with self.subTest(fault=fault):
                self.record["time"] = {**checked, **fault}
                self.assertEqual(self.show(span, phrase), line + " (Recorded time untrusted)")

    def test_relative_day_uses_the_recorded_local_day(self):
        self.record["time"]["recorded_at_candidate"] = "2026-11-19T00:30:00+02:00"
        self.record["sources"][0]["imported_at"] = "2026-11-21T12:00:00+00:00"
        self.assertEqual(
            self.show("Palauta kirjat huomenna.", "huomenna"),
            '  Event time (as said): "huomenna" (2026-11-20, computed from Recorded time)'
            ' (window passed before import)',
        )

    def test_absolute_spoken_date_survives_without_checked_recorded_time(self):
        self.record["time"]["recorded_at_status"] = "unverified"
        self.assertEqual(self.show("File by 20 November 2026.", "by 20 November 2026"),
                         '  Event time (as said): "by 20 November 2026"')


class EventTimeBuildTests(unittest.TestCase):
    def build(self, span, summary, **changes):
        answer = {"text_quality": "good", "gist": "", "items": [
            {"type": "todo", "other_name": "", "span": span, "summary": summary, "unsure": False, **changes},
        ]}
        stored, _, drops = build_result(parse_answer(json.dumps(answer)), {"text": span, "segments": []}, None)
        [item] = stored
        self.assertEqual(item["span"], span)
        return item, drops["summary_lines"]

    def test_model_due_field_cannot_replace_the_spoken_phrase(self):
        item, dropped = self.build("Palauta kirjat ennen perjantaita.", "Return the books before Friday.",
                                   due="by 2026-11-20")
        self.assertEqual(item.get("due"), "ennen perjantaita")
        self.assertEqual(dropped, 0)

    def test_date_faults_drop_the_summary_and_keep_the_todo(self):
        for span, summary, due in (
            ("Return the books by Friday.", "Return the books by November 20, 2026.", "by Friday"),
            ("File by 12 June 2026 and submit by 13 July 2026.", "File by 13 June 2026.", None),
            ("Palauta kirjat ennen perjantaita.", "Return the books after Friday.", "ennen perjantaita"),
            ("Call on Friday at 2 or on Saturday at 3.", "Call on Friday at 3.", None),
        ):
            with self.subTest(summary=summary):
                item, dropped = self.build(span, summary)
                self.assertEqual(item["type"], "todo")
                self.assertIsNone(item["summary"])
                self.assertEqual(item.get("due"), due)
                self.assertEqual(dropped, 1)

    def test_vague_or_uncertain_todo_has_no_due_field(self):
        for span, summary, changes in (
            ("Return the books sometime later.", "Return the books by Friday.", {"due": "by Friday"}),
            ("Maybe return the books by Friday.", "Maybe return the books by Friday.", {}),
            ("Return the books around Friday.", "Return the books around Friday.", {}),
            ("Return the books by Friday.", "Return the books by Friday.", {"unsure": True}),
            ("Return the books by Friday.", "Return the books by Friday.", {"type": "memo"}),
        ):
            with self.subTest(span=span, changes=changes):
                item, _ = self.build(span, summary, **changes)
                self.assertNotIn("due", item)
