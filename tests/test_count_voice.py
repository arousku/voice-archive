"""scripts/count_voice.py: the one-pass owner count for the voice tuning run. Fictional text, a fake client.

Both reports are made by the real trial (a Name list run with the list off, then `--prompt grouped,notes`), so a
change of the report format breaks these tests. Expected counts are written by hand.
"""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path

from .base import REPO
from .test_summary_trial import CALL, INVENTED, LIST_FILE, NAME_TEXT, SequenceClient, TrialBase, answer

spec = importlib.util.spec_from_file_location("count_voice", REPO / "scripts" / "count_voice.py")
count_voice = importlib.util.module_from_spec(spec)
spec.loader.exec_module(count_voice)

NOTES_CALL = {**CALL, "summary": "I call mummi tomorrow."}
CAR = {**INVENTED, "summary": "Fetch the car for Aino."}  # the guard drops it: Aino is not in the Span


class CountVoiceTests(TrialBase):
    def setUp(self):
        super().setUp()
        self.set_text(NAME_TEXT)
        path = self.root / "name-list.txt"
        path.write_text(LIST_FILE, encoding="utf-8")
        os.chmod(path, 0o600)

    def report(self, client, *extra) -> Path:
        _, out, _ = self.run_trial(client, *extra)
        return Path(out[-1].split(": ", 1)[1])

    def reports(self, old_items=(CALL,), notes_items=(NOTES_CALL,)):
        old = self.report(SequenceClient(answer(list(old_items), gist="A call.")), "--name-list", "off")
        new = self.report(SequenceClient(answer([CALL, CAR], gist="We call."),
                                         answer(list(notes_items), gist="a call, a car")), "--prompt", "grouped,notes")
        return old, new

    def count(self, keys, old_items=(CALL,)):
        old, new = self.reports(old_items)
        pressed, shown = iter(keys), []
        code = count_voice.main(str(old), str(new), key=lambda: next(pressed),
                                out=lambda text="", **_: shown.append(text))
        result = shown[shown.index("\033[2J\033[H") + 1:] if "\033[2J\033[H" in shown else []
        return code, shown, result

    def test_questions_in_order_with_an_ignored_key_and_an_undo(self):
        # grouped: keep item 1 y, keep item 2 n; notes: gist untrue y, line untrue n, keep y -> undo -> n; prefer y
        code, shown, result = self.count(["y", "x", "n", "y", "n", "y", "u", "n", "y"])
        self.assertEqual(code, 0)
        self.assertEqual(result, [
            "Voice tuning run result (counts only):",
            "repeat check, items per clip, old list-off -> new grouped:",
            f"  {self.rec_id}  1 -> 2",
            "PASS  rule 1: untrue lines in notes <= 11 (baseline 13): 1 (1 gists, 0 summaries)",
            "PASS  rule 2: voice lines in notes <= 1: 1",
            "PASS  rule 3: keep notes >= keep grouped - 1: notes 0, grouped 1",
            "PASS  rule 4: owner prefers the notes voice: yes",
            "STAYS  gist (Q13, at most 1 untrue gist in notes): 1",
            "VERDICT: notes is the holdout candidate"])
        screens = [s for s in shown if s.startswith("\033[2J\033[Hquestion")]
        self.assertTrue(screens[0].startswith("\033[2J\033[Hquestion 1 of 6\n\nclip 1 of 1  ·  prompt grouped  ·  item 1"))
        self.assertEqual(len(screens), 9)  # 6 questions, plus a redraw after "x" and two after the undo
        self.assertIn("item 2 of 2  [memory]\n\n  line: Fetch the car for Aino.  (dropped by the check)", screens[2])
        self.assertIn("prompt notes  ·  gist\n\n  a call, a car\n\nIs this gist UNTRUE", screens[3])

    def test_the_result_shows_no_word_of_a_line_or_a_span(self):
        _, _, result = self.count(["y", "n", "y", "n", "n", "y"])
        shown = "\n".join(result).casefold()
        for secret in ("mummi", "aino", "call", "car", "soittaa", "pekan"):
            self.assertNotIn(secret, shown)

    def test_a_failed_rule_closes_the_voice_rule(self):
        _, _, result = self.count(["y", "y", "y", "y", "n", "n"])
        self.assertIn("FAIL  rule 3: keep notes >= keep grouped - 1: notes 0, grouped 2", result)
        self.assertIn("FAIL  rule 4: owner prefers the notes voice: no", result)
        self.assertEqual(result[-1], "VERDICT: the voice rule is closed")

    def test_more_than_one_untrue_gist_removes_the_gist_but_is_not_a_rule(self):
        old, new = self.reports()
        two = self.tmp / "two.md"  # the same clip again under a second id: two notes gists
        text = new.read_text(encoding="utf-8")
        two.write_text(text + text.replace(self.rec_id, "rec-0123456789abcdef"), encoding="utf-8")
        # per clip: keep y, keep n, gist untrue y, line untrue n, keep y; then prefer y
        keys, shown = iter(["y", "n", "y", "n", "y"] * 2 + ["y"]), []
        count_voice.main(str(old), str(two), key=lambda: next(keys), out=lambda text="", **_: shown.append(text))
        self.assertIn("  rec-0123456789abcdef  - -> 2", shown)
        self.assertIn("PASS  rule 1: untrue lines in notes <= 11 (baseline 13): 2 (2 gists, 0 summaries)", shown)
        self.assertIn("FAIL  rule 2: voice lines in notes <= 1: 2", shown)
        self.assertIn("REMOVED  gist (Q13, at most 1 untrue gist in notes): 2", shown)
        self.assertEqual(shown[-1], "VERDICT: the voice rule is closed")

    def test_a_repeat_that_differs_by_more_than_one_item_stops_the_judging(self):
        _, _, result = self.count(["y", "y", "n", "n", "y", "y"], old_items=())
        self.assertIn(f"  {self.rec_id}  0 -> 2  DIFFERS BY MORE THAN 1", result)
        self.assertEqual(result[-1], "STOP: the repeat check differs; the owner decides before anyone judges.")

    def test_quit_counts_nothing(self):
        code, shown, result = self.count(["y", "q"])
        self.assertEqual((code, shown[-1], result), (1, "\nquit, nothing counted", []))

    def test_it_writes_nothing(self):
        old, new = self.reports()
        before_root, before_state = self.snapshot(self.root), self.snapshot(self.state)
        keys = iter(["n"] * 6)
        count_voice.main(str(old), str(new), key=lambda: next(keys), out=lambda *a, **k: None)
        self.assertEqual((self.snapshot(self.root), self.snapshot(self.state)), (before_root, before_state))

    def test_a_dropped_notes_line_with_i_counts_as_a_voice_line(self):
        old, new = self.reports(notes_items=(NOTES_CALL, {**CAR, "summary": "I fetch the car for Aino."}))
        self.assertIn("summary (DROPPED): I fetch the car for Aino.", new.read_text(encoding="utf-8"))
        keys, shown = iter(["n"] * 8), []
        count_voice.main(str(old), str(new), key=lambda: next(keys), out=lambda text="", **_: shown.append(text))
        self.assertIn("FAIL  rule 2: voice lines in notes <= 1: 2", shown)

    def test_the_repeat_check_uses_only_the_list_off_arm_of_the_old_report(self):
        old = self.report(SequenceClient(answer([CALL, CAR], gist="Off."),
                                         answer([CALL, CAR, {**CALL, "span": "Pekan auto"}], gist="On.")),
                          "--name-list", "on,off")
        _, new = self.reports()
        keys, shown = iter(["n"] * 6), []
        count_voice.main(str(old), str(new), key=lambda: next(keys), out=lambda text="", **_: shown.append(text))
        self.assertIn(f"  {self.rec_id}  2 -> 2", shown)


class VerdictTests(TrialBase):
    REPEAT = [("rec-0123456789abcdef", 1, 2, False)]

    def rules(self, gists=0, summaries=0, voice=0, keep_g=5, keep_n=5, prefer=True):
        return count_voice.verdict(self.REPEAT, gists, summaries, voice, keep_g, keep_n, prefer)

    def test_the_bars_at_their_edges(self):
        self.assertIn("PASS  rule 1: untrue lines in notes <= 11 (baseline 13): 11 (1 gists, 10 summaries)",
                      self.rules(gists=1, summaries=10))
        self.assertIn("FAIL  rule 1: untrue lines in notes <= 11 (baseline 13): 12 (1 gists, 11 summaries)",
                      self.rules(gists=1, summaries=11))
        self.assertIn("PASS  rule 2: voice lines in notes <= 1: 1", self.rules(voice=1))
        self.assertIn("FAIL  rule 2: voice lines in notes <= 1: 2", self.rules(voice=2))
        self.assertIn("PASS  rule 3: keep notes >= keep grouped - 1: notes 4, grouped 5", self.rules(keep_n=4))
        self.assertIn("FAIL  rule 3: keep notes >= keep grouped - 1: notes 3, grouped 5", self.rules(keep_n=3))
        self.assertIn("STAYS  gist (Q13, at most 1 untrue gist in notes): 1", self.rules(gists=1))
        self.assertIn("REMOVED  gist (Q13, at most 1 untrue gist in notes): 2", self.rules(gists=2))

    def test_all_pass_makes_the_candidate_and_the_gist_count_is_not_a_rule(self):
        self.assertEqual(self.rules(gists=2)[-1], "VERDICT: notes is the holdout candidate")
        self.assertEqual(self.rules(prefer=False)[-1], "VERDICT: the voice rule is closed")
