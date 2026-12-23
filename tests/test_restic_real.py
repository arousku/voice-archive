"""A few tests with real restic and a local repository in a temporary folder. Skipped without restic."""

import contextlib
import io
import json
import os
import shutil
import subprocess
import unittest
from datetime import datetime
from unittest import mock

from scripts import pilot_counts
from voice_archive import archive as arch
from voice_archive import asr, backup, importer, local, records, transcribe

from .base import NOW, SHA_ABC, SHA_HELLO, SHA_WORLD, ArchiveTestCase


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
        for key in backup.DROPPED_ENV:
            os.environ.pop(key, None)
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

    def test_local_record_is_backed_up_but_separate_state_is_outside_the_snapshot(self):
        [path] = records.record_files(self.archive)
        local.set_local(self.archive, [path.stem])
        self.state.mkdir(exist_ok=True)
        (self.state / "privatemode.key").write_text("fictional-key-marker")
        (self.state / "cloud-sends.jsonl").write_text("{}\n")
        code, out, err = self.cli("backup")
        self.assertEqual(code, 0, out + err)
        env = dict(os.environ, RESTIC_PASSWORD_FILE=str(self.pw))
        repo = ["restic", "-r", str(self.repo)]
        listing = subprocess.run(repo + ["ls", "latest"], check=True, capture_output=True, text=True, env=env)
        self.assertNotIn("privatemode.key", listing.stdout)
        self.assertNotIn("cloud-sends.jsonl", listing.stdout)
        self.assertIn("/originals/sha256/", listing.stdout)
        snapshot = subprocess.run(repo + ["dump", "latest", str(path)], check=True, capture_output=True, env=env)
        self.assertIs(json.loads(snapshot.stdout)["processing"]["items_local"], True)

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

    def test_pilot_recovery_before_first_write_and_missing_original(self):
        # A fresh restore has no lock. Exercise real Sidecars and history, then
        # move one fictional Original out of the copy to check the failure path.
        self.make("b.wav", b"hello")
        self.make("c.wav", b"world")
        importer.import_folder(self.archive, self.src, now=datetime.fromisoformat("2026-12-07T10:00:00+02:00"))
        for folder, sha in (("labels", SHA_ABC), ("labels/round-1", SHA_HELLO)):
            sample = self.root / folder / "sample.jsonl"
            sample.parent.mkdir(parents=True)
            sample.write_text(json.dumps({"id": "rec-" + sha[:16]}) + "\n")
        backend = asr.DummyBackend(script={SHA_WORLD: []})
        with mock.patch.object(transcribe, "_now", return_value="2026-12-07T10:01:00+02:00"):
            [outcome] = transcribe.transcribe_records(self.archive, backend, ["rec-" + SHA_WORLD[:16]], False,
                                                       notice=lambda _: None)
        self.assertEqual(outcome.status, "done")
        source = self.snapshot(self.root)
        self.assertEqual(self.cli("backup")[0], 0)
        restored = self.tmp / "fresh restore"
        subprocess.run(["restic", "-r", str(self.repo), "restore", f"latest:{self.root}", "--target", str(restored)],
                       check=True, capture_output=True, env=backup.restic_env(self.pw))
        before = self.snapshot(restored)
        self.assertNotIn(".lock", before)
        code, out, _ = self.run_cli("verify", "--archive", str(restored))
        self.assertEqual(code, 0, out)
        self.assertIn("checked 3 record(s), 0 problem(s)", out)
        screen = io.StringIO()
        with mock.patch.dict(os.environ, VOICE_ARCHIVE_ROOT=str(restored), RESTIC_REPOSITORY=str(self.repo)), \
                mock.patch.object(pilot_counts, "datetime", wraps=datetime) as clock, contextlib.redirect_stdout(screen):
            clock.now.return_value = datetime.fromisoformat("2027-01-05T12:00:00+02:00")
            self.assertEqual(pilot_counts.main([]), 0)
        self.assertIn("2026-12-06\t1\t0\t0\t", screen.getvalue())
        self.assertIn("Backup logged: unknown (no matching entry)", screen.getvalue())
        self.assertEqual(self.snapshot(restored), before)
        [original] = (restored / "originals").rglob(SHA_WORLD + ".*")
        original.rename(self.tmp / "withheld-test-file")
        code, out, _ = self.run_cli("verify", "--archive", str(restored))
        self.assertEqual(code, 1, out)
        self.assertIn("missing original", out)
        self.assertEqual(self.snapshot(self.root), source)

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
