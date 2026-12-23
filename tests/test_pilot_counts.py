"""M5 owner observations on fictional Sidecars. No audio, network or live backup."""
import contextlib
import io
import json
import os
from datetime import datetime
from unittest import mock

from scripts import pilot_counts as pilot
from voice_archive import archive, backup_log, records
from .base import ArchiveTestCase, SHA_ABC, SHA_HELLO, SHA_WORLD

IMPORTED = "2026-12-05T22:00:00+00:00"
RUN = "2026-12-06T00:02:00+02:00"
PASS = "2026-12-13T10:00:00+02:00"
NOW = datetime.fromisoformat("2026-12-23T12:00:00+02:00")


class PilotTests(ArchiveTestCase):
    def setUp(self):
        super().setUp()
        (self.root / ".lock").touch()
        for folder, sha in (("labels", SHA_ABC), ("labels/round-1", SHA_HELLO)):
            rec = self.seed(sha)
            sample = self.root / folder / "sample.jsonl"
            sample.parent.mkdir(parents=True)
            sample.write_text(json.dumps({"id": rec["id"]}) + "\n")
        self.rec = self.seed(SHA_WORLD)
        self.rec["sources"].append(dict(self.rec["sources"][0], imported_at=PASS))
        self.rec["time"] = {"recorded_at_candidate": "2026-12-05T23:30:00+02:00",
                            "recorded_at_status": "clock-checked", "recorded_at_conflict": False}
        self.rec["processing"] = {"transcription": "done", "items": "done"}
        self.rec["items_run"] = {"created_at": RUN, "todo_pass": {"created_at": PASS, "added": 1}}
        self.rec["derived_items"] = [{"type": "memo", "model": {"type": "todo"}, "span": "PRIVATE"},
                                     {"type": "todo", "todo_pass": {"model": "fake"}}, {"type": "memory"}]
        self.change(RUN, items=2)
        self.change(PASS, todo_pass={"added": 1}, todo_rerun="add-only")
        self.save(self.rec)

    def seed(self, sha, at=IMPORTED):
        source = dict.fromkeys(records.OCCURRENCE_FIELDS, "PRIVATE")
        source["imported_at"] = at
        rec = records.new_record(sha, "originals/fake", 1, None, source, {})
        self.save(rec)
        return rec

    def save(self, rec):
        archive.write_json(records.record_path_for(self.archive, rec["id"], NOW), rec)

    def change(self, at, command="items", **fields):
        archive.append_change(self.archive, dict(at=at, command=command, record=self.rec["id"], **fields))

    def run_report(self, now=NOW, args=(), code=0):
        out = io.StringIO()
        with mock.patch.dict(os.environ, VOICE_ARCHIVE_ROOT=str(self.root), RESTIC_REPOSITORY="here"), \
                mock.patch.object(pilot, "datetime", wraps=datetime) as clock, contextlib.redirect_stdout(out):
            clock.now.return_value = now
            self.assertEqual(pilot.main(list(args)), code)
        text = out.getvalue()
        for secret in ("PRIVATE", str(self.root), self.rec["id"]):
            self.assertNotIn(secret, text)
        return text

    def test_read_only_first_occurrence_original_type_and_backlog(self):
        before = self.snapshot(self.tmp)
        text = self.run_report()
        self.assertEqual(before, self.snapshot(self.tmp))
        self.assertIn("2026-12-06\t1\t1\t0\t0\t0\t0\t0\t0\t0\n", text)
        self.assertIn("2026-12-13\t0\t0\t0\t", text)
        self.assertIn("within this group: 1", text)
        self.assertIn("'median_seconds': 1800.0", text)
        self.assertIn("'max_seconds': 120.0", text)
        self.assertNotIn("2026-12-27", text)

    def test_normal_pass_and_correction(self):
        (self.root / "history/changes.jsonl").write_text("")
        self.change(RUN, items=3, todo_pass={"added": 1})
        self.rec["items_run"]["todo_pass"]["created_at"] = "2026-12-06T00:01:59+02:00"
        tr = dict.fromkeys(records.TRANSCRIPTION_FIELDS, "fake")
        tr.update(id="tr-1", audio_sha256=SHA_WORLD, text="PRIVATE", segments=[])
        self.rec["transcriptions"] = [tr]
        self.rec["corrections"] = [dict(id="cr-1", based_on="tr-1", text="PRIVATE", note="", created_at=PASS)]
        self.save(self.rec)
        text = self.run_report()
        self.assertIn("2026-12-06\t1\t2\t1\t0\t", text)
        self.assertIn("2026-12-13\t0\t0\t0\t1\t", text)
        self.rec["items_run"]["todo_pass"]["added"] = 2
        self.save(self.rec)
        self.assertNotIn("Week start", self.run_report(code=1))

    def test_later_retry_in_its_own_week(self):
        (self.root / "history/changes.jsonl").write_text("")
        self.change(IMPORTED, "transcribe", failed=True)
        self.change(RUN, items=2, todo_pass="retry")
        self.change(PASS, todo_pass={"added": 1})
        text = self.run_report()
        self.assertIn("2026-12-06\t1\t1\t0\t0\t0\t0\t1\t1\t0\n", text)
        self.assertIn("2026-12-13\t0\t1\t1\t0\t0\t0\t0\t0\t1\n", text)

    def test_conflict_pending_and_pilot_boundaries(self):
        self.rec["time"]["recorded_at_conflict"] = True
        self.save(self.rec)
        self.seed("1" * 64, "2026-12-05T21:59:59+00:00")
        self.seed("2" * 64, "2027-01-04T22:00:00+00:00")
        self.seed("3" * 64, "2027-01-04T21:59:59+00:00")
        text = self.run_report(datetime.fromisoformat("2027-01-06T10:00:00+02:00"))
        self.assertIn("2026-12-06\t1\t1\t0\t0\t0\t1\t", text)
        self.assertIn("2027-01-03\t1\t0\t0\t0\t1\t0\t", text)
        self.assertIn("pending 1", text)
        self.assertIn("'median_seconds': None", text)
        self.assertIn("'median_seconds': 120.0", text)

    def test_uncorroborated_or_replaced_run(self):
        self.change(PASS, items=10)
        text = self.run_report()
        self.assertIn("PARTIAL", text)
        self.assertIn("uncertain Items history: 1", text)
        self.assertIn("2026-12-06\t1\t\t\t0\t0\t0\t0\t0\t0\n", text)
        self.assertIn("2026-12-13\t0\t\t\t0\t0\t0\t0\t0\t0\n", text)
        self.assertIn("2026-12-20\t0\t0\t0\t", text)
        self.assertIn("'median_seconds': 1800.0", text)

    def test_missing_run_hides_even_a_nonzero_subtotal_and_later_pass(self):
        extra = self.seed("1" * 64)
        archive.append_change(self.archive, dict(at=RUN, command="items", record=extra["id"], items=1))
        archive.append_change(self.archive, dict(at=PASS, command="items", record=extra["id"],
                                                  todo_pass={"added": 1}))
        text = self.run_report()
        self.assertIn("2026-12-06\t2\t\t\t0\t1\t", text)
        self.assertIn("2026-12-13\t0\t\t\t0\t", text)
        self.assertIn("'max_seconds': 120.0", text)

    def test_sidecar_without_history_keeps_independent_imports(self):
        (self.root / "history/changes.jsonl").write_text("")
        text = self.run_report()
        self.assertIn("2026-12-06\t1\t\t\t0\t", text)
        self.assertIn("2026-12-13\t0\t\t\t0\t", text)

    def test_fresh_restore_never_creates_a_lock(self):
        (self.root / ".lock").unlink()
        before = self.snapshot(self.tmp)
        self.assertIn("2026-12-06\t1\t1\t0\t", self.run_report())
        self.assertEqual(self.snapshot(self.tmp), before)

    def test_first_writer_during_read_discards_output_even_if_already_finished(self):
        (self.root / ".lock").unlink()
        original = records.record_files

        def race(store):
            with archive.writer_lock(store):
                pass
            return original(store)

        with mock.patch.object(records, "record_files", race):
            self.assertNotIn("Week start", self.run_report(code=1))

    def test_dangling_lock_link_is_not_a_fresh_restore(self):
        lock = self.root / ".lock"
        lock.unlink()
        lock.symlink_to(self.tmp / "missing")
        self.assertNotIn("Week start", self.run_report(code=1))

    def test_missing_and_damaged_data_never_echoed(self):
        self.assertIn("unknown", self.run_report())
        backup_log.log_path().parent.mkdir(parents=True)
        backup_log.log_path().write_text("PRIVATE")
        self.assertIn("unknown", self.run_report())
        (self.root / "labels/sample.jsonl").write_text(json.dumps({"id": "PRIVATE"}))
        self.assertNotIn("Week start", self.run_report(code=1))
        self.run_report(args=["PRIVATE"], code=2)

    def test_busy_archive(self):
        with archive.writer_lock(self.archive):
            self.assertIn("unavailable", self.run_report(code=1))

    def test_independent_logs_scoped_to_both_root_and_repository(self):
        first, later = datetime.fromisoformat(RUN), datetime.fromisoformat(PASS)
        backup_log.record_good_backup("abcd1234", later, {}, self.root, "here")
        backup_log.record_good_backup("12345678", first, {}, self.root, "here")
        backup_log.record_restore_test(first, self.root, "here", "d" * 64, RUN, {}, "none")
        for root, repo in ((self.tmp, "here"), (self.root, "elsewhere")):
            backup_log.record_good_backup("55555555", NOW, {}, root, repo)
            backup_log.record_restore_test(NOW, root, repo, "f" * 64, PASS, {}, "none")
        text = self.run_report()
        self.assertNotIn("abcd1234", text)
        self.assertNotIn("d" * 64, text)
        private = self.run_report(args=["--private"])
        self.assertIn("abcd1234", private)
        self.assertIn("d" * 64, private)
        self.assertNotIn("55555555", private)
        self.assertNotIn("f" * 64, private)
