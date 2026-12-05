import unittest

from voice_archive.due import event_time_line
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
