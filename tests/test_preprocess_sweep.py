"""scripts/preprocess_sweep.py: fake backend, ffmpeg stubbed. No network, no model."""

from __future__ import annotations

import importlib.util
import os
import subprocess
from pathlib import Path
from unittest import mock

from .base import REPO, ArchiveTestCase

spec = importlib.util.spec_from_file_location("preprocess_sweep", REPO / "scripts" / "preprocess_sweep.py")
sweep = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sweep)


class SweepTests(ArchiveTestCase):
    def test_base_has_no_filter_and_others_end_with_loudnorm(self):
        base = sweep.ffmpeg_args(Path("a.mp3"), Path("o.wav"), "base")
        self.assertNotIn("-af", base)
        self.assertEqual(base[-5:], ["-ar", "16000", "-c:a", "pcm_s16le", "o.wav"][-5:])
        for name in ("loud", "hp", "dn", "hp-dn", "speech"):
            args = sweep.ffmpeg_args(Path("a.mp3"), Path("o.wav"), name)
            self.assertTrue(args[args.index("-af") + 1].endswith(sweep.LOUD))
            self.assertIn("-ac", args)
        self.assertIn("highpass=f=80", sweep.FILTERS["hp"])
        self.assertIn("afftdn", sweep.FILTERS["dn"])

    def test_private_json_is_mode_600(self):
        path = sweep.private_json(self.tmp, "x.json", {"a": "b"})
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        with self.assertRaises(FileExistsError):
            sweep.private_json(self.tmp, "x.json", {})

    def test_unknown_variant_is_refused(self):
        with self.assertRaises(SystemExit):
            sweep.main(["rec-x", "--archive", str(self.root), "--variants", "nope"])
