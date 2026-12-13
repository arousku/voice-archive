import json
import unicodedata
import unittest

from voice_archive.due import event_time_line
from voice_archive.items import build_result, parse_answer
from voice_archive.scoring_dates import references, spoken_window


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
        # Recorded Saturday before the autumn change. "huomenna" ends at 26 October 00:00 local:
        # 25 October 21:00 UTC with +03:00, 22:00 UTC with +02:00. In between, the answer is not known.
        self.record["time"]["recorded_at_candidate"] = "2026-10-24T11:00:00+03:00"
        line = '  Event time (as said): "huomenna" (2026-10-25, computed from Recorded time)'
        for imported, marker in (("2026-10-25T20:59:00+00:00", ""),
                                 ("2026-10-25T21:00:00+00:00", " (window may have passed before import)"),
                                 ("2026-10-25T21:30:00+00:00", " (window may have passed before import)"),
                                 ("2026-10-25T21:59:00+00:00", " (window may have passed before import)"),
                                 ("2026-10-25T22:00:00+00:00", " (window passed before import)")):
            with self.subTest(imported=imported):
                self.record["sources"][0]["imported_at"] = imported
                self.assertEqual(self.show("Palauta kirjat huomenna.", "huomenna"), line + marker)

    def test_a_long_passed_window_is_marked_across_a_clock_change(self):
        self.record["sources"][0]["imported_at"] = "2027-02-01T12:00:00+02:00"
        for recorded, span, phrase, day in (
                ("2026-10-24T10:00:00+03:00", "Palauta kirjat huomenna.", "huomenna", "2026-10-25"),
                ("2026-10-22T10:00:00+03:00", "Return the books by Monday.", "by Monday", "2026-10-26")):
            with self.subTest(phrase=phrase):
                self.record["time"]["recorded_at_candidate"] = recorded
                self.assertEqual(self.show(span, phrase), f'  Event time (as said): "{phrase}" ({day}, '
                                 "computed from Recorded time) (window passed before import)")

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


# Each span ends in a fixed window, so only the soft word can stop its Event time. Made-up sentences.
SOFT_SPANS = (
    "I might return the books by Friday.", "I may return the books by Friday.",
    "We could return the books tomorrow.", "You should return the books by Friday.",
    "I would like to return the books by Friday.", "I'd like to return the books by Friday.",
    "I’d really like to return the books by Friday.",
    "Minun pitäisi palauttaa kirjat huomenna.", "Pitäisin kokouksen huomenna.",
    "Pitäisikö palauttaa kirjat huomenna.", "Pitäis palauttaa kirjat huomenna.",
    "Kirjat pitäs palauttaa huomenna.", "Kokous pidettäisiin huomenna.",
    "Voisin palauttaa kirjat huomenna.", "Voisitko palauttaa kirjat huomenna.",
    "Voisimme palauttaa kirjat huomenna.", "Ne vois palauttaa huomenna.",
    "Voisiks palauttaa kirjat huomenna.", "Voitaisiin palauttaa kirjat huomenna.",
    "Voitais palauttaa kirjat huomenna.",
    "Saatan palauttaa kirjat huomenna.", "Saatat palauttaa kirjat huomenna.",
    "Hän saattaa palauttaa kirjat huomenna.", "Saatamme palauttaa kirjat huomenna.",
    "Saatetaan palauttaa kirjat huomenna.", "Saattaisin palauttaa kirjat huomenna.",
    "Saattais olla hyvä palauttaa kirjat huomenna.", "Saatoin luvata palauttaa kirjat huomenna.",
    "Olen saattanut luvata palauttaa ne huomenna.", "Saatettaisiin palauttaa kirjat huomenna.",
    "Varmaan palautan kirjat huomenna.", "Varmaankin palautan kirjat huomenna.",
    "Haluaisin palauttaa kirjat huomenna.", "Haluaisimme palauttaa kirjat huomenna.",
    "Haluisitsä palauttaa kirjat huomenna.", "Haluttaisiin palauttaa kirjat huomenna.",
    "Mohl bych vrátit knihy do pátku.", "Mohla bys vrátit knihy do pátku.",
    "Měl bych vrátit knihy do pátku.", "Měli bychom vrátit knihy do pátku.",
    "Chtěla bych vrátit knihy do pátku.", "Chtěli byste vrátit knihy do pátku.",
    "Já bych ty knihy měla vrátit do pátku.", "Neměl bych ty knihy vrátit do pátku.",
    "Rád bych vrátil knihy do pátku.", "Ráda bych vrátila knihy do pátku.",
    "Kdybych mohl, vrátím knihy do pátku.", "Moh by to vrátit do pátku.",
    "Měli bysme vrátit knihy do pátku.",
    unicodedata.normalize("NFD", "Minun pitäisi palauttaa kirjat huomenna."),
    # Back vowels, front vowels and the spoken short forms.
    "He pitäisivät kokouksen huomenna.", "He pitäsivät kokouksen huomenna.",
    "Voisiksä palauttaa kirjat huomenna.", "Voisiksää palauttaa kirjat huomenna.",
    "Voisimma palauttaa kirjat huomenna.", "Saattas olla hyvä idea lähteä huomenna.",
    "Saattasin palauttaa kirjat huomenna.", "Kokous pidettäs huomenna.",
    "Voitas palauttaa kirjat huomenna.", "Ne saatettas palauttaa huomenna.",
    "Ne haluttas palauttaa huomenna.", "Haluasin palauttaa kirjat huomenna.",
    "Pitäisiki palauttaa kirjat huomenna.", "Varmaanki palautan kirjat huomenna.",
    "Varmaa palautan kirjat huomenna.", "Pitäisköhän palauttaa kirjat huomenna.",
    # English.
    "I would return the books by Friday.", "I'd return the books by Friday.",
    "I’d love to return the books by Friday.", "I would prefer to return the books by Friday.",
    "I would want to return the books by Friday.", "I ought to return the books by Friday.",
    "I oughta return the books by Friday.", "I will probably return the books by Friday.",
    "I hope to return the books by Friday.", "I am hoping to return the books by Friday.",
    "I MAY RETURN THE BOOKS BY FRIDAY.",
    # Finnish.
    "Kannattaisi palauttaa kirjat huomenna.", "Kannattais palauttaa kirjat huomenna.",
    "Vaikka palautan kirjat huomenna.", "Vaikkapa palautan kirjat huomenna.",
    "Taidan palauttaa kirjat huomenna.", "Hän taitaa palauttaa kirjat huomenna.",
    "Taidamme palauttaa kirjat huomenna.", "Taisin luvata palauttaa kirjat huomenna.",
    "Taitaisi olla paras lähteä huomenna.", "Olen tainnut luvata palauttaa ne huomenna.",
    "Minä kai palautan kirjat huomenna.", "Minä kaipa palautan kirjat huomenna.",
    "Palautan luultavasti kirjat huomenna.",
    "Olisi hyvä palauttaa kirjat huomenna.", "Olis hyvä palauttaa kirjat huomenna.",
    "Ois tosi hyvä palauttaa kirjat huomenna.", "Olisiko hyvä palauttaa kirjat huomenna.",
    "Tahtoisin palauttaa kirjat huomenna.", "Tahtoisimme palauttaa kirjat huomenna.",
    "Tahtois palauttaa kirjat huomenna.",
    # Czech: any conditional, also without a listed participle.
    "Vrátil bych knihy do pátku.", "Vrátila bys knihy do pátku.", "Vrátili bychom knihy do pátku.",
    "Vrátili byste knihy do pátku.", "Šli bysme pro knihy do pátku.",
    "Bylo by dobré vrátit knihy do pátku.", "Snad vrátím knihy do pátku.", "Asi vrátím knihy do pátku.",
    "Nejspíš vrátím knihy do pátku.", "Nejspíše vrátím knihy do pátku.",
    # Czech third person: "by" and a participle, in any order.
    "Měl by zavolat zítra.", "Mohl by to vrátit do pátku.", "Chtěla by ty knihy do pátku.",
    "Rád by ty knihy vrátil do pátku.", "Kdyby mohl, vrátí knihy do pátku.",
    "Zavolat by měl do pátku.",
    "Ehkäpä palautan kirjat huomenna.", "Ehkäs palautan kirjat huomenna.", "Jospa palautan kirjat huomenna.",
    # A decomposed word must not pass the older unsure check either.
    unicodedata.normalize("NFD", "Možná vrátím knihy dnes."),
    unicodedata.normalize("NFD", "Palauta ne, ehkä huomenna."),
)
# Firm wording keeps its Event time. Several words look like a soft word and are not one.
FIRM_SPANS = (
    ("I must return the books by Friday.", "by Friday"),
    ("I need to return the books by Friday.", "by Friday"),
    ("Return the books by Friday.", "by Friday"),
    ("Return the May issue by Friday.", None),  # two windows: the month and the day
    ("Return the books by 5 May 2027.", "by 5 May 2027"),
    ("Buy the mayonnaise by Friday.", "by Friday"),
    ("Täytyy palauttaa kirjat huomenna.", "huomenna"),
    ("Minun pitää palauttaa kirjat huomenna.", "huomenna"),
    ("Kirjat pitää viedä, palauta ne huomenna.", "huomenna"),
    ("Palauta kirjat varmasti huomenna.", "huomenna"),
    ("Osta voisarvia huomenna.", "huomenna"),
    ("Paista lettuja voissa huomenna.", "huomenna"),
    ("Voit palauttaa ne, vie ne huomenna.", "huomenna"),
    ("Haluan palauttaa kirjat huomenna.", "huomenna"),
    ("Musím vrátit knihy do pátku.", "do pátku"),
    ("Vrať knihy do pátku.", "do pátku"),
    ("Petr chtěl knihy zpátky, vrať je do pátku.", "do pátku"),
    ("Měl jsem je doma, vrať je do pátku.", "do pátku"),
    ("Kup chleba, ať by nechyběl, do pátku.", "do pátku"),
    # Not soft on purpose.
    ("I can return the books by Friday.", "by Friday"),
    ("I want to return the books by Friday.", "by Friday"),
    ("Voin palauttaa kirjat huomenna.", "huomenna"),
    ("Kannattaa palauttaa kirjat huomenna.", "huomenna"),
    ("Piti palauttaa ne, vie ne huomenna.", "huomenna"),
    ("Můžu to udělat do pátku.", "do pátku"),
    ("Musel jsem odejít, vrať knihy do pátku.", "do pátku"),
    # Words that only look soft.
    ("Palauta Kai Virtasen kirjat huomenna.", "huomenna"),
    ("Palauta kaikki kirjat huomenna.", "huomenna"),
    ("Vie asiakirjat huomenna.", "huomenna"),
    # English "by" beside a Czech participle.
    ("Měl jsem ten seznam, send it by Friday.", "by Friday"),
    ("Měl jsem ten seznam, send it by tomorrow.", "by tomorrow"),
    ("Měl jsem ten seznam, send it by next week.", "by next week"),
    ("Měl jsem ten seznam, send it by 5 May 2027.", "by 5 May 2027"),
    ("Chtěl ten seznam, send it by May 5, 2027.", "by May 5, 2027"),
)


class SoftWordTests(unittest.TestCase):
    def test_soft_wording_has_no_event_time(self):
        for span in SOFT_SPANS:
            with self.subTest(span=span):
                self.assertIsNone(spoken_window(span))

    def test_firm_wording_keeps_its_event_time(self):
        for span, phrase in FIRM_SPANS:
            with self.subTest(span=span):
                self.assertEqual(spoken_window(span), phrase)

    def test_only_a_time_makes_by_english_beside_a_czech_participle(self):
        self.assertIsNone(spoken_window("Měl jsem ten seznam from the man by the door, send it tomorrow."))

    def test_stored_due_of_a_soft_todo_is_not_shown(self):
        record = {"time": {}, "sources": [{"imported_at": "2026-11-18T21:59:00+00:00"}]}
        for span, phrase in (("I might return the books by Friday.", "by Friday"),
                             ("Pitäis palauttaa kirjat huomenna.", "huomenna"),
                             ("Měl bych vrátit knihy do pátku.", "do pátku")):
            with self.subTest(span=span):
                item = {"type": "todo", "unsure": False, "span": span, "due": phrase}
                self.assertIsNone(event_time_line(item, record))


class NoonFractionTests(unittest.TestCase):
    def test_a_fraction_of_noon_or_midnight_is_its_own_time(self):
        for plain, fraction in (("noon", "half past noon"), ("noon", "half to noon"),
                                ("noon", "quarter past noon"), ("noon", "quarter to noon"),
                                ("midnight", "half past midnight"), ("midnight", "half to midnight"),
                                ("midnight", "quarter past midnight"), ("midnight", "quarter to midnight"),
                                ("noon", "half-past noon"), ("midnight", "quarter-to midnight"),
                                ("noon", "half-past-noon")):
            for span, summary in ((plain, fraction), (fraction, plain)):
                with self.subTest(span=span, summary=summary):
                    self.assert_line(f"Call the library at {span}.", f"Call the library at {summary}.", dropped=1)
            with self.subTest(same=fraction):
                self.assert_line(f"Call the library at {fraction}.", f"Call the library at {fraction}.", dropped=0)

    def test_noon_and_midnight_fractions_have_their_clock_values(self):
        for spoken, written in (("half past noon", "12:30"), ("quarter to noon", "11:45"),
                                ("half past midnight", "00:30"), ("quarter to midnight", "23:45")):
            with self.subTest(spoken=spoken):
                # The number guard would drop a digit line first, so compare the references themselves.
                self.assertEqual(references(f"Call at {spoken}."), references(f"Call at {written}."))

    def test_plain_noon_still_supports_noon(self):
        self.assert_line("Soita kirjastoon keskipäivällä.", "Call the library at noon.", dropped=0)
        self.assert_line("Soita kirjastoon keskipäivällä.", "Call the library at half past noon.", dropped=1)

    def assert_line(self, span, summary, dropped):
        answer = {"text_quality": "good", "gist": "", "items": [
            {"type": "todo", "other_name": "", "span": span, "summary": summary, "unsure": False}]}
        [item], _, drops = build_result(parse_answer(json.dumps(answer)), {"text": span, "segments": []}, None)
        self.assertEqual(drops["summary_lines"], dropped)
        self.assertEqual(item["summary"], None if dropped else summary)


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
