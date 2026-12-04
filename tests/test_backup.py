"""backup command with a fake runner. No test runs restic or rclone or touches pCloud."""

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from voice_archive import archive as arch
from voice_archive import backup, backup_log, importer

from .base import NOW, ArchiveTestCase

# Captured from restic 0.16.4 (`backup --json`) on synthetic data, 2026-11-03. Not built by the code.
SUMMARY = ('{"message_type":"summary","files_new":1,"files_changed":0,"files_unmodified":0,"dirs_new":8,'
           '"dirs_changed":0,"dirs_unmodified":0,"data_blobs":1,"tree_blobs":9,"data_added":3441,'
           '"total_files_processed":1,"total_bytes_processed":10,"total_duration":0.247992944,'
           '"snapshot_id":"39134e124ff8c9923929f8130061444a3e815945cf4f8bc4b47bebc560540a9c"}')
SNAPSHOT = "39134e124ff8c9923929f8130061444a3e815945cf4f8bc4b47bebc560540a9c"
STATUS = '{"message_type":"status","percent_done":1,"total_files":1,"files_done":1,"total_bytes":10,"bytes_done":10}'
# Captured stderr of an exit-3 run (one unreadable file), path shortened.
EXIT3_ERR = ('{"message_type":"error","error":{"Op":"open","Path":"/a/originals/b.txt","Err":13},'
             '"during":"archival","item":"/a/originals/b.txt"}\nWarning: at least one source file could not be read\n')
RESTIC_VERSION = "restic 0.16.4 compiled with go1.22.2 on linux/amd64\n"
RCLONE_VERSION = "rclone v1.60.1-DEV\n- os/version: ubuntu 24.04\n"


class FakeRunner:
    """Answers `restic version`, `rclone version` and `restic … backup` with canned results."""

    def __init__(self, backup_result, versions=None):
        self.backup_result = backup_result
        self.versions = versions or {"restic": backup.RunResult(0, RESTIC_VERSION, ""),
                                     "rclone": backup.RunResult(0, RCLONE_VERSION, "")}
        self.calls = []

    def __call__(self, argv, env):
        self.calls.append((list(argv), dict(env)))
        if argv[1:] == ["version"]:
            return self.versions[argv[0]]
        if isinstance(self.backup_result, BaseException):
            raise self.backup_result
        return self.backup_result

    def backup_calls(self):
        return [call for call in self.calls if "backup" in call[0]]


class BackupTests(ArchiveTestCase):
    def setUp(self):
        super().setUp()
        self.pw = self.tmp / "config" / "restic-password"
        self.pw.parent.mkdir()
        self.pw.write_text("synthetic-test-password")
        self.pw.chmod(0o600)

    def run_backup_cli(self, runner, *extra):
        with mock.patch.object(backup, "default_runner", lambda: runner):
            return self.run_cli("backup", "--archive", str(self.root), "--repo", "/srv/test-repo",
                                "--password-file", str(self.pw), *extra)

    def log_lines(self):
        path = self.state / "backup.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def assert_not_protected(self, code, out, runner_calls=None):
        self.assertNotEqual(code, 0)
        self.assertIn("NOT REMOTELY PROTECTED", out)
        self.assertEqual(self.log_lines(), [])
        if runner_calls is not None:
            self.assertEqual(runner_calls, [])

    def test_good_backup_runs_exact_restic_command_and_logs_snapshot(self):
        runner = FakeRunner(backup.RunResult(0, STATUS + "\n" + SUMMARY + "\n", ""))
        code, out, _ = self.run_backup_cli(runner)
        self.assertEqual(code, 0, out)
        [(argv, _env)] = runner.backup_calls()
        root = str(self.tmp / "archive")
        self.assertEqual(argv, ["restic", "-r", "/srv/test-repo", "backup", "--json",
                                "--exclude", root + "/.staging", "--exclude", root + "/.lock", root])
        self.assertIn("Last restore-test: none logged", out)
        [entry] = self.log_lines()
        self.assertEqual(entry["snapshot_id"], SNAPSHOT)
        self.assertEqual(entry["versions"], {"restic": "0.16.4", "rclone": "v1.60.1-DEV"})
        self.assertEqual((entry["root"], entry["repo"]), (root, "/srv/test-repo"))
        self.assertIn(SNAPSHOT, out)
        self.assertIn("Last good backup: 20", out)
        self.assertIn("0 Records imported since", out)
        self.assertNotIn("NOT REMOTELY PROTECTED", out)

    def test_password_only_through_password_file(self):
        runner = FakeRunner(backup.RunResult(0, SUMMARY + "\n", ""))
        leaked = {"RESTIC_PASSWORD": "leak", "RESTIC_PASSWORD_COMMAND": "echo leak",
                  "RESTIC_REPOSITORY": "/elsewhere", "RESTIC_REPOSITORY_FILE": "/elsewhere-file",
                  "PATH": "/usr/bin:/bin", "HOME": "/home/someone"}
        with mock.patch.dict(os.environ, leaked):
            code, out, _ = self.run_backup_cli(runner)
        self.assertEqual(code, 0, out)
        self.assertTrue(runner.calls)
        for _argv, env in runner.calls:
            for name in ("RESTIC_PASSWORD", "RESTIC_PASSWORD_COMMAND", "RESTIC_REPOSITORY", "RESTIC_REPOSITORY_FILE"):
                self.assertNotIn(name, env)
            self.assertEqual(env["RESTIC_PASSWORD_FILE"], str(self.pw))
            self.assertEqual(env["PATH"], "/usr/bin:/bin")  # rclone needs these to find rclone.conf
            self.assertEqual(env["HOME"], "/home/someone")

    def test_default_repo_is_pcloud_remote(self):
        runner = FakeRunner(backup.RunResult(0, SUMMARY + "\n", ""))
        env = {k: v for k, v in os.environ.items() if k != "RESTIC_REPOSITORY"}
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(backup, "default_runner", lambda: runner):
            code, out, _ = self.run_cli("backup", "--archive", str(self.root), "--password-file", str(self.pw))
        self.assertEqual(code, 0, out)
        self.assertEqual(runner.backup_calls()[0][0][:3], ["restic", "-r", "rclone:pcloud:voice-archive-restic"])

    def test_exit_3_with_snapshot_is_a_failure(self):
        runner = FakeRunner(backup.RunResult(3, SUMMARY + "\n", EXIT3_ERR))
        code, out, _ = self.run_backup_cli(runner)
        self.assert_not_protected(code, out)
        self.assertIn("restic exit 3", out)
        self.assertIn("at least one source file could not be read", out)

    def test_exit_1_is_a_failure(self):
        runner = FakeRunner(backup.RunResult(1, "", "Fatal: unable to open config file\n"))
        code, out, _ = self.run_backup_cli(runner)
        self.assert_not_protected(code, out)
        self.assertIn("unable to open config file", out)

    def test_exit_0_without_summary_is_a_failure(self):
        for stdout in ("", STATUS + "\n", '{"message_type":"summary","snapshot_id":""}\n', "not json\n"):
            with self.subTest(stdout=stdout):
                runner = FakeRunner(backup.RunResult(0, stdout, ""))
                code, out, _ = self.run_backup_cli(runner)
                self.assert_not_protected(code, out)

    def test_restic_not_installed(self):
        result = backup.subprocess_runner(["/nonexistent/voice-archive-test/restic", "version"], {})
        self.assertEqual(result.returncode, 127)
        runner = FakeRunner(result)
        code, out, _ = self.run_backup_cli(runner)
        self.assert_not_protected(code, out)
        self.assertIn("restic not found", out)

    def test_interrupt_is_a_failure(self):
        runner = FakeRunner(KeyboardInterrupt())
        code, out, _ = self.run_backup_cli(runner)
        self.assert_not_protected(code, out)

    def test_lock_held_stops_before_restic(self):
        runner = FakeRunner(backup.RunResult(0, SUMMARY + "\n", ""))
        with arch.writer_lock(self.archive):
            code, out, _ = self.run_backup_cli(runner)
        self.assert_not_protected(code, out, runner.calls)
        self.assertIn("write lock", out)

    def test_sync_folder_root_stops_before_restic(self):
        runner = FakeRunner(backup.RunResult(0, SUMMARY + "\n", ""))
        with mock.patch.object(backup, "default_runner", lambda: runner):
            code, out, _ = self.run_cli("backup", "--archive", str(self.tmp / "pCloudDrive" / "archive"),
                                        "--repo", "/srv/test-repo", "--password-file", str(self.pw))
        self.assert_not_protected(code, out, runner.calls)
        self.assertIn("sync folder", out)

    def test_missing_archive_root_argument(self):
        runner = FakeRunner(backup.RunResult(0, SUMMARY + "\n", ""))
        env = {k: v for k, v in os.environ.items() if k != "VOICE_ARCHIVE_ROOT"}
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(backup, "default_runner", lambda: runner):
            code, out, _ = self.run_cli("backup", "--repo", "/srv/test-repo", "--password-file", str(self.pw))
        self.assert_not_protected(code, out, runner.calls)

    def test_password_file_readable_by_others_stops_before_restic(self):
        for mode in (0o644, 0o640, 0o604):
            with self.subTest(mode=oct(mode)):
                self.pw.chmod(mode)
                runner = FakeRunner(backup.RunResult(0, SUMMARY + "\n", ""))
                code, out, _ = self.run_backup_cli(runner)
                self.assert_not_protected(code, out, runner.calls)
                self.assertIn("chmod 600", out)

    def test_password_file_missing_or_folder_stops_before_restic(self):
        for path in (self.tmp / "no-such-file", self.tmp):
            with self.subTest(path=path):
                runner = FakeRunner(backup.RunResult(0, SUMMARY + "\n", ""))
                with mock.patch.object(backup, "default_runner", lambda: runner):
                    code, out, _ = self.run_cli("backup", "--archive", str(self.root), "--repo", "/srv/test-repo",
                                                "--password-file", str(path))
                self.assert_not_protected(code, out, runner.calls)

    def test_password_file_in_forbidden_place_stops_before_restic(self):
        (self.tmp / "OneDrive").mkdir()
        (self.tmp / "gitrepo" / ".git").mkdir(parents=True)
        places = {"archive root": self.root / "pw", "sync folder": self.tmp / "OneDrive" / "pw",
                  "git repository": self.tmp / "gitrepo" / "pw"}
        for name, place in places.items():
            with self.subTest(place=name):
                place.write_text("synthetic-test-password")
                place.chmod(0o600)
                runner = FakeRunner(backup.RunResult(0, SUMMARY + "\n", ""))
                with mock.patch.object(backup, "default_runner", lambda: runner):
                    code, out, _ = self.run_cli("backup", "--archive", str(self.root), "--repo", "/srv/test-repo",
                                                "--password-file", str(place))
                self.assert_not_protected(code, out, runner.calls)

    def test_symlink_into_archive_root_is_refused(self):
        target = self.root / "pw"
        target.write_text("synthetic-test-password")
        target.chmod(0o600)
        link = self.tmp / "config" / "link"
        link.symlink_to(target)
        with self.assertRaises(backup.BackupFailed):
            backup.check_password_file(link, self.root)

    def test_password_file_mode_400_is_accepted(self):
        self.pw.chmod(0o400)
        runner = FakeRunner(backup.RunResult(0, SUMMARY + "\n", ""))
        code, out, _ = self.run_backup_cli(runner)
        self.assertEqual(code, 0, out)

    def test_log_write_failure_reports_snapshot_and_fails(self):
        self.state.parent.mkdir(parents=True, exist_ok=True)
        self.state.write_text("a file where the State root folder should be")
        runner = FakeRunner(backup.RunResult(0, SUMMARY + "\n", ""))
        code, out, _ = self.run_backup_cli(runner)
        self.assertNotEqual(code, 0)
        self.assertIn(SNAPSHOT, out)
        self.assertIn("backup log was not written", out)

    def test_bad_version_output_gives_unknown_but_backup_is_good(self):
        versions = {"restic": backup.RunResult(1, "", "boom"), "rclone": backup.RunResult(0, "something else 1.0\n", "")}
        runner = FakeRunner(backup.RunResult(0, SUMMARY + "\n", ""), versions)
        code, out, _ = self.run_backup_cli(runner)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.log_lines()[0]["versions"], {"restic": "unknown", "rclone": "unknown"})

    def test_log_time_is_before_restic_runs(self):
        start = datetime(2026, 3, 5, 10, 0, tzinfo=timezone.utc)
        clock_reads = []

        def now():
            clock_reads.append(len(runner.backup_calls()))
            return start

        runner = FakeRunner(backup.RunResult(0, SUMMARY + "\n", ""))
        backup.run_backup(self.root, "/srv/test-repo", self.pw, runner, now=now)
        self.assertEqual(clock_reads, [0])
        self.assertEqual(backup_log.last_good_backup(self.archive.root, "/srv/test-repo"), start)

    def test_lock_is_held_while_restic_runs(self):
        seen = []

        def runner(argv, env):
            if "backup" in argv:
                try:
                    with arch.writer_lock(self.archive):
                        seen.append("lock was free")
                except arch.ArchiveError:
                    seen.append("lock held")
                return backup.RunResult(0, SUMMARY + "\n", "")
            return backup.RunResult(1, "", "")

        backup.run_backup(self.root, "/srv/test-repo", self.pw, runner)
        self.assertEqual(seen, ["lock held"])

    def test_records_imported_after_backup_are_counted(self):
        self.make("a.wav", b"abc", mtime=1_700_000_000)
        importer.import_folder(self.archive, self.src, now=NOW)
        backup.run_backup(self.root, "/srv/test-repo", self.pw, FakeRunner(backup.RunResult(0, SUMMARY + "\n", "")),
                          now=lambda: datetime(2026, 3, 6, tzinfo=timezone.utc))
        self.make("b.wav", b"hello", mtime=1_700_000_000)
        importer.import_folder(self.archive, self.src, now=datetime(2026, 3, 7, tzinfo=timezone.utc))
        self.assertTrue(backup_log.status_line(self.archive, "/srv/test-repo").endswith("; 1 Records imported since"))

    def test_backup_of_other_archive_or_repo_does_not_protect_this_one(self):
        # M1 review F1 demo: a backup of a test Archive made `list` of the real one show "0 Records imported since".
        self.make("a.wav", b"abc", mtime=1_700_000_000)
        importer.import_folder(self.archive, self.src, now=NOW)
        other = self.tmp / "test-archive"
        arch.init_archive(other)
        runner = FakeRunner(backup.RunResult(0, SUMMARY + "\n", ""))
        with mock.patch.dict(os.environ, {"RESTIC_REPOSITORY": "/srv/test-repo"}), \
                mock.patch.object(backup, "default_runner", lambda: runner):
            code, out, _ = self.run_cli("backup", "--archive", str(other), "--password-file", str(self.pw))
            self.assertEqual(code, 0, out)
            _, out, _ = self.run_cli("list", "--archive", str(self.root))
            self.assertIn("Last good backup: No backup known; 1 Records not remotely protected", out)
            _, out, _ = self.run_cli("list", "--archive", str(other))
            self.assertIn("; 0 Records imported since", out)
            # The real Archive backed up to a repository that is not the configured one: still unknown.
            code, out, _ = self.run_backup_cli(runner, "--repo", "/tmp/scratch-repo")
            self.assertEqual(code, 0, out)
            self.assertIn("Last good backup: 20", out)  # backup reports the repository it just used
            _, out, _ = self.run_cli("list", "--archive", str(self.root))
            self.assertIn("Last good backup: No backup known", out)

    def test_backup_changes_nothing_in_archive(self):
        self.make("a.wav", b"abc", mtime=1_700_000_000)
        importer.import_folder(self.archive, self.src, now=NOW)
        before = self.snapshot(self.root)
        for result in (backup.RunResult(0, SUMMARY + "\n", ""), backup.RunResult(3, SUMMARY + "\n", EXIT3_ERR)):
            self.run_backup_cli(FakeRunner(result))
        after = self.snapshot(self.root)
        before.pop(".lock", None)
        after.pop(".lock", None)
        self.assertEqual(before, after)

    def test_unreadable_lock_file_prints_banner_not_traceback(self):
        (self.root / ".lock").unlink(missing_ok=True)
        (self.root / ".lock").mkdir()  # a folder where the lock file should be: open() raises OSError
        runner = FakeRunner(backup.RunResult(0, SUMMARY + "\n", ""))
        code, out, _ = self.run_backup_cli(runner)
        self.assert_not_protected(code, out, runner.calls)
