"""WER (M3 slice B). Fictional text only; every expected count is counted by hand, not by the code."""

from __future__ import annotations

import unittest

from voice_archive import wer


def strict(ref, hyp):
    s = wer.score(ref, hyp)
    return s.edits, s.words


def norm(ref, hyp):
    s = wer.score(ref, hyp, normalised=True)
    return s.edits, s.words


class EditTests(unittest.TestCase):
    def test_one_wrong_and_one_missing_word(self):
        # meen -> menen is wrong, huomenna is missing
        self.assertEqual(strict("mä meen kauppaan huomenna", "mä menen kauppaan"), (2, 4))

    def test_one_wrong_word_is_not_a_missing_plus_an_extra_word(self):
        self.assertEqual(strict("koira juoksee pihalla", "kissa juoksee pihalla"), (1, 3))

    def test_extra_words_only(self):
        self.assertEqual(strict("yksi kaksi", "yksi kaksi kaksi kaksi"), (2, 2))

    def test_missing_words_only(self):
        self.assertEqual(strict("auto on talon takana", "auto takana"), (2, 4))

    def test_swapped_words_are_two_edits(self):
        self.assertEqual(strict("sitten kotiin", "kotiin sitten"), (2, 2))

    def test_word_moved_from_start_to_end_is_two_edits(self):
        self.assertEqual(strict("nyt syödään puuroa aamulla", "syödään puuroa aamulla nyt"), (2, 4))

    def test_a_loop_is_not_capped_at_100_percent(self):
        s = wer.score("no niin", "no niin no niin no niin")
        self.assertEqual((s.edits, s.words), (4, 2))
        self.assertEqual(s.rate, 2.0)
        self.assertEqual(str(s), "200.0% (4/2)")

    def test_no_machine_text_is_100_percent(self):
        s = wer.score("lähdetään ulos", "")
        self.assertEqual((s.edits, s.words, s.rate), (2, 2, 1.0))

    def test_correction_without_words_has_no_rate(self):
        s = wer.score("– ...", "joo", normalised=True)
        self.assertEqual((s.edits, s.words, s.rate), (1, 0, None))
        self.assertEqual(str(s), "- (1/0)")

    def test_same_text_is_zero(self):
        self.assertEqual(strict("Tänään sataa.", "Tänään sataa."), (0, 2))


class WordTests(unittest.TestCase):
    def test_colloquial_words_are_never_changed_to_standard_finnish(self):
        self.assertEqual(strict("mä oon kotona", "minä olen kotona"), (2, 3))
        self.assertEqual(norm("mä oon kotona", "minä olen kotona"), (2, 3))

    def test_case_and_punctuation_count_only_in_strict(self):
        ref, hyp = "Huomenna, Pekka Tulee kotiin.", "huomenna pekka tulee kotona"
        self.assertEqual(strict(ref, hyp), (4, 4))
        self.assertEqual(norm(ref, hyp), (1, 4))

    def test_precomposed_and_combining_umlauts_are_the_same_word(self):
        self.assertEqual(strict("päivä on", "päivä on"), (0, 2))

    def test_parentheses_are_removed_and_their_words_count(self):
        ref = "anna se (istu nyt) tänne"
        self.assertEqual(strict(ref, "anna se istu nyt tänne"), (0, 5))
        self.assertEqual(strict(ref, "anna se tänne"), (2, 5))
        self.assertEqual(strict("anna ( istu ) se", "anna istu se"), (0, 3))

    def test_punctuation_inside_a_word_stays_in_normalised(self):
        # linja-auto is one word; "linja auto" is one wrong word and one extra word
        self.assertEqual(norm("linja-auto tuli", "linja auto tuli"), (2, 2))
        self.assertEqual(norm("EU:n raha", "eu:n raha."), (0, 2))
        self.assertEqual(norm("linja-auto tuli", "linjaauto tuli"), (1, 2))
        self.assertEqual(norm("EU:n raha", "EUn raha"), (1, 2))

    def test_a_dash_alone_is_a_word_only_in_strict(self):
        self.assertEqual(strict("no – mennään", "no mennään"), (1, 3))
        self.assertEqual(norm("no – mennään", "no mennään"), (0, 2))

    def test_digits_and_number_words_differ(self):
        self.assertEqual(norm("kaksi kissaa", "2 kissaa"), (1, 2))

    def test_words_split_on_any_whitespace(self):
        self.assertEqual(wer.words("yksi\tkaksi\n kolme neljä"), ["yksi", "kaksi", "kolme", "neljä"])


class TotalTests(unittest.TestCase):
    def test_total_weighs_by_words_not_by_clip(self):
        # 1 of 1 and 1 of 9: the mean of the clip rates would be 55.6 %
        total = wer.total([wer.Score(1, 1), wer.Score(1, 9)])
        self.assertEqual((total.edits, total.words), (2, 10))
        self.assertEqual(str(total), "20.0% (2/10)")

    def test_format_rounds_to_one_decimal(self):
        self.assertEqual(str(wer.Score(8, 34)), "23.5% (8/34)")


if __name__ == "__main__":
    unittest.main()
