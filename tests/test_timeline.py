"""Timeline: copies ordered by Recorded time, outside the archive, never touching Originals."""

import json
import os
from datetime import UTC, datetime

from voice_archive import archive as arch
from voice_archive import importer, migrate, records, timeline

from .base import EET, ArchiveTestCase

LATE = datetime(2026, 11, 20, 12, 0, 0, tzinfo=EET)


def ts(*args) -> float:
    return datetime(*args, tzinfo=UTC).timestamp()


class TimelineTests(ArchiveTestCase):
    def setUp(self):
        super().setUp()
        self.make("05112026091500.MP3", b"nov-five")
        self.make("15062026101500.MP3", b"june")
        self.make("memo.mp3", b"plain-name")
        self.make("02112026120000.MP3", b"same-second-a", folder=self.src / "d1")
        self.make("02112026120000.MP3", b"same-second-b", folder=self.src / "d2")
        importer.import_folder(self.archive, self.src, device="kodak-vrc550", recursive=True, now=LATE)

    def update(self, **kwargs):
        return timeline.update(self.archive, self.timeline, **kwargs)

    def listing(self) -> dict:
        return {p.relative_to(self.timeline).as_posix(): p.read_bytes()
                for p in self.files(self.timeline) if p.name != timeline.MARKER}

    def test_layout_names_and_content(self):
        result = self.update()
        files = self.listing()
        self.assertEqual(sorted(files), [
            "2026-06-15/10-15-00.mp3",
            "2026-11-02/12-00-00-2.mp3",
            "2026-11-02/12-00-00.mp3",
            "2026-11-05/09-15-00.mp3",
            "undated/memo.mp3",
        ])
        self.assertEqual(files["2026-11-05/09-15-00.mp3"], b"nov-five")
        self.assertEqual(files["undated/memo.mp3"], b"plain-name")
        self.assertEqual({files["2026-11-02/12-00-00.mp3"], files["2026-11-02/12-00-00-2.mp3"]},
                         {b"same-second-a", b"same-second-b"})
        self.assertEqual(len(result.added), 5)

    def test_copy_mtime_is_recorded_time(self):
        self.update()
        stamp = (self.timeline / "2026-11-05" / "09-15-00.mp3").stat().st_mtime
        self.assertEqual(stamp, ts(2026, 11, 5, 7, 15, 0))  # 09:15 at +02:00
        stamp = (self.timeline / "2026-06-15" / "10-15-00.mp3").stat().st_mtime
        self.assertEqual(stamp, ts(2026, 6, 15, 7, 15, 0))  # 10:15 at +03:00

    def test_copies_not_links_and_originals_untouched(self):
        before = self.snapshot(self.root)
        self.update()
        self.update(rebuild=True)
        self.assertEqual(self.snapshot(self.root), before)
        copy = self.timeline / "2026-11-05" / "09-15-00.mp3"
        self.assertFalse(copy.is_symlink())
        self.assertEqual(copy.stat().st_nlink, 1)
        copy.write_bytes(b"player wrote tags")
        self.assertEqual(self.snapshot(self.root), before)

    def test_repeat_update_changes_nothing(self):
        self.update()
        snap = self.snapshot(self.timeline)
        result = self.update()
        self.assertEqual((result.added, result.removed, result.kept), ([], [], 5))
        self.assertEqual(self.snapshot(self.timeline), snap)

    def test_rebuild_restores_changed_copy_update_keeps_it(self):
        self.update()
        copy = self.timeline / "2026-11-05" / "09-15-00.mp3"
        copy.write_bytes(b"player wrote tags")
        self.update()
        self.assertEqual(copy.read_bytes(), b"player wrote tags")
        self.update(rebuild=True)
        self.assertEqual(copy.read_bytes(), b"nov-five")

    def test_foreign_files_left_alone_and_block_rebuild(self):
        self.update()
        (self.timeline / "desktop.ini").write_bytes(b"windows")
        (self.timeline / "2026-11-05" / "Folder.jpg").write_bytes(b"art")
        self.make("09112026100000.MP3", b"new")
        importer.import_folder(self.archive, self.src, device="kodak-vrc550", now=LATE)
        result = self.update()
        self.assertEqual(result.added, ["2026-11-09/10-00-00.mp3"])
        self.assertEqual((self.timeline / "desktop.ini").read_bytes(), b"windows")
        snap = self.snapshot(self.timeline)
        with self.assertRaises(timeline.TimelineError) as ctx:
            self.update(rebuild=True)
        self.assertIn("desktop.ini", str(ctx.exception))
        self.assertIn("2026-11-05/Folder.jpg", str(ctx.exception))
        self.assertEqual(self.snapshot(self.timeline), snap)

    def test_foreign_file_on_wanted_path_is_not_overwritten(self):
        self.update()
        (self.timeline / "2026-11-09").mkdir()
        (self.timeline / "2026-11-09" / "10-00-00.mp3").write_bytes(b"mine")
        self.make("09112026100000.MP3", b"new")
        importer.import_folder(self.archive, self.src, device="kodak-vrc550", now=LATE)
        result = self.update()
        self.assertEqual(result.blocked, ["2026-11-09/10-00-00.mp3"])
        self.assertEqual((self.timeline / "2026-11-09" / "10-00-00.mp3").read_bytes(), b"mine")

    def test_new_recorded_time_moves_the_copy(self):
        self.update()
        migrate.add_clock_check(self.archive, "kodak-vrc550", "+03:00", datetime(2026, 11, 6).date(),
                                today=datetime(2026, 11, 20).date())
        result = self.update()
        files = self.listing()
        self.assertIn("2026-11-05/09-15-00.mp3", files)  # wall-clock name is unchanged
        stamp = (self.timeline / "2026-11-05" / "09-15-00.mp3").stat().st_mtime
        self.assertEqual(stamp, ts(2026, 11, 5, 6, 15, 0))  # but now at +03:00
        self.assertEqual(result.removed, [])

    def test_removed_record_copy_is_deleted_and_empty_folder_pruned(self):
        self.update()
        path = records.find_record_path(self.archive, records.load_record(
            next(p for p in records.record_files(self.archive)
                 if records.load_record(p)["sources"][0]["source_filename"] == "15062026101500.MP3"))["id"])
        path.unlink()  # simulate a record that is gone
        result = self.update()
        self.assertEqual(result.removed, ["2026-06-15/10-15-00.mp3"])
        self.assertFalse((self.timeline / "2026-06-15").exists())

    def test_location_rules(self):
        for bad in (self.root, self.root / "timeline", self.tmp, self.tmp / "OneDrive" / "timeline"):
            with self.assertRaises(arch.ArchiveError, msg=str(bad)):
                timeline.update(self.archive, bad)
        other = self.tmp / "my-music"
        other.mkdir()
        (other / "song.mp3").write_bytes(b"x")
        with self.assertRaises(timeline.TimelineError):
            timeline.update(self.archive, other)
        self.assertEqual(self.files(other), [other / "song.mp3"])

    def test_tampered_manifest_cannot_delete_outside(self):
        self.update()
        outside = self.tmp / "outside.txt"
        outside.write_bytes(b"keep me")
        marker = self.timeline / timeline.MARKER
        sha = "0" * 64
        for rel in ("../outside.txt", "/etc/passwd", "a/../../outside.txt"):
            data = json.loads(marker.read_text(encoding="utf-8"))
            data["files"][rel] = sha
            marker.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(timeline.TimelineError, msg=rel):
                self.update()
            data["files"].pop(rel)
            marker.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(outside.read_bytes(), b"keep me")

    def test_symlinked_day_folder_is_not_followed_for_delete(self):
        self.update()
        outside = self.tmp / "outside"
        outside.mkdir()
        (outside / "09-15-00.mp3").write_bytes(b"keep me")
        day = self.timeline / "2026-11-05"
        (day / "09-15-00.mp3").unlink()
        day.rmdir()
        day.symlink_to(outside, target_is_directory=True)
        with self.assertRaises(timeline.TimelineError):
            self.update(rebuild=True)
        self.assertEqual((outside / "09-15-00.mp3").read_bytes(), b"keep me")

    def test_unsafe_source_name_in_sidecar_stays_inside(self):
        path = next(p for p in records.record_files(self.archive)
                    if records.load_record(p)["sources"][0]["source_filename"] == "memo.mp3")
        record = json.loads(path.read_text(encoding="utf-8"))
        for name in ("../../evil.mp3", ".hidden.mp3", "a/b.mp3", 'what?:"x.mp3'):
            record["sources"][0]["source_filename"] = name
            path.write_text(json.dumps(record), encoding="utf-8")
            self.update(rebuild=True)
            undated = [p for p in self.listing() if p.startswith("undated/")]
            expected = "undated/what___x.mp3" if name.startswith("what") else f"undated/{record['id']}.mp3"
            self.assertEqual(undated, [expected], name)
        self.assertFalse((self.tmp / "evil.mp3").exists())
        for p in self.timeline.rglob("*"):
            self.assertTrue(p.resolve().is_relative_to(self.timeline))

    def test_v1_records_need_migrate(self):
        path = records.record_files(self.archive)[0]
        record = json.loads(path.read_text(encoding="utf-8"))
        record["schema_version"] = 1
        path.write_text(json.dumps(record), encoding="utf-8")
        with self.assertRaises(timeline.TimelineError) as ctx:
            self.update()
        self.assertIn("migrate", str(ctx.exception))

    def test_leftover_temporary_is_removed(self):
        self.update()
        leftover = self.timeline / "2026-11-05" / f"{timeline.TMP_PREFIX}abc"
        leftover.write_bytes(b"half")
        self.update(rebuild=True)
        self.assertFalse(leftover.exists())


class TimelineCliTests(ArchiveTestCase):
    def test_import_updates_timeline_and_no_timeline_skips(self):
        # The CLI uses the real clock, so the names must lie before 2026-11-03.
        self.make("01112026091500.MP3", b"nov-one")
        code, out, _ = self.run_cli("import", str(self.src), "--archive", str(self.root), "--no-timeline")
        self.assertEqual(code, 0)
        self.assertFalse(self.timeline.exists())
        self.make("31102026091500.MP3", b"oct-31")
        code, out, _ = self.run_cli("import", str(self.src), "--archive", str(self.root))
        self.assertEqual(code, 0)
        self.assertIn("2 added", out)
        self.assertTrue((self.timeline / "2026-10-31" / "09-15-00.mp3").is_file())
        self.assertTrue((self.timeline / "2026-11-01" / "09-15-00.mp3").is_file())

    def test_timeline_failure_does_not_fail_import(self):
        self.timeline.write_bytes(b"a file, not a folder")
        self.make("05112026091500.MP3", b"nov-five")
        code, out, _ = self.run_cli("import", str(self.src), "--archive", str(self.root))
        self.assertEqual(code, 0)
        self.assertIn("warning: Timeline not updated", out)
        self.assertEqual(len(records.record_files(self.archive)), 1)

    def test_timeline_command_rebuild_refusal_exit_code(self):
        self.make("05112026091500.MP3", b"nov-five")
        self.run_cli("import", str(self.src), "--archive", str(self.root))
        (self.timeline / "notes.txt").write_bytes(b"mine")
        code, _, err = self.run_cli("timeline", "--archive", str(self.root), "--rebuild")
        self.assertEqual(code, 2)
        self.assertIn("notes.txt", err)
        code, out, _ = self.run_cli("timeline", "--archive", str(self.root))
        self.assertEqual(code, 0)
        self.assertIn("1 kept", out)
