"""scripts/count_finnish.py: the one-pass owner count for the Finnish line trial. Fictional text, a fake client.

The report is made by the real trial (`--prompt notes,notes_fi`), so a change of the report format breaks these
tests. Expected counts are written by hand.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

from .base import REPO
from .test_summary_trial import NOTE_CALL, SequenceClient, TrialBase, answer

spec = importlib.util.spec_from_file_location("count_finnish", REPO / "scripts" / "count_finnish.py")
count_finnish = importlib.util.module_from_spec(spec)
spec.loader.exec_module(count_finnish)

FI_CALL = {**NOTE_CALL, "summary": "Soita Mikalle huomenna."}
# The guard drops it: "huomenna" (tomorrow) and the name Aino are not in this Span.
FI_INVENTED = {"type": "todo", "other_name": "", "span": "ostaa maitoa kaupasta",
               "summary": "Osta huomenna Ainolle maitoa.", "unsure": False}


class CountFinnishTests(TrialBase):
    def report(self, prompts="notes,notes_fi"):
        client = SequenceClient(answer([NOTE_CALL], gist="a call"), answer([FI_CALL, FI_INVENTED], gist="a call"))
        _, out, _ = self.run_trial(client, "--prompt", prompts)
        return Path(out[-1].split(": ", 1)[1])

    def count(self, keys, path=None):
        path = path or self.report()
        pressed, shown = iter(keys), []
        code = count_finnish.main(str(path), key=lambda: next(pressed), out=lambda text="", **_: shown.append(text))
        result = shown[shown.index("\033[2J\033[H") + 1:] if "\033[2J\033[H" in shown else []
        return code, shown, result

    def test_one_untrue_line_and_a_preference_pass(self):
        code, _, result = self.count(["n", "y", "y"])
        self.assertEqual(code, 0)
        self.assertEqual(result, [
            "Finnish line trial result (counts only):",
            "items per clip, notes -> notes_fi:",
            f"  {self.rec_id}  1 -> 2",
            "PASS  rule 1: untrue Finnish lines <= 1: 1 of 2",
            "PASS  rule 2: owner prefers Finnish lines to type and span only: yes",
            "VERDICT: Finnish summary lines stay"])

    def test_two_untrue_lines_fail(self):
        _, _, result = self.count(["y", "y", "y"])
        self.assertIn("FAIL  rule 1: untrue Finnish lines <= 1: 2 of 2", result)
        self.assertEqual(result[-1], "VERDICT: items show type and span only")

    def test_no_preference_fails(self):
        _, _, result = self.count(["n", "n", "n"])
        self.assertIn("FAIL  rule 2: owner prefers Finnish lines to type and span only: no", result)
        self.assertEqual(result[-1], "VERDICT: items show type and span only")

    def test_questions_only_for_notes_fi_with_an_ignored_key_an_undo_and_the_dropped_mark(self):
        # line 1 untrue y -> undo -> n; "x" ignored; line 2 n; prefer y
        code, shown, result = self.count(["y", "u", "n", "x", "n", "y"])
        self.assertEqual(code, 0)
        self.assertIn("PASS  rule 1: untrue Finnish lines <= 1: 0 of 2", result)
        screens = [s for s in shown if s.startswith("\033[2J\033[Hquestion")]
        self.assertEqual(len(screens), 6)
        self.assertTrue(screens[0].startswith("\033[2J\033[Hquestion 1 of 3\n\nclip 1 of 1  ·  item 1 of 2  [todo]"))
        self.assertIn("  line: Soita Mikalle huomenna.\n\n  span: soittaa Mikalle huomenna", screens[0])
        self.assertIn("  line: Osta huomenna Ainolle maitoa.  (dropped by the check)", screens[4])
        self.assertNotIn("Call Mika", "".join(screens))  # the notes part is never asked

    def test_the_result_shows_no_word_of_a_line_or_a_span(self):
        _, _, result = self.count(["n", "n", "y"])
        shown = "\n".join(result).casefold()
        for secret in ("mika", "soit", "aino", "maito", "osta", "call"):
            self.assertNotIn(secret, shown)

    def test_quit_counts_nothing(self):
        code, shown, result = self.count(["n", "q"])
        self.assertEqual(code, 1)
        self.assertEqual(shown[-1], "\nquit, nothing counted")
        self.assertEqual(result, [])

    def test_a_report_without_notes_fi_is_refused(self):
        client = SequenceClient(answer([NOTE_CALL], gist="a call"), answer([NOTE_CALL], gist="a call"))
        _, out, _ = self.run_trial(client, "--prompt", "grouped,notes")
        code, shown, _ = self.count([], path=Path(out[-1].split(": ", 1)[1]))
        self.assertEqual(code, 1)
        self.assertEqual(shown, ["no notes_fi part in this report, nothing counted"])

    def test_an_unclear_clip_asks_no_line(self):
        client = SequenceClient(answer([NOTE_CALL], gist="a call"), answer([FI_CALL], quality="unclear", gist=""))
        _, out, _ = self.run_trial(client, "--prompt", "notes,notes_fi")
        code, shown, result = self.count(["n"], path=Path(out[-1].split(": ", 1)[1]))
        self.assertEqual(code, 0)
        screens = [s for s in shown if s.startswith("\033[2J\033[Hquestion")]
        self.assertEqual(len(screens), 1)
        self.assertIn("question 1 of 1\n\nAll lines done.", screens[0])
        self.assertIn("PASS  rule 1: untrue Finnish lines <= 1: 0 of 0", result)
