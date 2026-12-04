import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from voice_archive import backup_log, importer

from .base import EET, NOW, ArchiveTestCase

VERSIONS = {"restic": "0.16.4", "rclone": "v1.60.1"}
REPO = "rclone:pcloud:voice-archive-restic"


class BackupLogTests(ArchiveTestCase):
    def record(self, snapshot_id, at, root=None, repo=REPO):
        backup_log.record_good_backup(snapshot_id, at, VERSIONS, root or self.archive.root, repo)

    def import_one(self, name="a.wav", data=b"abc", now=NOW):
        self.make(name, data, mtime=1_700_000_000)
        importer.import_folder(self.archive, self.src, now=now)

    def test_no_log_means_no_backup_known(self):
        self.import_one()
        line = backup_log.status_line(self.archive, REPO)
        self.assertEqual(line, "Last good backup: No backup known; 1 Records not remotely protected")

    def test_counts_records_imported_after_last_backup(self):
        self.import_one("a.wav", b"abc", now=NOW)
        self.record("deadbeef", NOW + timedelta(hours=1))
        self.import_one("b.wav", b"hello", now=NOW + timedelta(days=1))
        self.import_one("c.wav", b"world", now=NOW + timedelta(days=2))
        line = backup_log.status_line(self.archive, REPO)
        self.assertEqual(line, "Last good backup: 2026-03-05T13:00:00+02:00; 2 Records imported since")

    def test_newest_backup_wins_across_time_zones(self):
        utc = timezone.utc
        self.record("new", datetime(2026, 3, 6, 10, 0, tzinfo=utc))  # 12:00 EET
        self.record("old", datetime(2026, 3, 6, 11, 0, tzinfo=EET))  # 09:00 UTC
        self.assertEqual(backup_log.last_good_backup(self.archive.root, REPO), datetime(2026, 3, 6, 10, 0, tzinfo=utc))

    def test_damaged_log_lines_are_skipped_and_lost_log_is_unknown(self):
        self.record("ok", NOW)
        mine = {"root": str(self.archive.root), "repo": REPO}  # damaged in other ways, but for this Archive
        bad = [dict(mine, at="nonsense", snapshot_id="x"), dict(mine, at="2026-03-09T00:00:00", snapshot_id="naive"),
               dict(mine, at="2026-03-09T00:00:00+02:00", snapshot_id="")]
        with open(backup_log.log_path(), "a", encoding="utf-8") as handle:
            handle.write("not json\n" + "".join(json.dumps(entry) + "\n" for entry in bad))
        self.assertEqual(backup_log.last_good_backup(self.archive.root, REPO), NOW)
        backup_log.log_path().unlink()
        self.assertIsNone(backup_log.last_good_backup(self.archive.root, REPO))

    def test_refuses_entry_without_snapshot_id_offset_root_or_repo(self):
        with self.assertRaises(ValueError):
            self.record("", NOW)
        with self.assertRaises(ValueError):
            self.record("abc", NOW.replace(tzinfo=None))
        with self.assertRaises(ValueError):
            self.record("abc", NOW, root=Path("archive"))
        with self.assertRaises(ValueError):
            self.record("abc", NOW, repo="")
        self.assertFalse(backup_log.log_path().exists())

    def test_new_occurrence_of_known_file_counts_as_imported_since(self):
        # M1 review F5: only sources[0] was looked at.
        self.import_one("a.wav", b"abc", now=NOW)
        self.record("deadbeef", NOW + timedelta(hours=1))
        self.import_one("b.wav", b"abc", now=NOW + timedelta(days=1))
        self.assertTrue(backup_log.status_line(self.archive, REPO).endswith("; 1 Records imported since"))

    def test_change_log_or_clock_check_newer_than_backup_adds_note(self):
        self.import_one()
        self.record("deadbeef", NOW)
        self.assertNotIn("run backup", backup_log.status_line(self.archive, REPO))
        later = (NOW + timedelta(days=1)).timestamp()
        for path in (self.archive.root / "history" / "changes.jsonl", self.archive.root / "devices" / "x.json"):
            with self.subTest(path=path.name):
                path.parent.mkdir(exist_ok=True)
                path.write_text("{}")
                os.utime(path, (later, later))
                self.assertIn("Records changed since", backup_log.status_line(self.archive, REPO))
                path.unlink()

    def test_record_time_without_utc_offset_counts_as_not_protected(self):
        # M1 review F6: this raised TypeError.
        self.import_one()
        self.record("deadbeef", NOW + timedelta(hours=1))
        path = next(iter(backup_log.records.record_files(self.archive)))
        data = json.loads(path.read_text(encoding="utf-8"))
        data["sources"][0]["imported_at"] = "2026-03-05T12:00:00"
        path.write_text(json.dumps(data), encoding="utf-8")
        self.assertTrue(backup_log.status_line(self.archive, REPO).endswith("; 1 Records imported since"))

    def test_log_line_format(self):
        self.record("abc123", NOW)
        entry = json.loads(backup_log.log_path().read_text(encoding="utf-8"))
        self.assertEqual(entry, {"at": "2026-03-05T12:00:00+02:00", "snapshot_id": "abc123", "versions": VERSIONS,
                                 "root": str(self.tmp / "archive"), "repo": REPO})

    def test_backup_of_other_root_or_repo_does_not_count(self):
        # M1 review F1: a backup of a test Archive, or to a test repository, made this Archive look protected.
        self.import_one()
        self.record("other-root", NOW + timedelta(hours=1), root=self.tmp / "test-archive")
        self.record("other-repo", NOW + timedelta(hours=1), repo="/tmp/test-repo")
        self.assertIsNone(backup_log.last_good_backup(self.archive.root, REPO))
        self.assertEqual(backup_log.status_line(self.archive, REPO),
                         "Last good backup: No backup known; 1 Records not remotely protected")
        self.record("this", NOW + timedelta(hours=1))
        self.assertTrue(backup_log.status_line(self.archive, REPO).endswith("; 0 Records imported since"))

    def test_old_entry_without_root_or_repo_counts_as_unknown(self):
        # The shape that s1b-s1g wrote: it does not say which Archive or repository it covers.
        backup_log.log_path().parent.mkdir(parents=True)
        backup_log.log_path().write_text('{"at": "2026-03-05T12:00:00+02:00", "snapshot_id": "5f6a", '
                                         '"versions": {"rclone": "v1.60.1-DEV", "restic": "0.16.4"}}\n')
        self.assertIsNone(backup_log.last_good_backup(self.archive.root, REPO))

    def test_list_and_import_print_status_but_json_stays_clean(self):
        self.make("a.wav", b"abc", mtime=1_700_000_000)
        code, out, _ = self.run_cli("import", str(self.src), "--archive", str(self.root))
        self.assertIn("Last good backup: No backup known; 1 Records not remotely protected", out)
        _, out, _ = self.run_cli("list", "--archive", str(self.root))
        self.assertIn("Last good backup: No backup known", out)
        _, out, _ = self.run_cli("list", "--json", "--archive", str(self.root))
        self.assertIsInstance(json.loads(out), list)
        _, out, _ = self.run_cli("import", str(self.src), "--archive", str(self.root), "--dry-run")
        self.assertNotIn("Last good backup", out)


class RestoreTestLogTests(ArchiveTestCase):
    COUNTS = {"originals": 3, "records": 3, "added": 0, "changed": 0, "missing": 0}

    def record(self, snapshot_id, at, root=None, repo=REPO):
        backup_log.record_restore_test(at, root or self.archive.root, repo, snapshot_id,
                                       "2026-03-05T10:00:00+02:00", self.COUNTS, "unchanged")

    def test_no_log_means_none_logged(self):
        self.assertIsNone(backup_log.last_restore_test(self.archive.root, REPO))
        self.assertEqual(backup_log.restore_test_line(self.archive.root, REPO), "Last restore-test: none logged")

    def test_newest_line_of_this_root_and_repo_wins(self):
        utc = timezone.utc
        self.record("a" * 64, datetime(2026, 3, 6, 10, 0, tzinfo=utc))   # 12:00 EET: the right one
        self.record("b" * 64, datetime(2026, 3, 6, 11, 0, tzinfo=EET))   # 09:00 UTC: older
        self.record("c" * 64, datetime(2026, 3, 9, 10, 0, tzinfo=utc), root=Path("/home/old-pc/archive"))
        self.record("d" * 64, datetime(2026, 3, 9, 10, 0, tzinfo=utc), repo="/srv/other-repo")
        with open(backup_log.restore_log_path(), "a", encoding="utf-8") as handle:
            handle.write("{not json\n")
            handle.write(json.dumps({"at": "2026-03-10T10:00:00", "root": str(self.archive.root), "repo": REPO,
                                     "snapshot_id": "e" * 64}) + "\n")   # no UTC offset
            handle.write(json.dumps({"at": "2026-03-10T10:00:00+00:00", "root": str(self.archive.root),
                                     "repo": REPO, "snapshot_id": ""}) + "\n")
        entry = backup_log.last_restore_test(self.archive.root, REPO)
        self.assertEqual(entry["snapshot_id"], "a" * 64)
        self.assertEqual(entry["counts"], self.COUNTS)
        self.assertEqual(backup_log.restore_test_line(self.archive.root, REPO),
                         "Last restore-test: 2026-03-06T10:00:00+00:00, Snapshot aaaaaaaa")

    def test_line_without_root_repo_or_offset_is_refused(self):
        at = datetime(2026, 3, 6, 10, 0, tzinfo=timezone.utc)
        for kwargs in ({"at": datetime(2026, 3, 6, 10, 0)}, {"root": Path("relative/archive")},
                       {"repo": ""}, {"snapshot_id": ""}):
            with self.subTest(kwargs=kwargs):
                args = {"at": at, "root": self.archive.root, "repo": REPO, "snapshot_id": "a" * 64} | kwargs
                with self.assertRaises(ValueError):
                    backup_log.record_restore_test(args["at"], args["root"], args["repo"], args["snapshot_id"],
                                                   "t", self.COUNTS, "none")
        self.assertFalse(backup_log.restore_log_path().exists())
