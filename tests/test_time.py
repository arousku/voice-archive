"""Recorded time from Kodak names, End time from mtime, schema 1 -> 2 migration.

Every expected time is written by hand. The time-change dates were checked against
the zoneinfo database (Europe/Helsinki), not against the code under test.
"""

import json
from datetime import UTC, datetime

from voice_archive import archive as arch
from voice_archive import clock, importer, migrate, records, verify

from .base import EET, SHA_ABC, SHA_HELLO, ArchiveTestCase

LATE = datetime(2026, 11, 20, 12, 0, 0, tzinfo=EET)  # import time after the fixtures


def ts(*args) -> float:
    return datetime(*args, tzinfo=UTC).timestamp()


class KodakNameTests(ArchiveTestCase):
    def do_import(self, **kwargs):
        kwargs.setdefault("now", LATE)
        return importer.import_folder(self.archive, self.src, **kwargs)

    def times(self) -> dict:
        out = {}
        for path in records.record_files(self.archive):
            record = records.load_record(path)
            for source in record["sources"]:
                out[source["source_filename"]] = record["time"]
        return out

    def test_start_from_name_end_from_mtime(self):
        self.make("05112026091500.MP3", b"abc", mtime=ts(2026, 11, 5, 7, 16, 40))
        self.do_import(device="kodak-vrc550")
        time = self.times()["05112026091500.MP3"]
        self.assertEqual(time["recorded_at_candidate"], "2026-11-05T09:15:00+02:00")
        self.assertEqual(time["recorded_at_status"], "unverified")
        self.assertEqual(time["recorded_at_basis"], "filename-start-assumed-offset")
        self.assertEqual(time["end_at_candidate"], "2026-11-05T07:16:40.000000+00:00")
        self.assertEqual(time["file_mtime_raw"], "2026-11-05T07:16:40.000000+00:00")
        self.assertFalse(time["recorded_at_conflict"])

    def test_day_comes_before_month_and_summer_offset(self):
        self.make("02112026120000.MP3", b"hello")  # 2 November, not 11 February
        self.make("15062026101500.mp3", b"world")  # 15 June: summer time
        self.do_import()
        times = self.times()
        self.assertEqual(times["02112026120000.MP3"]["recorded_at_candidate"], "2026-11-02T12:00:00+02:00")
        self.assertEqual(times["15062026101500.mp3"]["recorded_at_candidate"], "2026-06-15T10:15:00+03:00")

    def test_offset_around_time_changes(self):
        # 2026-03-29 and 2026-10-25 at 01:00 UTC (from zoneinfo).
        cases = {
            "29032026023000.MP3": "2026-03-29T02:30:00+02:00",
            "29032026040000.MP3": "2026-03-29T04:00:00+03:00",
            "25102026023000.MP3": "2026-10-25T02:30:00+03:00",
            "25102026040000.MP3": "2026-10-25T04:00:00+02:00",
            "28032026235959.MP3": "2026-03-28T23:59:59+02:00",
            "26102026000000.MP3": "2026-10-26T00:00:00+02:00",
        }
        for index, name in enumerate(cases):
            self.make(name, f"data-{index}".encode())
        self.do_import()
        times = self.times()
        for name, expected in cases.items():
            self.assertEqual(times[name]["recorded_at_candidate"], expected, name)

    def test_unusable_names_have_no_start(self):
        cases = {
            "31022026120000.MP3": "no-start-in-filename",  # 31 February
            "0211202614135.MP3": "no-start-in-filename",  # 13 digits
            "02112026141359.wav": "no-start-in-filename",  # not the Kodak format
            "memo 02112026141359.MP3": "no-start-in-filename",
            "01012000001523.MP3": "filename-start-implausible",  # reset clock
            "01122027120000.MP3": "filename-start-implausible",  # after the import
        }
        for index, name in enumerate(cases):
            self.make(name, f"data-{index}".encode(), mtime=ts(2026, 11, 2, 10, 0, 0))
        self.do_import()
        times = self.times()
        for name, basis in cases.items():
            self.assertIsNone(times[name]["recorded_at_candidate"], name)
            self.assertEqual(times[name]["recorded_at_status"], "unknown", name)
            self.assertEqual(times[name]["recorded_at_basis"], basis, name)
            self.assertEqual(times[name]["end_at_candidate"], "2026-11-02T10:00:00.000000+00:00", name)

    def test_conflicting_names_first_wins_and_verify_warns(self):
        self.make("02112026120000.MP3", b"abc")
        self.make("03112026120000.MP3", b"abc")
        self.do_import()
        time = self.times()["02112026120000.MP3"]
        self.assertEqual(time["recorded_at_candidate"], "2026-11-02T12:00:00+02:00")
        self.assertTrue(time["recorded_at_conflict"])
        self.assertEqual(time["recorded_at_conflict_values"], ["2026-11-02T12:00:00", "2026-11-03T12:00:00"])
        report = verify.verify(self.archive)
        self.assertEqual(report.problems, [])
        self.assertTrue(any("different start times" in n for n in report.notes), report.notes)

    def test_later_kodak_name_gives_start_for_earlier_plain_name(self):
        self.make("memo.mp3", b"abc", mtime=ts(2026, 11, 2, 10, 5, 0))
        self.do_import()
        self.assertIsNone(self.times()["memo.mp3"]["recorded_at_candidate"])
        self.make("02112026120000.MP3", b"abc", mtime=ts(2026, 11, 2, 10, 9, 0))
        self.do_import()
        time = self.times()["memo.mp3"]
        self.assertEqual(time["recorded_at_candidate"], "2026-11-02T12:00:00+02:00")
        self.assertEqual(time["end_at_candidate"], "2026-11-02T10:09:00.000000+00:00")
        self.assertFalse(time["recorded_at_conflict"])

    def test_change_window(self):
        self.assertEqual(clock.change_window(datetime(2026, 11, 2).date()),
                         (datetime(2026, 10, 25).date(), datetime(2027, 3, 28).date()))
        self.assertEqual(clock.change_window(datetime(2026, 10, 25).date()),
                         (datetime(2026, 10, 25).date(), datetime(2027, 3, 28).date()))
        self.assertEqual(clock.change_window(datetime(2027, 6, 1).date()),
                         (datetime(2027, 3, 28).date(), datetime(2027, 10, 31).date()))


V1_TIME = {
    "file_mtime_raw": "2026-11-05T07:16:40.000000+00:00",
    "recorded_at_candidate": "2026-11-05T07:16:40.000000+00:00",
    "recorded_at_status": "unverified",
    "recorded_at_basis": "file-mtime-unverified-device-clock",
    "event_at": None,
}


class MigrationTests(ArchiveTestCase):
    """Schema 1 Records shaped like the ones M0 wrote, with synthetic values."""

    def write_v1(self, name="05112026091500.MP3", data=b"abc", sha=SHA_ABC):
        original = self.archive.originals / sha[:2] / f"{sha}.mp3"
        original.parent.mkdir(parents=True, exist_ok=True)
        original.write_bytes(data)
        record = {
            "schema_version": 1,
            "id": "rec-" + sha[:16],
            "partition_basis": "imported_at",
            "audio": {"sha256": sha, "relative_path": f"originals/sha256/{sha[:2]}/{sha}.mp3",
                      "size_bytes": len(data), "duration_seconds": None},
            "sources": [{"device": "kodak-vrc550", "source_filename": name, "source_relative_path": name,
                         "file_mtime_raw": "2026-11-05T07:16:40.000000+00:00", "size_bytes": len(data),
                         "imported_at": "2026-11-06T02:16:40+02:00"}],
            "time": dict(V1_TIME),
            "transcriptions": [], "corrections": [], "derived_items": [],
            "processing": {"preservation": "local-only", "transcription": "pending"},
        }
        path = self.archive.records / "2026" / "11" / f"rec-{sha[:16]}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record), encoding="utf-8")
        return path, record

    def test_verify_reads_v1_and_asks_for_migrate(self):
        self.write_v1()
        report = verify.verify(self.archive)
        self.assertEqual(report.problems, [])
        self.assertIn("1 record(s) use an older schema: run `voice-archive migrate`", report.notes)

    def test_migrate_moves_v1_to_v4_and_keeps_raw_values(self):
        path, before = self.write_v1()
        result = migrate.migrate(self.archive)
        self.assertEqual([r[:2] for r in result], [(before["id"], 1)])
        after = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(after["schema_version"], 4)
        self.assertEqual(after["processing"], {"transcription": "pending", "items": "pending"})
        self.assertEqual(after["sources"], before["sources"])
        self.assertEqual(after["audio"], before["audio"])
        self.assertEqual(after["time"], {
            "file_mtime_raw": "2026-11-05T07:16:40.000000+00:00",
            "recorded_at_candidate": "2026-11-05T09:15:00+02:00",
            "recorded_at_status": "unverified",
            "recorded_at_basis": "filename-start-assumed-offset",
            "recorded_at_conflict": False,
            "recorded_at_conflict_values": [],
            "end_at_candidate": "2026-11-05T07:16:40.000000+00:00",
            "event_at": None,
        })
        log = (self.root / "history" / "changes.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(log), 1)
        entry = json.loads(log[0])
        self.assertEqual((entry["command"], entry["record"], entry["old_time"]), ("migrate", before["id"], V1_TIME))
        self.assertEqual((entry["from_schema"], entry["to_schema"]), (1, 4))
        self.assertEqual(entry["removed"], {"processing.preservation": "local-only"})
        self.assertEqual(verify.verify(self.archive).notes, [])
        self.assertEqual(migrate.migrate(self.archive), [])  # second run changes nothing

    def test_migrate_dry_run_writes_nothing(self):
        self.write_v1()
        snap = self.snapshot(self.root)
        self.assertEqual(len(migrate.migrate(self.archive, dry_run=True)), 1)
        self.assertEqual(self.snapshot(self.root), snap)

    def test_import_refuses_to_extend_v1_record(self):
        path, _ = self.write_v1()
        snap = path.read_bytes()
        self.make("copy.mp3", b"abc")
        results = importer.import_folder(self.archive, self.src, now=LATE)
        self.assertEqual(results[0].status, "error")
        self.assertIn("migrate", results[0].detail)
        self.assertEqual(path.read_bytes(), snap)

    def test_migrate_cli(self):
        self.write_v1()
        code, out, _ = self.run_cli("migrate", "--archive", str(self.root), "--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("dry run: 1 record(s) moved to schema 4", out)
        self.assertIn("-> 2026-11-05T09:15:00+02:00", out)


# Hand-written, and not what compute_time gives for the name (+02:00 in November): a 2 -> 3 step
# that recomputes time would change it.
V2_TIME = {
    "file_mtime_raw": "2026-11-05T07:16:40.000000+00:00",
    "recorded_at_candidate": "2026-11-05T09:15:00+03:00",
    "recorded_at_status": "trusted",
    "recorded_at_basis": "filename-start-clock-check",
    "recorded_at_conflict": False,
    "recorded_at_conflict_values": [],
    "end_at_candidate": None,
    "event_at": "2026-11-04",
}


class SchemaThreeTests(MigrationTests):
    """Schema 2 -> 3 (ADR 0004: drop processing.preservation) and on to 4 (ADR 0006), everything else kept."""

    def write_v2(self, data=b"hello", sha=SHA_HELLO, **processing):
        path, record = self.write_v1(data=data, sha=sha)
        record["schema_version"] = 2
        record["time"] = dict(V2_TIME)
        record["processing"] = {"preservation": "remote-pending", "transcription": "pending", **processing}
        path.write_text(json.dumps(record), encoding="utf-8")
        return path, record

    def unlocked(self, root):
        """Snapshot without the empty .lock file that writer_lock leaves behind."""
        snap = self.snapshot(root)
        snap.pop(".lock", None)
        return snap

    def test_v2_to_v4_keeps_time_and_logs_removed_value(self):
        path, before = self.write_v2()
        result = migrate.migrate(self.archive)
        self.assertEqual(result, [(before["id"], 2, V2_TIME, V2_TIME)])
        after = json.loads(path.read_text(encoding="utf-8"))
        expected = dict(before, schema_version=4, processing={"transcription": "pending", "items": "pending"})
        self.assertEqual(after, expected)
        entry = json.loads((self.root / "history" / "changes.jsonl").read_text(encoding="utf-8"))
        self.assertEqual((entry["from_schema"], entry["to_schema"]), (2, 4))
        self.assertEqual(entry["removed"], {"processing.preservation": "remote-pending"})
        self.assertEqual((entry["old_time"], entry["new_time"]), (V2_TIME, V2_TIME))

    def test_mixed_archive_reaches_v4_once(self):
        p1, _ = self.write_v1()
        p2, _ = self.write_v2()
        snap = self.snapshot(self.root)
        self.assertEqual(sorted(r[1] for r in migrate.migrate(self.archive, dry_run=True)), [1, 2])
        self.assertEqual(self.snapshot(self.root), snap)
        self.assertEqual(len(migrate.migrate(self.archive)), 2)
        for path in (p1, p2):
            self.assertEqual(records.load_record(path)["schema_version"], 4)
        self.assertEqual(migrate.migrate(self.archive), [])
        self.assertEqual(verify.verify(self.archive).notes, [])

    def test_refuses_v2_with_transcription_data_and_writes_nothing(self):
        self.write_v2()  # rec-2cf2..., sorted first: must not be written either
        path, record = self.write_v1()  # rec-ba78...
        record["schema_version"] = 2
        record["processing"]["transcription"] = "done"
        path.write_text(json.dumps(record), encoding="utf-8")
        snap = self.snapshot(self.root)
        with self.assertRaises(arch.ArchiveError) as ctx:
            migrate.migrate(self.archive)
        self.assertIn(record["id"], str(ctx.exception))
        self.assertEqual(self.unlocked(self.root), snap)

    def test_clock_check_refuses_old_schema(self):
        self.write_v2()
        snap = self.snapshot(self.root)
        with self.assertRaises(arch.ArchiveError) as ctx:
            migrate.add_clock_check(self.archive, "kodak-vrc550", "+02:00", datetime(2026, 11, 2).date(),
                                    today=datetime(2026, 11, 20).date())
        self.assertIn("migrate", str(ctx.exception))
        self.assertEqual(self.unlocked(self.root), snap)

    def test_import_writes_v4(self):
        self.make("new.mp3", b"fresh")
        importer.import_folder(self.archive, self.src, now=LATE)
        record = records.load_record(records.record_files(self.archive)[0])
        self.assertEqual((record["schema_version"], record["processing"]), (4, {"transcription": "pending", "items": "pending"}))


class SchemaThreeValidationTests(MigrationTests):
    def v3(self, **processing):
        path, record = self.write_v1()
        migrate.migrate(self.archive)
        record = json.loads(path.read_text(encoding="utf-8"))
        record["processing"].update(processing)
        return record

    def test_rejects_preservation(self):
        with self.assertRaises(records.RecordError):
            records.validate_record(self.v3(preservation="local-only"))

    def test_rejects_unknown_state(self):
        for state in ("running", None, "Done"):
            with self.subTest(state=state), self.assertRaises(records.RecordError):
                records.validate_record(self.v3(transcription=state))

    def test_failed_needs_error(self):
        with self.assertRaises(records.RecordError):
            records.validate_record(self.v3(transcription="failed"))
        with self.assertRaises(records.RecordError):
            records.validate_record(self.v3(transcription="failed", transcription_error={"at": "x", "message": "y"}))
        records.validate_record(self.v3(transcription="failed",
                                        transcription_error={"at": "x", "message": "y", "model": "z"}))

    def test_entries_must_be_objects(self):
        record = self.v3()
        record["corrections"] = ["text"]
        with self.assertRaises(records.RecordError):
            records.validate_record(record)



SPRING = datetime(2027, 5, 1, 12, 0, 0, tzinfo=EET)  # import time after the 2027 fixtures


class ClockCheckTests(ArchiveTestCase):
    def setUp(self):
        super().setUp()
        self.make("20102026120000.MP3", b"before")  # before the window (summer time)
        self.make("05112026091500.MP3", b"inside")  # inside the window
        self.make("10042027120000.MP3", b"after")  # after the 2027-03-28 change
        importer.import_folder(self.archive, self.src, device="kodak-vrc550", now=SPRING)
        other = self.tmp / "other"
        self.make("06112026100000.MP3", b"other", folder=other)
        importer.import_folder(self.archive, other, device="spare", now=SPRING)

    def times(self) -> dict:
        out = {}
        for path in records.record_files(self.archive):
            record = records.load_record(path)
            out[record["sources"][0]["source_filename"]] = record["time"]
        return out

    def check(self, offset="+02:00", checked_on=(2026, 11, 2), **kwargs):
        return migrate.add_clock_check(self.archive, "kodak-vrc550", offset, datetime(*checked_on).date(),
                                       today=datetime(2027, 5, 1).date(), **kwargs)

    def test_without_check_helsinki_rule_is_assumed(self):
        times = self.times()
        self.assertEqual(times["10042027120000.MP3"]["recorded_at_candidate"], "2027-04-10T12:00:00+03:00")
        self.assertEqual(times["20102026120000.MP3"]["recorded_at_candidate"], "2026-10-20T12:00:00+03:00")

    def test_check_window_and_carried_offset(self):
        check, warnings, changed = self.check()
        self.assertEqual(check, {"checked_on": "2026-11-02", "offset": "+02:00",
                                 "valid_from": "2026-10-25", "valid_until": "2027-03-28"})
        self.assertEqual(warnings, [])
        times = self.times()
        inside = times["05112026091500.MP3"]
        self.assertEqual(inside["recorded_at_candidate"], "2026-11-05T09:15:00+02:00")
        self.assertEqual(inside["recorded_at_status"], "clock-checked")
        self.assertEqual(inside["recorded_at_basis"], "filename-start-checked-offset")
        after = times["10042027120000.MP3"]
        self.assertEqual(after["recorded_at_candidate"], "2027-04-10T12:00:00+02:00")  # not +03:00
        self.assertEqual(after["recorded_at_status"], "unverified")
        self.assertEqual(after["recorded_at_basis"], "filename-start-carried-offset")
        before = times["20102026120000.MP3"]
        self.assertEqual(before["recorded_at_candidate"], "2026-10-20T12:00:00+03:00")
        self.assertEqual(before["recorded_at_basis"], "filename-start-assumed-offset")
        self.assertEqual(times["06112026100000.MP3"]["recorded_at_status"], "unverified")  # other device
        self.assertEqual(len(changed), 2)  # inside (status) and after (offset)
        device = json.loads((self.root / "devices" / "kodak-vrc550.json").read_text(encoding="utf-8"))
        self.assertEqual(device["device"], "kodak-vrc550")
        self.assertEqual(len(device["clock_checks"]), 1)
        notes = migrate.time_notes(self.archive)
        self.assertEqual(len(notes), 1)
        self.assertIn("1 recording(s) from kodak-vrc550", notes[0])

    def test_check_offset_changes_candidate_and_is_logged(self):
        self.check(offset="+03:00")
        self.assertEqual(self.times()["05112026091500.MP3"]["recorded_at_candidate"], "2026-11-05T09:15:00+03:00")
        log = [json.loads(line) for line in
               (self.root / "history" / "changes.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(log[0]["command"], "clock-check")
        rewritten = [e for e in log if e.get("record")]
        self.assertTrue(rewritten)
        self.assertTrue(all(e["old_time"] != e["new_time"] for e in rewritten))

    def test_repeat_check_changes_no_records(self):
        self.check()
        _, _, changed = self.check()
        self.assertEqual(changed, [])

    def test_valid_from_widens_window_with_warning(self):
        _, warnings, _ = self.check(valid_from=datetime(2026, 10, 1).date())
        self.assertEqual(len(warnings), 1)
        self.assertIn("2026-10-25", warnings[0])
        before = self.times()["20102026120000.MP3"]
        self.assertEqual(before["recorded_at_status"], "clock-checked")
        self.assertEqual(before["recorded_at_candidate"], "2026-10-20T12:00:00+02:00")

    def test_bad_input_is_refused_and_writes_nothing(self):
        snap = self.snapshot(self.root)
        bad = [
            dict(offset="2:00"),
            dict(offset="+15:00"),
            dict(valid_from=datetime(2026, 11, 3).date()),
            dict(checked_on=(2027, 6, 1)),  # after "today"
        ]
        for kwargs in bad:
            with self.assertRaises(arch.ArchiveError, msg=kwargs):
                self.check(**kwargs)
        for device in ("../x", "", "a/b", ".hidden"):
            with self.assertRaises(arch.ArchiveError, msg=device):
                migrate.add_clock_check(self.archive, device, "+02:00", datetime(2026, 11, 2).date(),
                                        today=datetime(2027, 5, 1).date())
        self.assertEqual(self.snapshot(self.root), snap)

    def test_clock_check_cli(self):
        code, out, _ = self.run_cli("clock-check", "--archive", str(self.root), "--device", "kodak-vrc550",
                                    "--offset", "+02:00", "--checked-on", "2026-11-02")
        self.assertEqual(code, 0)
        self.assertIn("trusted from 2026-10-25 until 2027-03-28", out)
        self.assertIn("2 record(s) updated", out)
        code, _, err = self.run_cli("clock-check", "--archive", str(self.root), "--device", "kodak-vrc550",
                                    "--offset", "x", "--checked-on", "2026-11-02")
        self.assertEqual(code, 2)
        self.assertIn("offset", err)
