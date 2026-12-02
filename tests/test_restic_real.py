"""A few tests with real restic and a local repository in a temporary folder. Skipped without restic."""

import os
import shutil
import subprocess
import unittest
from unittest import mock

from voice_archive import archive as arch
from voice_archive import backup, importer

from .base import NOW, ArchiveTestCase


@unittest.skipUnless(shutil.which("restic"), "restic not installed")
@unittest.skipIf(os.environ.get("VOICE_ARCHIVE_SKIP_REAL_RESTIC"), "skipped by VOICE_ARCHIVE_SKIP_REAL_RESTIC")
class RealResticTests(ArchiveTestCase):
    def setUp(self):
        super().setUp()
        self.pw = self.tmp / "restic-password"
        self.pw.write_text("synthetic-test-password")
        self.pw.chmod(0o600)
        self.repo = self.tmp / "repo"
        env = mock.patch.dict(os.environ, {"RESTIC_CACHE_DIR": str(self.tmp / "restic-cache")})
        env.start()
        self.addCleanup(env.stop)
        subprocess.run(["restic", "-r", str(self.repo), "init", "-q"], check=True, capture_output=True,
                       env=dict(os.environ, RESTIC_PASSWORD_FILE=str(self.pw)))
        self.make("a.wav", b"abc", mtime=1_700_000_000)
        importer.import_folder(self.archive, self.src, now=NOW)

    def cli(self, command, root=None):
        with mock.patch.object(backup, "default_runner", lambda: backup.subprocess_runner):
            return self.run_cli(command, "--archive", str(root or self.root), "--repo", str(self.repo),
                                "--password-file", str(self.pw))

    def test_snapshot_holds_originals_and_records_but_not_staging_or_lock(self):
        (self.root / ".staging" / "half-copied.tmp").write_bytes(b"partial")
        code, out, _ = self.cli("backup")
        self.assertEqual(code, 0, out)
        listing = subprocess.run(["restic", "-r", str(self.repo), "ls", "latest"], capture_output=True, text=True,
                                 env=dict(os.environ, RESTIC_PASSWORD_FILE=str(self.pw))).stdout
        inside = {line[len(str(self.root)) + 1:] for line in listing.splitlines()
                  if line.startswith(str(self.root) + "/")}
        self.assertTrue(any(p.startswith("originals/sha256/") and p.endswith(".wav") for p in inside))
        self.assertTrue(any(p.startswith("records/") and p.endswith(".json") for p in inside))
        self.assertFalse([p for p in inside if p.startswith((".staging", ".lock"))])

    def test_restore_test_uses_the_newer_of_two_snapshots(self):
        self.assertEqual(self.cli("backup")[0], 0)
        self.make("b.wav", b"hello", mtime=1_700_000_000)
        importer.import_folder(self.archive, self.src, now=NOW)
        self.assertEqual(self.cli("backup")[0], 0)
        code, out, _ = self.cli("restore-test")
        self.assertEqual(code, 0, out)
        self.assertIn("2 Originals match their hash", out)
        self.assertIn("0 Records added, 0 changed, 0 missing", out)

    def test_name_list_is_in_the_snapshot_and_restore_test_compares_it(self):
        name_list = self.root / "name-list.txt"
        name_list.write_text("Aino: fictional child\n", encoding="utf-8")  # fictional entry
        name_list.chmod(0o600)
        self.assertEqual(self.cli("backup")[0], 0)
        code, out, _ = self.cli("restore-test")
        self.assertEqual(code, 0, out)
        self.assertIn("Name list: unchanged since the Snapshot", out)
        self.assertNotIn("Aino", out)
        name_list.write_text("Aino: fictional child, older\n", encoding="utf-8")
        code, out, _ = self.cli("restore-test")
        self.assertEqual(code, 0, out)
        self.assertIn("Name list: changed since the Snapshot (run backup)", out)

    def test_import_works_on_a_restored_archive(self):
        self.assertEqual(self.cli("backup")[0], 0)
        restored = self.tmp / "restored"
        env = dict(os.environ, RESTIC_PASSWORD_FILE=str(self.pw))
        subprocess.run(["restic", "-r", str(self.repo), "restore", f"latest:{self.root}", "--target", str(restored)],
                       check=True, capture_output=True, env=env)
        self.assertFalse((restored / ".staging").exists())
        self.make("b.wav", b"hello", mtime=1_700_000_000)
        code, out, err = self.run_cli("import", str(self.src), "--archive", str(restored))
        self.assertEqual(code, 0, out + err)
        self.assertTrue((restored / ".staging").is_dir())

    def test_restore_test_uses_this_roots_snapshot_not_the_newest_in_the_repository(self):
        # M1 review F2: restic `latest` without --path picked a newer Snapshot of another Archive root.
        other = self.tmp / "test-archive"
        arch.init_archive(other)
        self.assertEqual(self.cli("backup")[0], 0)
        self.assertEqual(self.cli("backup", other)[0], 0)  # newer, empty Archive
        code, out, _ = self.cli("restore-test")
        self.assertEqual(code, 0, out)
        self.assertIn(f"of {self.root} at", out)
        self.assertIn("1 Originals match their hash, 1 Records", out)
        self.assertIn("0 Records added, 0 changed, 0 missing", out)

    def test_restore_test_fails_for_a_root_without_snapshot(self):
        never = self.tmp / "never-backed-up"
        arch.init_archive(never)
        self.assertEqual(self.cli("backup")[0], 0)
        code, out, _ = self.cli("restore-test", never)
        self.assertNotEqual(code, 0)
        self.assertIn(f"no Snapshot of {never}", out)
        self.assertIn("RESTORE TEST FAILED", out)
