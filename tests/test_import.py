import json
import os
import pathlib
import shutil
from unittest import mock

from voice_archive import importer, records, store, verify
from voice_archive import archive as arch

from .base import NOW, REPO, SHA_ABC, SHA_HELLO, SHA_TONE, SHA_WORLD, ArchiveTestCase


class ImportTests(ArchiveTestCase):
    def do_import(self, **kwargs):
        kwargs.setdefault("now", NOW)
        return importer.import_folder(self.archive, self.src, **kwargs)

    def originals(self):
        return self.files(self.archive.originals)

    def record_files(self):
        return records.record_files(self.archive)

    # 1
    def test_reimport_is_idempotent(self):
        self.make("a.wav", b"abc", mtime=1_700_000_000)
        first = self.do_import()
        second = self.do_import()
        self.assertEqual([r.status for r in first], ["imported"])
        self.assertEqual([r.status for r in second], ["already-imported"])
        self.assertEqual(len(self.originals()), 1)
        record = records.load_record(self.record_files()[0])
        self.assertEqual(len(record["sources"]), 1)
        self.assertEqual(record["audio"]["sha256"], SHA_ABC)
        self.assertEqual(record["id"], "rec-ba7816bf8f01cfea")

    def test_same_path_new_mtime_adds_occurrence(self):
        self.make("a.wav", b"abc", mtime=1_700_000_000)
        self.do_import()
        os.utime(self.src / "a.wav", (1_700_000_500, 1_700_000_500))
        result = self.do_import()
        self.assertEqual([r.status for r in result], ["occurrence-added"])
        self.assertEqual(len(records.load_record(self.record_files()[0])["sources"]), 2)

    # 2
    def test_same_name_different_bytes_never_overwrite(self):
        self.make("memo.wav", b"hello", folder=self.src / "d1")
        self.make("memo.wav", b"world", folder=self.src / "d2")
        self.do_import(recursive=True)
        self.assertEqual(len(self.originals()), 2)
        self.assertEqual(len(self.record_files()), 2)
        names = {p.stem for p in self.originals()}
        self.assertEqual(names, {SHA_HELLO, SHA_WORLD})

    # 3
    def test_same_bytes_different_names_keep_provenance(self):
        self.make("a.wav", b"abc")
        self.make("b.wav", b"abc")
        self.do_import()
        self.assertEqual(len(self.originals()), 1)
        record = records.load_record(self.record_files()[0])
        self.assertEqual(sorted(s["source_filename"] for s in record["sources"]), ["a.wav", "b.wav"])

    # 4
    def test_unicode_names(self):
        names = ["mämmi ö.wav", "kuu seuraa.wav", "日本語 メモ.wav", "tab\tname.wav"]
        for index, name in enumerate(names):
            self.make(name, f"data-{index}".encode())
        self.do_import()
        record_names = set()
        for path in self.record_files():
            record_names.add(records.load_record(path)["sources"][0]["source_filename"])
        self.assertEqual(record_names, set(names))
        for path in self.files(self.root):
            self.assertTrue(path.resolve().is_relative_to(self.root))

    def test_traversal_in_sidecar_is_rejected(self):
        record = json.loads((REPO / "examples" / "record_example.json").read_text())
        record["audio"]["relative_path"] = "../../etc/passwd"
        with self.assertRaises(records.RecordError):
            records.validate_record(record)
        record["audio"]["relative_path"] = "/abs/path.wav"
        with self.assertRaises(records.RecordError):
            records.validate_record(record)

    # 5
    def test_zero_byte_and_unsupported_are_skipped_and_reported(self):
        self.make("empty.wav", b"")
        self.make("notes.txt", b"hello")
        self.make("song.wma", b"abc")
        self.make("ok.wav", b"abc")
        results = {r.path: r for r in self.do_import()}
        self.assertEqual(results["empty.wav"].status, "skipped")
        self.assertIn("zero-byte", results["empty.wav"].detail)
        self.assertEqual(results["notes.txt"].status, "skipped")
        self.assertEqual(results["song.wma"].status, "skipped")
        self.assertEqual(results["ok.wav"].status, "imported")
        self.assertEqual(len(self.originals()), 1)

    def test_symlink_is_not_followed(self):
        target = self.make("real.wav", b"abc", folder=self.tmp / "elsewhere")
        (self.src / "link.wav").symlink_to(target)
        results = self.do_import()
        self.assertEqual([(r.path, r.status) for r in results], [("link.wav", "skipped")])

    # 6
    def test_failed_promote_leaves_nothing_trusted_and_retry_works(self):
        self.make("a.wav", b"abc")
        with mock.patch.object(store.os, "replace", side_effect=OSError("disk full")):
            results = self.do_import()
        self.assertEqual(results[0].status, "error")
        self.assertEqual(self.originals(), [])
        self.assertEqual(self.record_files(), [])
        self.assertEqual(self.files(self.archive.staging), [])
        retry = self.do_import()
        self.assertEqual(retry[0].status, "imported")
        self.assertEqual(verify.verify(self.archive).problems, [])

    def test_source_changed_during_copy_is_not_promoted(self):
        path = self.make("a.wav", b"abc")
        wrong = ("0" * 64, 3)  # as if the file had other bytes when it was hashed
        with mock.patch.object(store, "hash_file", return_value=wrong):
            results = self.do_import()
        self.assertEqual(results[0].status, "error")
        self.assertIn("source changed", results[0].detail)
        self.assertEqual(self.originals(), [])
        self.assertEqual(path.read_bytes(), b"abc")

    def test_bad_copy_after_promote_is_removed(self):
        self.make("a.wav", b"abc")
        real = (SHA_ABC, 3)
        with mock.patch.object(store, "hash_file", side_effect=[real, ("f" * 64, 3)]):
            results = self.do_import()
        self.assertEqual(results[0].status, "error")
        self.assertEqual(self.originals(), [])

    def test_crash_between_original_and_record_is_repaired(self):
        self.make("a.wav", b"abc")
        with mock.patch.object(importer, "atomic_write_bytes", side_effect=OSError("crash")):
            self.assertEqual(self.do_import()[0].status, "error")
        self.assertEqual(len(self.originals()), 1)
        self.assertTrue(any("orphan" in p for p in verify.verify(self.archive).problems))
        self.assertEqual(self.do_import()[0].status, "imported")
        self.assertEqual(verify.verify(self.archive).problems, [])

    def test_leftover_staging_is_cleaned_not_trusted(self):
        (self.archive.staging / "dead.part").write_bytes(b"half")
        self.make("a.wav", b"abc")
        self.do_import()
        self.assertEqual(self.files(self.archive.staging), [])

    def test_import_works_when_staging_folder_is_missing(self):
        shutil.rmtree(self.archive.staging)
        self.make("a.wav", b"abc")
        code, out, err = self.run_cli("import", str(self.src), "--archive", str(self.root))
        self.assertEqual(code, 0, out + err)
        self.assertEqual(len(self.originals()), 1)
        self.assertTrue(self.archive.staging.is_dir())

    def test_import_os_error_prints_error_and_exits_1(self):
        self.make("a.wav", b"abc")
        with mock.patch.object(importer, "import_folder", side_effect=OSError("disk gone")):
            code, out, err = self.run_cli("import", str(self.src), "--archive", str(self.root))
        self.assertEqual(code, 1)
        self.assertIn("error: disk gone", out)
        self.assertNotIn("Traceback", out + err)

    def test_hash_collision_on_id_stops_import(self):
        self.make("a.wav", b"abc")
        self.do_import()
        path = self.record_files()[0]
        record = json.loads(path.read_text())
        record["audio"]["sha256"] = "ba7816bf8f01cfea" + "0" * 48  # same id prefix, other hash
        record["id"] = "rec-ba7816bf8f01cfea"
        arch.write_json(path, record)
        os.utime(self.src / "a.wav", (1_700_000_900, 1_700_000_900))
        with self.assertRaises(arch.IdCollisionError):
            self.do_import()

    # 7
    def test_malformed_sidecar_is_reported_and_not_overwritten(self):
        self.make("a.wav", b"abc")
        self.do_import()
        path = self.record_files()[0]
        path.write_text(path.read_text()[:60])  # truncated JSON
        broken = path.read_bytes()
        self.assertTrue(any("bad sidecar" in p for p in verify.verify(self.archive).problems))
        results = self.do_import()
        self.assertEqual(results[0].status, "error")
        self.assertEqual(path.read_bytes(), broken)

    # 8
    def test_source_folder_is_never_changed(self):
        self.make("a.wav", b"abc", mtime=1_700_000_000)
        self.make("b.wav", b"hello", mtime=1_600_000_000)
        self.make("notes.txt", b"x")
        before = self.snapshot(self.src)
        self.do_import(dry_run=True)
        self.do_import()
        self.do_import()
        self.assertEqual(self.snapshot(self.src), before)

    def test_no_delete_command_or_source_removal_code(self):
        code = pathlib.Path(importer.__file__).read_text()
        for forbidden in ("unlink", "rmtree", "os.remove", "rename", "move("):
            self.assertNotIn(forbidden, code, forbidden)
        from voice_archive import cli

        choices = cli.build_parser()._subparsers._group_actions[0].choices
        self.assertEqual(sorted(choices), ["backup", "benchmark", "clock-check", "correct", "decide", "import", "init",
                                          "items", "labels", "list", "local", "migrate", "path", "reading", "restore-test",
                                          "review", "sample", "score", "show", "timeline", "transcribe", "verify"])

    def test_dry_run_writes_nothing(self):
        self.make("a.wav", b"abc")
        before = self.snapshot(self.root)
        results = self.do_import(dry_run=True)
        self.assertEqual(results[0].status, "imported")
        self.assertEqual(self.snapshot(self.root), before)

    # 9
    def test_time_provenance(self):
        # A plain name has no start time: the mtime is only End time, never Recorded time.
        self.make("ok.wav", b"abc", mtime=1_700_000_000)  # 2023-11-14
        self.make("old.wav", b"hello", mtime=100)  # 1970: dead recorder battery
        self.make("future.wav", b"world", mtime=NOW.timestamp() + 40 * 86400)
        self.do_import()
        by_name = {}
        for path in self.record_files():
            record = records.load_record(path)
            by_name[record["sources"][0]["source_filename"]] = record
        ok = by_name["ok.wav"]["time"]
        self.assertEqual(ok["recorded_at_status"], "unknown")
        self.assertIsNone(ok["recorded_at_candidate"])
        self.assertEqual(ok["recorded_at_basis"], "no-start-in-filename")
        self.assertEqual(ok["end_at_candidate"], "2023-11-14T22:13:20.000000+00:00")
        for name in ("old.wav", "future.wav"):
            time = by_name[name]["time"]
            self.assertEqual(time["recorded_at_status"], "unknown", name)
            self.assertIsNone(time["recorded_at_candidate"], name)
            self.assertIsNone(time["end_at_candidate"], name)
            self.assertIsNotNone(time["file_mtime_raw"], name)
            self.assertIsNone(time["event_at"], name)

    def test_import_month_partition_and_basis(self):
        self.make("a.wav", b"abc")
        self.do_import()
        path = self.record_files()[0]
        self.assertEqual(path.parent.relative_to(self.archive.records).as_posix(), "2026/03")
        self.assertEqual(records.load_record(path)["partition_basis"], "imported_at")

    # 12
    def test_record_paths_are_portable(self):
        self.make("a.wav", b"abc")
        self.do_import()
        text = self.record_files()[0].read_text(encoding="utf-8")
        self.assertNotIn("\\", text)
        self.assertNotIn(str(self.src), text)  # no absolute source path
        self.assertNotIn(str(self.root), text)

    def test_example_record_matches_rules(self):
        example = json.loads((REPO / "examples" / "record_example.json").read_text())
        records.validate_record(example)
        self.assertEqual(example["audio"]["sha256"], SHA_TONE)
        tone = REPO / "examples" / "synthetic_tone.wav"
        self.assertEqual(store.hash_file(tone), (SHA_TONE, 8044))

    def test_wav_duration_is_read(self):
        shutil.copy(REPO / "examples" / "synthetic_tone.wav", self.src / "tone.wav")
        self.do_import()
        record = records.load_record(self.record_files()[0])
        self.assertEqual(record["audio"]["duration_seconds"], 0.25)
        self.assertEqual(record["audio"]["sha256"], SHA_TONE)

    def test_second_writer_is_refused(self):
        with arch.writer_lock(self.archive):
            with self.assertRaises(arch.ArchiveError):
                with arch.writer_lock(self.archive):
                    pass

    def test_corrupt_stored_original_is_never_overwritten_or_trusted(self):
        self.make("a.wav", b"abc")
        self.do_import()
        stored = self.originals()[0]
        stored.write_bytes(b"corrupt")
        self.make("b.wav", b"abc")  # same bytes again from another file
        results = {r.path: r for r in self.do_import()}
        self.assertEqual(results["b.wav"].status, "error")
        self.assertIn("corrupt", results["b.wav"].detail)
        self.assertEqual(stored.read_bytes(), b"corrupt")
        self.assertEqual(len(records.load_record(self.record_files()[0])["sources"]), 1)

    def test_import_needs_the_write_lock(self):
        self.make("a.wav", b"abc")
        with arch.writer_lock(self.archive):
            with self.assertRaises(arch.ArchiveError):
                self.do_import()
        self.assertEqual(self.originals(), [])
