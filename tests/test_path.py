"""`path` prints where the Original is. Synthetic data only."""

from __future__ import annotations

from pathlib import Path

from .test_transcribe import HELLO, WORLD, TranscribeBase


class PathTests(TranscribeBase):
    def test_prints_the_path_of_each_original_and_changes_nothing(self):
        before = self.snapshot(self.archive.root)
        code, out, err = self.run_cli("path", "--archive", str(self.archive.root), HELLO, WORLD)
        self.assertEqual((code, err), (0, ""))
        found = dict(line.split("  ", 1) for line in out.splitlines())
        self.assertEqual(set(found), {HELLO, WORLD})
        self.assertEqual(Path(found[HELLO]).read_bytes(), b"hello")  # the files were made with these bytes
        self.assertEqual(Path(found[WORLD]).read_bytes(), b"world")
        self.assertTrue(all(Path(p).is_absolute() for p in found.values()))
        self.assertEqual(self.snapshot(self.archive.root), before)

    def test_unknown_id_is_an_error_but_known_ids_still_print(self):
        code, out, err = self.run_cli("path", "--archive", str(self.archive.root), "nope", HELLO)
        self.assertEqual(code, 2)
        self.assertIn("nope  no such Record", err)
        self.assertIn(HELLO, out)

    def test_an_id_with_glob_characters_matches_no_record(self):
        """F4: the id was a glob pattern, so `rec-*` found the first Record."""
        for bad in ("rec-*", "rec-?*", "*", HELLO[:-1] + "?", HELLO[:-3] + "[0-9a-f]" + HELLO[-2:]):
            with self.subTest(bad=bad):
                code, out, err = self.run_cli("path", "--archive", str(self.archive.root), bad)
                self.assertEqual((code, out), (2, ""))
                self.assertIn("no such Record", err)

    def test_a_damaged_sidecar_is_an_error_line_not_a_traceback(self):
        """F6: RecordError reached the top of main."""
        from voice_archive import records
        records.find_record_path(self.archive, HELLO).write_text("{not json", encoding="utf-8")
        for command in (("path", HELLO), ("migrate",), ("migrate", "--dry-run")):
            with self.subTest(command=command):
                code, out, err = self.run_cli(command[0], "--archive", str(self.archive.root), *command[1:])
                self.assertEqual(code, 2)
                self.assertTrue(err.startswith("error: "), err)
