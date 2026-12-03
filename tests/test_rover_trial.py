"""scripts/rover_trial.py: fictional text, expected outputs worked out by hand."""

from __future__ import annotations

import importlib.util
import json
import os
import stat
from datetime import datetime
from pathlib import Path
from unittest import mock

from voice_archive import backup_log, importer, records

from .base import EET, REPO, ArchiveTestCase

spec = importlib.util.spec_from_file_location("rover_trial", REPO / "scripts" / "rover_trial.py")
trial = importlib.util.module_from_spec(spec)
spec.loader.exec_module(trial)


class VoteTests(ArchiveTestCase):
    def check(self, pivot, second, third, expected):
        self.assertEqual(trial.vote(pivot, second, third), expected)

    def test_substitution_outvoted(self):
        self.check("kissa istuu matolla", "koira istuu matolla", "koira istuu matolla", "koira istuu matolla")

    def test_pivot_word_deleted_by_both(self):
        self.check("kissa nyt istuu", "kissa istuu", "kissa istuu", "kissa istuu")

    def test_pivot_word_deleted_by_one_and_replaced_by_one(self):
        self.check("kissa nyt istuu", "kissa istuu", "kissa taas istuu", "kissa nyt istuu")

    def test_insertion_by_both_is_kept(self):
        self.check("kissa istuu", "kissa nyt istuu", "kissa nyt istuu", "kissa nyt istuu")
        self.check("istuu", "kissa istuu nyt", "kissa istuu nyt", "kissa istuu nyt")

    def test_insertion_by_one_is_dropped(self):
        self.check("kissa istuu", "kissa nyt istuu", "kissa istuu", "kissa istuu")

    def test_longer_insertions_keep_the_common_words(self):
        self.check("kissa istuu", "kissa ihan nyt istuu", "kissa nyt taas istuu", "kissa nyt istuu")

    def test_three_way_tie_pivot_wins(self):
        self.check("kissa istuu", "koira istuu", "kana istuu", "kissa istuu")

    def test_one_empty_text(self):
        self.check("kissa istuu", "", "kissa juoksee", "kissa istuu")
        self.check("kissa nyt istuu", "", "kissa istuu", "kissa istuu")
        self.check("", "kissa", "kissa", "kissa")

    def test_case_and_punctuation(self):
        # "-" has no key and is dropped. Word 1: both others say koira, the first of them gives the form.
        self.check("Kissa istuu, - matolla.", "KOIRA istuu matolla", "koira Istuu matolla!",
                   "KOIRA istuu, matolla.")

    def test_backtrace_order(self):
        self.assertEqual(trial.align(["a", "b"], ["c"]), ([None, 0], [[], [], []]))


class MainTests(ArchiveTestCase):
    def setUp(self):
        super().setUp()
        self.make("t.mp3", b"fake audio")
        importer.import_folder(self.archive, self.src, now=datetime(2026, 11, 20, 12, 0, 0, tzinfo=EET))
        [path] = records.record_files(self.archive)
        record = json.loads(path.read_text(encoding="utf-8"))
        self.rec_id = record["id"]
        record["processing"] = {"transcription": "done", "items": "pending"}
        record["transcriptions"] = [{"id": "tr-1", "created_at": "2026-11-20T12:00:00+02:00", "engine": "dummy",
                                     "engine_version": "0", "model": "m", "model_sha256": "0" * 64, "device": "cpu",
                                     "compute_type": "none", "settings": {}, "elapsed_seconds": 1.0,
                                     "audio_sha256": record["audio"]["sha256"], "text": "Kissa.", "segments": []}]
        record["corrections"] = [{"id": "co-1", "created_at": "2026-11-21T12:00:00+02:00", "based_on": "tr-1",
                                  "text": "Koira istuu matolla.", "note": ""}]
        path.write_text(json.dumps(record), encoding="utf-8")
        self.state = Path(self.src).parent / "state"
        patcher = mock.patch.object(backup_log, "state_root", return_value=self.state)
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_trial(self, texts, base):
        files = []
        for n, data in enumerate(texts):
            files.append(Path(self.src).parent / f"f{n}.json")
            files[-1].write_text(json.dumps(data), encoding="utf-8")
        lines = []
        code = trial.main(["--arm-files", ",".join(map(str, files)), "--archive", str(self.archive.root)],
                          out=lines.append, base=base)
        return code, "\n".join(lines)

    def test_scores_writes_private_file_and_prints_no_text(self):
        # Pivot: one wrong word (1 normalised, 1 strict). Voted "koira istuu matolla.": strict 1 (capital K).
        texts = [{self.rec_id: t} for t in ("kissa istuu matolla.", "koira istuu matolla", "koira istuu matolla")]
        code, output = self.run_trial(texts, base=(1, 1, 3))
        self.assertEqual(code, 0)
        self.assertIn("TOTAL voted     normalised 0/3; strict 1/3", output)
        self.assertIn("TOTAL identity  normalised 1/3; strict 1/3", output)
        self.assertIn("PASS", output)
        for word in ("kissa", "koira", "istuu", "matolla"):
            self.assertNotIn(word, output.lower())
        [voted] = self.state.glob("summary-trials/rover-*/voted.json")
        self.assertEqual(json.loads(voted.read_text(encoding="utf-8")), {self.rec_id: "koira istuu matolla."})
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE(voted.stat().st_mode), 0o600)

    def test_wrong_pivot_total_gives_no_verdict(self):
        code, output = self.run_trial([{self.rec_id: "koira istuu matolla"}] * 3, base=(150, 162, 498))
        self.assertIn("NO VERDICT", output)
        self.assertNotIn("PASS", output)

    def test_different_ids_stop(self):
        code, output = self.run_trial([{self.rec_id: "a"}, {self.rec_id: "a"}, {"rec-x": "a"}], base=(1, 1, 3))
        self.assertEqual(code, 1)
        self.assertIn("rec-x", output)
        self.assertFalse(self.state.exists())
