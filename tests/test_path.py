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
