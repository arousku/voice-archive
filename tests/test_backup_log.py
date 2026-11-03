import json
from datetime import datetime, timedelta, timezone

from voice_archive import backup_log, importer

from .base import EET, NOW, ArchiveTestCase

VERSIONS = {"restic": "0.16.4", "rclone": "v1.60.1"}


class BackupLogTests(ArchiveTestCase):
    def import_one(self, name="a.wav", data=b"abc", now=NOW):
        self.make(name, data, mtime=1_700_000_000)
        importer.import_folder(self.archive, self.src, now=now)

    def test_no_log_means_no_backup_known(self):
        self.import_one()
        line = backup_log.status_line(self.archive)
        self.assertEqual(line, "Last good backup: No backup known; 1 Records not remotely protected")

    def test_counts_records_imported_after_last_backup(self):
        self.import_one("a.wav", b"abc", now=NOW)
        backup_log.record_good_backup("deadbeef", NOW + timedelta(hours=1), VERSIONS)
        self.import_one("b.wav", b"hello", now=NOW + timedelta(days=1))
        self.import_one("c.wav", b"world", now=NOW + timedelta(days=2))
        line = backup_log.status_line(self.archive)
        self.assertEqual(line, "Last good backup: 2026-03-05T13:00:00+02:00; 2 Records imported since")

    def test_newest_backup_wins_across_time_zones(self):
        utc = timezone.utc
        backup_log.record_good_backup("new", datetime(2026, 3, 6, 10, 0, tzinfo=utc), VERSIONS)  # 12:00 EET
        backup_log.record_good_backup("old", datetime(2026, 3, 6, 11, 0, tzinfo=EET), VERSIONS)  # 09:00 UTC
        self.assertEqual(backup_log.last_good_backup(), datetime(2026, 3, 6, 10, 0, tzinfo=utc))

    def test_damaged_log_lines_are_skipped_and_lost_log_is_unknown(self):
        backup_log.record_good_backup("ok", NOW, VERSIONS)
        with open(backup_log.log_path(), "a", encoding="utf-8") as handle:
            handle.write("not json\n{\"at\": \"nonsense\", \"snapshot_id\": \"x\"}\n"
                         "{\"at\": \"2026-03-09T00:00:00\", \"snapshot_id\": \"naive\"}\n"
                         "{\"at\": \"2026-03-09T00:00:00+02:00\", \"snapshot_id\": \"\"}\n")
        self.assertEqual(backup_log.last_good_backup(), NOW)
        backup_log.log_path().unlink()
        self.assertIsNone(backup_log.last_good_backup())

    def test_refuses_entry_without_snapshot_id_or_offset(self):
        with self.assertRaises(ValueError):
            backup_log.record_good_backup("", NOW, VERSIONS)
        with self.assertRaises(ValueError):
            backup_log.record_good_backup("abc", NOW.replace(tzinfo=None), VERSIONS)
        self.assertFalse(backup_log.log_path().exists())

    def test_log_line_format(self):
        backup_log.record_good_backup("abc123", NOW, VERSIONS)
        entry = json.loads(backup_log.log_path().read_text(encoding="utf-8"))
        self.assertEqual(entry, {"at": "2026-03-05T12:00:00+02:00", "snapshot_id": "abc123", "versions": VERSIONS})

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
