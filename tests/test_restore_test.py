"""restore-test with a fake runner that plays restic. No test runs restic or touches pCloud."""

import json
import os
from datetime import datetime, timedelta, timezone
import shutil
import stat
import tempfile
from pathlib import Path
from unittest import mock

from voice_archive import backup, importer, restore_test

from .base import NOW, SHA_ABC, SHA_HELLO, ArchiveTestCase

SNAP_ID = "687c0615d95659886e06fa692f6fc6737c2c437b4454a0c30f6acd4d0c4129b5"


def snapshots_json(path, snap_id=SNAP_ID):
    """Shape captured from restic 0.16.4 `snapshots --json latest` (2026-11-03)."""
    return json.dumps([{"time": "2026-11-03T13:38:04.336027468+02:00", "tree": "537c" * 16, "paths": [path],
                        "hostname": "testhost", "username": "tester", "uid": 1000, "gid": 1000,
                        "excludes": [path + "/.staging", path + "/.lock"], "program_version": "restic 0.16.4",
                        "id": snap_id, "short_id": snap_id[:8]}]) + "\n"


class FakeRestic:
    """check / snapshots / restore. restore copies `tree` into the --target folder."""

    def __init__(self, tree, snapshots=None, check=None, restore=None, during_restore=None):
        self.tree = tree
        self.snapshots = snapshots
        self.check = check or backup.RunResult(0, "no errors were found\n", "")
        self.restore = restore or backup.RunResult(0, "Summary: Restored\n", "")
        self.during_restore = during_restore
        self.calls = []
        self.target = None
        self.target_mode = None
        self.target_was_empty = None

    def __call__(self, argv, env):
        self.calls.append(list(argv))
        action = argv[3]
        if action == "check":
            return self.check
        if action == "snapshots":
            return self.snapshots
        if action == "restore":
            self.target = Path(argv[argv.index("--target") + 1])
            self.target_mode = stat.S_IMODE(self.target.stat().st_mode)
            self.target_was_empty = not any(self.target.iterdir())
            if self.tree is not None:
                shutil.copytree(self.tree, self.target, dirs_exist_ok=True, symlinks=True)
            if self.during_restore:
                self.during_restore(self.target)
            return self.restore
        raise AssertionError(f"unexpected restic call {argv}")


class RestoreTestTests(ArchiveTestCase):
    def setUp(self):
        super().setUp()
        self.pw = self.tmp / "config" / "restic-password"
        self.pw.parent.mkdir()
        self.pw.write_text("synthetic-test-password")
        self.pw.chmod(0o600)
        self.tempparent = self.tmp / "t"
        self.tempparent.mkdir()
        patcher = mock.patch.object(tempfile, "tempdir", str(self.tempparent))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.make("a.wav", b"abc", mtime=1_700_000_000)
        self.make("b.wav", b"hello", mtime=1_700_000_000)
        importer.import_folder(self.archive, self.src, now=NOW)
        self.snap = self.tmp / "snap"  # what the Snapshot holds
        shutil.copytree(self.root, self.snap, ignore=shutil.ignore_patterns(".staging", ".lock"))

    def fake(self, **kwargs):
        kwargs.setdefault("snapshots", backup.RunResult(0, snapshots_json(str(self.root)), ""))
        return FakeRestic(self.snap, **kwargs)

    def run_rt(self, runner):
        with mock.patch.object(backup, "default_runner", lambda: runner):
            return self.run_cli("restore-test", "--archive", str(self.root), "--repo", "/srv/test-repo",
                                "--password-file", str(self.pw))

    def log_lines(self):
        path = self.state / "restore-test.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def assert_failed(self, code, out, runner):
        self.assertNotEqual(code, 0)
        self.assertIn("RESTORE TEST FAILED", out)
        self.assertNotIn("restore-test ok", out)
        self.assertEqual(list(self.tempparent.iterdir()), [], "restore folder left behind")
        self.assertEqual(self.log_lines(), [], "a failed restore-test was logged")

    def test_good_restore_logs_what_it_covers(self):
        before = datetime.now(timezone.utc) - timedelta(seconds=1)
        code, out, _ = self.run_rt(self.fake())
        after = datetime.now(timezone.utc) + timedelta(seconds=1)
        self.assertEqual(code, 0, out)
        [line] = self.log_lines()
        at = datetime.fromisoformat(line.pop("at"))
        self.assertTrue(before <= at <= after, at)
        self.assertEqual(line, {
            "root": str(self.tmp / "archive"), "repo": "/srv/test-repo", "snapshot_id": SNAP_ID,
            "snapshot_time": "2026-11-03T13:38:04.336027468+02:00", "name_list": "none",
            "counts": {"originals": 2, "records": 2, "added": 0, "changed": 0, "missing": 0}})
        self.assertNotIn(str(self.tempparent), (self.state / "restore-test.jsonl").read_text())

    def test_log_line_counts_missing_records(self):
        gone = next(p for p in self.root.rglob("rec-*.json") if p.name.startswith("rec-" + SHA_HELLO[:16]))
        gone.unlink()
        code, out, _ = self.run_rt(self.fake())
        self.assertEqual(code, 0, out)
        [line] = self.log_lines()
        self.assertEqual(line["counts"], {"originals": 2, "records": 2, "added": 0, "changed": 0, "missing": 1})

    def test_log_not_written_fails_without_ok(self):
        self.state.mkdir(parents=True, exist_ok=True)
        (self.state / "restore-test.jsonl").mkdir()  # a folder in its place: the append fails
        runner = self.fake()
        code, out, _ = self.run_rt(runner)
        self.assertEqual(code, 1)
        self.assertIn("the restore-test passed, but its log was not written", out)
        self.assertNotIn("restore-test ok", out)
        self.assertNotIn("RESTORE TEST FAILED", out)
        self.assertEqual(list(self.tempparent.iterdir()), [])

    def test_good_restore_runs_exact_commands_and_deletes_folder(self):
        before = self.snapshot(self.root)
        runner = self.fake()
        code, out, _ = self.run_rt(runner)
        self.assertEqual(code, 0, out)
        root = str(self.tmp / "archive")
        self.assertEqual(runner.calls, [
            ["restic", "-r", "/srv/test-repo", "check"],
            ["restic", "-r", "/srv/test-repo", "snapshots", "--json", "--path", root, "latest"],
            ["restic", "-r", "/srv/test-repo", "restore", SNAP_ID + ":" + root, "--target", str(runner.target)],
        ])
        self.assertEqual(runner.target.parent, self.tempparent)
        self.assertEqual(runner.target_mode, 0o700)
        self.assertTrue(runner.target_was_empty)
        self.assertFalse(runner.target.exists())
        self.assertIn("2 Originals match their hash, 2 Records", out)
        self.assertIn("0 Records added, 0 changed, 0 missing", out)
        self.assertIn("restore-test ok", out)
        self.assertEqual(self.snapshot(self.root), before)  # the Archive root is never written

    def test_reports_records_added_and_changed_since_snapshot(self):
        self.make("c.wav", b"world", mtime=1_700_000_000)
        importer.import_folder(self.archive, self.src, now=NOW)
        changed = next(p for p in self.root.rglob("rec-*.json") if p.name.startswith("rec-" + SHA_ABC[:16]))
        changed.write_bytes(changed.read_bytes() + b"\n")
        code, out, _ = self.run_rt(self.fake())
        self.assertEqual(code, 0, out)
        self.assertIn("1 Records added, 1 changed, 0 missing", out)
        self.assertIn(f"changed: rec-{SHA_ABC[:16]}", out)

    def test_records_missing_from_archive_root_give_warning(self):
        gone = next(p for p in self.root.rglob("rec-*.json") if p.name.startswith("rec-" + SHA_HELLO[:16]))
        gone.unlink()
        code, out, _ = self.run_rt(self.fake())
        self.assertIn("0 Records added, 0 changed, 1 missing", out)
        self.assertIn(f"missing: rec-{SHA_HELLO[:16]}", out)
        self.assertIn("warning: Records in the Snapshot are missing", out)

    def test_check_failure_stops_before_restore(self):
        runner = self.fake(check=backup.RunResult(1, "", "Fatal: pack 1234 damaged\n"))
        code, out, _ = self.run_rt(runner)
        self.assert_failed(code, out, runner)
        self.assertIn("pack 1234 damaged", out)
        self.assertEqual(len(runner.calls), 1)

    def test_snapshots_failure_or_bad_output_stops_before_restore(self):
        good = json.loads(snapshots_json(str(self.root)))[0]
        cases = {
            "exit 1": backup.RunResult(1, "", "Fatal: unable to open config file\n"),
            "empty": backup.RunResult(0, "[]\n", 'Ignoring "latest": no snapshot matched\n'),
            "not json": backup.RunResult(0, "snapshot list\n", ""),
            "short id": backup.RunResult(0, json.dumps([dict(good, id="687c0615")]), ""),
            "two paths": backup.RunResult(0, json.dumps([dict(good, paths=[str(self.root), "/etc"])]), ""),
            "relative path": backup.RunResult(0, json.dumps([dict(good, paths=["archive"])]), ""),
        }
        for name, result in cases.items():
            with self.subTest(name):
                runner = self.fake(snapshots=result)
                code, out, _ = self.run_rt(runner)
                self.assert_failed(code, out, runner)
                self.assertNotIn("restore", [call[3] for call in runner.calls])
        self.assertIn("no Snapshot", self.run_rt(self.fake(snapshots=cases["empty"]))[1])

    def test_restore_failure_deletes_partial_folder(self):
        runner = self.fake(restore=backup.RunResult(1, "", "Fatal: There were 2 errors\n"))
        code, out, _ = self.run_rt(runner)
        self.assert_failed(code, out, runner)
        self.assertIn("There were 2 errors", out)

    def test_corrupt_restored_original_fails(self):
        def corrupt(target):
            original = target / "originals" / "sha256" / SHA_ABC[:2] / f"{SHA_ABC}.wav"
            original.write_bytes(b"abd")

        code, out, _ = self.run_rt(self.fake(during_restore=corrupt))
        self.assertIn(f"hash does not match file name: originals/sha256/{SHA_ABC[:2]}/{SHA_ABC}.wav", out)
        self.assert_failed(code, out, None)

    def test_misplaced_or_badly_named_files_fail(self):
        def stray(where):
            def add(target):
                path = target / where
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"abc")
            return add

        for where in (f"originals/sha256/00/{SHA_ABC}.wav",          # right name, wrong folder
                      f"originals/sha256/{SHA_ABC[:2]}/notes.txt",     # not a hash name
                      f"originals/{SHA_ABC}.wav"):                     # outside sha256/
            with self.subTest(where):
                code, out, _ = self.run_rt(self.fake(during_restore=stray(where)))
                self.assertIn("unexpected file in originals", out)
                self.assert_failed(code, out, None)

    def test_symlinked_original_fails(self):
        outside = self.tmp / "outside.wav"
        outside.write_bytes(b"abc")

        def link(target):
            path = target / "originals" / "sha256" / SHA_ABC[:2] / f"{SHA_ABC}.wav"
            path.unlink()
            path.symlink_to(outside)

        code, out, _ = self.run_rt(self.fake(during_restore=link))
        self.assertIn("unexpected file in originals", out)
        self.assert_failed(code, out, None)
        self.assertEqual(outside.read_bytes(), b"abc")

    def test_original_missing_from_snapshot_fails(self):
        (self.snap / "originals" / "sha256" / SHA_HELLO[:2] / f"{SHA_HELLO}.wav").unlink()
        code, out, _ = self.run_rt(self.fake())
        self.assertIn("missing original", out)
        self.assert_failed(code, out, None)

    def test_restored_folder_without_marker_fails(self):
        (self.snap / "archive.json").unlink()
        code, out, _ = self.run_rt(self.fake())
        self.assertIn("not an archive", out)
        self.assert_failed(code, out, None)

    def test_interrupt_during_restore_deletes_folder(self):
        def interrupt(target):
            raise KeyboardInterrupt

        code, out, _ = self.run_rt(self.fake(during_restore=interrupt))
        self.assertEqual(code, 130)
        self.assert_failed(code, out, None)

    def test_read_only_restored_folders_are_deleted(self):
        def lock_down(target):
            for folder in sorted((p for p in target.rglob("*") if p.is_dir()), reverse=True):
                folder.chmod(0o500)

        code, out, _ = self.run_rt(self.fake(during_restore=lock_down))
        self.assertEqual(code, 0, out)
        self.assertEqual(list(self.tempparent.iterdir()), [])

    def test_cleanup_does_not_follow_symlinked_folder(self):
        outside = self.tmp / "outside-dir"
        outside.mkdir()
        (outside / "keep.txt").write_text("keep")
        outside.chmod(0o500)
        self.addCleanup(outside.chmod, 0o700)

        def link(target):
            (target / "records" / "elsewhere").symlink_to(outside, target_is_directory=True)

        self.run_rt(self.fake(during_restore=link))
        self.assertEqual(list(self.tempparent.iterdir()), [])
        self.assertEqual(stat.S_IMODE(outside.stat().st_mode), 0o500)
        self.assertEqual((outside / "keep.txt").read_text(), "keep")

    def test_cleanup_failure_is_loud_and_fails(self):
        with mock.patch.object(restore_test.shutil, "rmtree", side_effect=OSError("device busy")):
            runner = self.fake()
            code, out, _ = self.run_rt(runner)
        self.assertNotEqual(code, 0)
        self.assertIn("RESTORE TEST FAILED", out)
        self.assertIn(f"Delete it by hand: {runner.target}", out)
        self.assertIn("private audio", out)
        self.assertEqual(self.log_lines(), [], "a restore-test that left its folder was logged")
        shutil.rmtree(runner.target)

    def test_restore_folder_in_sync_folder_or_archive_root_is_refused(self):
        for parent in (self.tmp / "OneDrive - Home" / "t", self.root / "t"):
            with self.subTest(parent=parent):
                parent.mkdir(parents=True)
                runner = self.fake()
                with mock.patch.object(tempfile, "tempdir", str(parent)):
                    code, out, _ = self.run_rt(runner)
                self.assert_failed(code, out, runner)
                self.assertNotIn("restore", [call[3] for call in runner.calls])
                self.assertEqual(list(parent.iterdir()), [])
                shutil.rmtree(parent)

    def test_restore_folder_with_open_mode_is_refused(self):
        real_mkdtemp = tempfile.mkdtemp

        def open_mkdtemp(**kwargs):
            folder = real_mkdtemp(**kwargs)
            os.chmod(folder, 0o755)
            return folder

        runner = self.fake()
        with mock.patch.object(restore_test.tempfile, "mkdtemp", open_mkdtemp):
            code, out, _ = self.run_rt(runner)
        self.assert_failed(code, out, runner)
        self.assertIn("not 700", out)
        self.assertNotIn("restore", [call[3] for call in runner.calls])

    def test_snapshot_of_other_path_fails_before_restore(self):
        # M1 review F2: restic's repository-wide `latest` was another Archive's Snapshot, and the test passed.
        runner = self.fake(snapshots=backup.RunResult(0, snapshots_json("/home/old-pc/archive"), ""))
        code, out, _ = self.run_rt(runner)
        self.assert_failed(code, out, runner)
        self.assertIn("/home/old-pc/archive", out)
        self.assertNotIn("restore", [call[3] for call in runner.calls])

    def test_no_snapshot_of_this_root_names_the_root(self):
        runner = self.fake(snapshots=backup.RunResult(0, "[]\n", 'Ignoring "latest": no snapshot matched\n'))
        code, out, _ = self.run_rt(runner)
        self.assert_failed(code, out, runner)
        self.assertIn(f"no Snapshot of {self.tmp / 'archive'}", out)

    def test_bad_password_file_stops_before_restic(self):
        self.pw.chmod(0o644)
        runner = self.fake()
        code, out, _ = self.run_rt(runner)
        self.assert_failed(code, out, runner)
        self.assertEqual(runner.calls, [])

    def test_password_file_inside_archive_root_stops_before_restic(self):
        inside = self.tmp / "archive" / "pw"
        inside.write_text("synthetic-test-password")
        inside.chmod(0o600)
        self.pw = inside
        runner = self.fake()
        code, out, _ = self.run_rt(runner)
        self.assert_failed(code, out, runner)
        self.assertEqual(runner.calls, [])

    def test_os_error_while_checking_hashes_prints_failure_and_deletes_folder(self):
        with mock.patch.object(restore_test.store, "hash_file", side_effect=OSError("input/output error")):
            code, out, _ = self.run_rt(self.fake())
        self.assert_failed(code, out, None)
        self.assertIn("input/output error", out)
