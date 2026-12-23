"""`reading` (M2 slice s2r): local pages with transcript segments and an audio copy. Synthetic data only."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from unittest import mock

from voice_archive import asr, importer, reading

from .base import SHA_ABC, SHA_HELLO, SHA_WORLD
from .test_transcribe import HELLO, LATE, MARKER, SEGS, SEGS_B, WORLD, TranscribeBase

INJECT = "<script>alert('x')</script> & <b>bold</b>"


def mode(path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


class ReadingBase(TranscribeBase):
    def setUp(self):
        super().setUp()
        self.folder = self.state / "reading"

    def transcribe_both(self, hello=SEGS, world=SEGS_B):
        self.pending(asr.DummyBackend(script={SHA_HELLO: hello, SHA_WORLD: world}))

    def reading(self, *args):
        return self.run_cli("reading", "--archive", str(self.archive.root), *args)

    def page(self, rec_id) -> str:
        return (self.folder / f"{rec_id}.html").read_text(encoding="utf-8")


class ReadingTests(ReadingBase):
    def test_writes_index_pages_and_audio_copies_and_prints_no_text(self):
        self.transcribe_both()
        before = self.snapshot(self.archive.root)
        code, out, err = self.reading(HELLO, WORLD)
        self.assertEqual((code, err), (0, ""))
        self.assertNotIn(MARKER, out)
        self.assertNotIn("toinen", out)
        self.assertIn(f"{HELLO}  page written  2 segment(s)", out)
        self.assertIn(str(self.folder / "index.html"), out)
        self.assertEqual(self.snapshot(self.archive.root), before)  # the Archive is untouched
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()),
                         sorted(["audio", "index.html", f"{HELLO}.html", f"{WORLD}.html"]))
        copy = self.folder / "audio" / f"{HELLO}.mp3"
        self.assertEqual(copy.read_bytes(), b"hello")
        self.assertEqual(hashlib.sha256(copy.read_bytes()).hexdigest(), SHA_HELLO)  # the known vector
        index = (self.folder / "index.html").read_text(encoding="utf-8")
        self.assertIn(f'href="{HELLO}.html"', index)
        self.assertIn(f'href="{WORLD}.html"', index)
        self.assertIn("a.mp3", index)

    def test_modes_are_700_for_folders_and_600_for_files(self):
        self.transcribe_both()
        old = os.umask(0o000)  # a wide umask must not widen anything
        try:
            self.reading(HELLO)
        finally:
            os.umask(old)
        self.assertEqual(mode(self.folder), 0o700)
        self.assertEqual(mode(self.folder / "audio"), 0o700)
        for path in self.files(self.folder):
            with self.subTest(path=path.name):
                self.assertEqual(mode(path), 0o600)

    def test_page_has_times_text_and_no_network_reference(self):
        self.transcribe_both(hello=[asr.Segment(0.0, 59.9, " eka "), asr.Segment(61.0, 3725.0, " toka")])
        self.reading(HELLO)
        page = self.page(HELLO)
        self.assertIn('data-start="0.0" data-end="59.9"', page)
        self.assertIn("0:00–0:59", page)
        self.assertIn("1:01–1:02:05", page)
        self.assertIn("</span>eka</li>", page)
        self.assertIn(f'src="audio/{HELLO}.mp3"', page)
        for forbidden in ("http://", "https://", "//cdn", "@import", "url("):
            self.assertNotIn(forbidden, page)
        index = (self.folder / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("http", index)

    def test_transcript_text_is_escaped(self):
        self.transcribe_both(hello=[asr.Segment(0.0, 1.0, INJECT)])
        self.reading(HELLO)
        page = self.page(HELLO)
        self.assertNotIn("<script>alert", page)
        self.assertNotIn("<b>bold</b>", page)
        self.assertIn("&lt;script&gt;alert(&#x27;x&#x27;)&lt;/script&gt; &amp; &lt;b&gt;bold&lt;/b&gt;", page)
        self.assertEqual(page.count("<script>"), 1)  # only the page's own script

    def test_a_source_file_name_is_escaped_in_the_index(self):
        self.make("<img src=x>.mp3", b"abc")
        importer.import_folder(self.archive, self.src, now=LATE)
        abc = "rec-" + SHA_ABC[:16]
        self.run_ids(asr.DummyBackend(script={SHA_ABC: SEGS}), [abc])
        self.reading(abc)
        index = (self.folder / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("<img", index)
        self.assertIn("&lt;img src=x&gt;.mp3", index)

    def test_the_newest_transcription_is_shown(self):
        self.transcribe_both()
        self.run_ids(asr.DummyBackend(script={SHA_HELLO: SEGS_B}), [HELLO], again=True)
        self.reading(HELLO)
        page = self.page(HELLO)
        self.assertIn("toinen versio", page)
        self.assertNotIn(MARKER, page)

    def test_a_correction_gives_a_note_and_its_text_is_not_shown(self):
        self.transcribe_both()
        record = self.load(HELLO)
        record["corrections"].append({"id": "co-aaaaaaaaaaaa", "created_at": "2026-11-20T12:00:00+02:00",
                                      "based_on": record["transcriptions"][0]["id"],
                                      "text": "Korjattu Virtanen", "note": ""})
        self.save(record)
        self.reading(HELLO)
        page = self.page(HELLO)
        self.assertIn("A Correction exists", page)
        self.assertIn(f"voice-archive show {HELLO}", page)
        self.assertNotIn("Virtanen", page)
        self.assertEqual(page.count("A Correction exists"), 1)
        self.reading(WORLD)
        self.assertNotIn("A Correction exists", self.page(WORLD))

    def test_silence_and_blank_segments(self):
        self.transcribe_both(hello=[], world=[asr.Segment(0.0, 1.0, "   "), asr.Segment(1.0, 2.0, " vain tämä")])
        code, out, _ = self.reading(HELLO, WORLD)
        self.assertEqual(code, 0)
        self.assertIn(f"{HELLO}  page written  0 segment(s)", out)
        self.assertIn("no text segments", self.page(HELLO))
        self.assertIn(f"{WORLD}  page written  1 segment(s)", out)
        self.assertEqual(self.page(WORLD).count('class="seg"'), 1)


class ReadingBadRecordTests(ReadingBase):
    def test_a_record_without_transcription_is_skipped_others_get_pages_exit_nonzero(self):
        self.run_ids(asr.DummyBackend(script={SHA_HELLO: SEGS}), [HELLO])
        code, out, err = self.reading(HELLO, WORLD)
        self.assertEqual(code, 1)
        self.assertIn(f"{WORLD}  skipped  (no Transcription (state pending))", out)
        self.assertTrue((self.folder / f"{HELLO}.html").exists())
        self.assertFalse((self.folder / f"{WORLD}.html").exists())
        self.assertNotIn(WORLD, (self.folder / "index.html").read_text(encoding="utf-8"))
        self.assertNotIn(MARKER, out + err)

    def test_an_original_that_fails_its_hash_gets_no_page_and_no_audio(self):
        self.transcribe_both()
        original = self.archive.root / self.load(HELLO)["audio"]["relative_path"]
        original.write_bytes(b"hellO")  # same size, other content
        code, out, _ = self.reading(HELLO, WORLD)
        self.assertEqual(code, 1)
        self.assertIn(f"{HELLO}  skipped  (Original does not match its hash; run verify)", out)
        self.assertEqual(sorted(p.name for p in (self.folder / "audio").iterdir()), [f"{WORLD}.mp3"])
        self.assertFalse((self.folder / f"{HELLO}.html").exists())

    def test_a_missing_original_is_skipped(self):
        self.transcribe_both()
        (self.archive.root / self.load(HELLO)["audio"]["relative_path"]).unlink()
        code, out, _ = self.reading(HELLO, WORLD)
        self.assertEqual(code, 1)
        self.assertIn(f"{HELLO}  skipped  (Original missing or unreadable)", out)
        self.assertTrue((self.folder / f"{WORLD}.html").exists())

    def test_unknown_id_and_damaged_sidecar_are_skipped(self):
        self.transcribe_both()
        self.path(WORLD).write_text("{not json", encoding="utf-8")
        code, out, _ = self.reading("rec-nope", WORLD, HELLO)
        self.assertEqual(code, 1)
        self.assertIn("rec-nope  skipped  (no such Record)", out)
        self.assertIn(f"{WORLD}  skipped", out)
        self.assertTrue((self.folder / f"{HELLO}.html").exists())

    def test_when_nothing_can_be_shown_an_earlier_run_stays(self):
        self.transcribe_both()
        self.reading(HELLO)
        before = self.snapshot(self.folder)
        code, out, _ = self.reading("rec-nope")
        self.assertEqual(code, 1)
        self.assertIn("No page written.", out)
        self.assertEqual(self.snapshot(self.folder), before)

    def test_a_failed_copy_leaves_no_partial_audio_file(self):
        self.transcribe_both()
        with mock.patch("os.replace", side_effect=OSError(28, "No space left on device")):
            code, out, _ = self.reading(HELLO)
        self.assertEqual(code, 1)
        self.assertIn("audio copy failed", out)
        self.assertEqual(list((self.folder / "audio").iterdir()), [])


class ReadingFolderTests(ReadingBase):
    def test_a_new_run_replaces_its_own_files_and_leaves_others(self):
        self.transcribe_both()
        self.reading(HELLO, WORLD)
        (self.folder / "my-notes.txt").write_text("keep", encoding="utf-8")
        self.reading(HELLO)
        self.assertFalse((self.folder / f"{WORLD}.html").exists())
        self.assertFalse((self.folder / "audio" / f"{WORLD}.mp3").exists())
        self.assertEqual((self.folder / "my-notes.txt").read_text(encoding="utf-8"), "keep")
        self.assertNotIn(WORLD, (self.folder / "index.html").read_text(encoding="utf-8"))

    def test_clean_deletes_only_the_reading_folder(self):
        self.transcribe_both()
        self.reading(HELLO)
        (self.state / "benchmarks").mkdir()
        (self.state / "benchmarks" / "report.md").write_text("keep", encoding="utf-8")
        before = self.snapshot(self.archive.root)
        code, out, _ = self.reading("--clean")
        self.assertEqual(code, 0)
        self.assertIn("deleted", out)
        self.assertFalse(self.folder.exists())
        self.assertTrue((self.state / "benchmarks" / "report.md").exists())
        self.assertEqual(self.snapshot(self.archive.root), before)
        code, out, _ = self.reading("--clean")
        self.assertEqual((code, out.strip()), (0, "no reading folder"))

    def test_clean_does_not_need_an_archive_and_takes_no_selection(self):
        code, out, _ = self.run_cli("reading", "--clean")
        self.assertEqual(code, 0)
        code, _, err = self.reading("--clean", "--all")
        self.assertEqual(code, 2)
        self.assertIn("--clean takes no", err)

    def test_clean_refuses_a_symbolic_link(self):
        target = self.tmp / "elsewhere"
        target.mkdir()
        (target / "keep.txt").write_text("keep", encoding="utf-8")
        self.state.mkdir(parents=True, exist_ok=True)
        self.folder.symlink_to(target)
        code, _, err = self.run_cli("reading", "--clean")
        self.assertEqual(code, 2)
        self.assertIn("symbolic link", err)
        self.assertTrue((target / "keep.txt").exists())

    def test_a_state_root_inside_the_archive_root_is_refused(self):
        self.transcribe_both()
        with mock.patch.dict(os.environ, {"VOICE_ARCHIVE_STATE": str(self.archive.root / "state")}):
            code, _, err = self.reading(HELLO)
        self.assertEqual(code, 2)
        self.assertIn("inside the Archive root", err)
        self.assertFalse((self.archive.root / "state").exists())


class ReadingSelectionTests(ReadingBase):
    def test_no_selector_or_two_selectors_is_a_usage_error(self):
        for args in ((), (HELLO, "--all"), ("--all", "--sample", "1"), (HELLO, "--sample", "1")):
            with self.subTest(args=args):
                code, _, err = self.reading(*args)
                self.assertEqual(code, 2)
                self.assertIn("choose one of", err)
        self.assertFalse(self.folder.exists())

    def test_all_selects_every_record(self):
        self.transcribe_both()
        code, out, _ = self.reading("--all")
        self.assertEqual(code, 0)
        self.assertIn("2 page(s) written", out)

    def test_sample_is_repeatable_and_depends_on_the_seed(self):
        self.transcribe_both()
        picks = {}
        for seed in range(12):
            first = reading.select(self.archive, [], False, 1, seed)
            self.assertEqual(first, reading.select(self.archive, [], False, 1, seed))
            picks[seed] = first[0]
        self.assertEqual(set(picks.values()), {HELLO, WORLD})  # some seed picks each Record
        self.assertEqual(len(reading.select(self.archive, [], False, 5, 0)), 2)  # more than exist: all

    def test_sample_only_picks_records_with_a_transcription(self):
        self.run_ids(asr.DummyBackend(script={SHA_HELLO: SEGS}), [HELLO])
        for seed in range(8):
            self.assertEqual(reading.select(self.archive, [], False, 1, seed), [HELLO])

    def test_duplicate_ids_give_one_page(self):
        self.transcribe_both()
        code, out, _ = self.reading(HELLO, HELLO)
        self.assertEqual(code, 0)
        self.assertEqual(out.count("page written"), 1)

    def test_clock(self):
        for seconds, text in ((0, "0:00"), (59.9, "0:59"), (61, "1:01"), (3599, "59:59"), (3600, "1:00:00"),
                              (3725, "1:02:05"), (-3, "0:00")):
            with self.subTest(seconds=seconds):
                self.assertEqual(reading.clock(seconds), text)


class ReadingWslTests(ReadingBase):
    def test_unc_path_preserves_unicode_and_spaces(self):
        page = self.tmp / "Ääni Praha" / "červen.html"
        with mock.patch.dict(os.environ, {"WSL_DISTRO_NAME": "Ubuntu-24.04"}):
            expected = "\\\\wsl.localhost\\Ubuntu-24.04\\" + "\\".join(self.tmp.parts[1:])
            self.assertEqual(reading.windows_path(page), expected + "\\Ääni Praha\\červen.html")

    def test_windows_path_only_under_wsl(self):
        self.transcribe_both()
        with mock.patch.dict(os.environ, {"WSL_DISTRO_NAME": "Ubuntu"}):
            code, out, _ = self.reading(HELLO)
        self.assertIn("Windows path: \\\\wsl.localhost\\Ubuntu\\", out)
        with mock.patch.dict(os.environ):
            os.environ.pop("WSL_DISTRO_NAME", None)
            _, out, _ = self.reading(HELLO)
        self.assertNotIn("Windows path", out)
