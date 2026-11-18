"""correct and show (ADR 0004) with the dummy backend. Synthetic data only."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import textwrap
from pathlib import Path
from unittest import mock

from voice_archive import asr, correct, records
from voice_archive.archive import ArchiveError, writer_lock

from .test_transcribe import HELLO, MARKER, SEGS, SEGS_B, WORLD, TranscribeBase

NEW_TEXT = "Korjattu teksti Virtanen"


class CorrectBase(TranscribeBase):
    def setUp(self):
        super().setUp()
        self.pending(asr.DummyBackend(default=SEGS))
        self.raw = self.load(HELLO)["transcriptions"][0]["text"]

    def correct(self, rec_id=HELLO, text=NEW_TEXT, **kwargs):
        based_on, shown = correct.prepare(self.archive, rec_id)
        return correct.add_correction(self.archive, rec_id, based_on, shown, text, **kwargs)


class CorrectTests(CorrectBase):
    def test_correction_added_and_raw_text_kept(self):
        before = self.load(HELLO)
        out = self.correct(note="nimi")
        self.assertEqual(out.status, "added")
        after = self.load(HELLO)
        self.assertEqual(after["transcriptions"], before["transcriptions"])
        self.assertEqual(after["transcriptions"][0]["text"], self.raw)
        (entry,) = after["corrections"]
        self.assertEqual((entry["text"], entry["note"], entry["based_on"]), (NEW_TEXT, "nimi", before["transcriptions"][0]["id"]))
        self.assertEqual(entry["id"], out.correction_id)

    def test_second_correction_is_based_on_the_first(self):
        first = self.correct()
        self.correct(text="Toinen korjaus")
        record = self.load(HELLO)
        self.assertEqual(record["corrections"][1]["based_on"], first.correction_id)
        self.assertEqual(len(record["corrections"]), 2)
        self.assertEqual(correct.current_version(record)["text"], "Toinen korjaus")

    def test_empty_and_unchanged_add_nothing(self):
        before = self.path(HELLO).read_bytes()
        log = self.changes()
        for text in ("", "  \n ", self.raw, self.raw + "\n"):
            self.assertEqual(self.correct(text=text).status, "unchanged")
        self.assertEqual(self.path(HELLO).read_bytes(), before)
        self.assertEqual(self.changes(), log)

    def test_text_equal_to_the_current_correction_adds_nothing(self):
        self.correct()
        self.assertEqual(self.correct(text=NEW_TEXT).status, "unchanged")
        self.assertEqual(len(self.load(HELLO)["corrections"]), 1)

    def test_no_transcription_means_nothing_to_correct(self):
        with self.assertRaises(ArchiveError):
            self.prepare_pending()

    def prepare_pending(self):
        record = self.load(HELLO)
        record["transcriptions"], record["corrections"] = [], []
        record["processing"]["transcription"] = "pending"
        self.save(record)
        correct.prepare(self.archive, HELLO)

    def test_unknown_record_and_unknown_based_on(self):
        with self.assertRaises(ArchiveError):
            correct.prepare(self.archive, "rec-0000000000000000")
        before = self.path(HELLO).read_bytes()
        with self.assertRaises(ArchiveError):
            correct.add_correction(self.archive, HELLO, "tr-nope", "x", "y")
        self.assertEqual(self.path(HELLO).read_bytes(), before)

    def test_change_log_has_ids_and_count_but_no_text(self):
        self.correct()
        last = json.loads(self.changes().splitlines()[-1])
        self.assertEqual((last["command"], last["record"], last["chars"]), ("correct", HELLO, len(NEW_TEXT)))
        self.assertNotIn("Virtanen", self.changes())
        self.assertNotIn(MARKER, self.changes())

    def test_lock_held_too_long_means_nothing_written(self):
        before = self.path(HELLO).read_bytes()
        with writer_lock(self.archive):
            with self.assertRaises(ArchiveError):
                self.correct(lock_wait=0)
        self.assertEqual(self.path(HELLO).read_bytes(), before)

    def test_correction_waits_for_the_lock(self):
        """The edit must not be dropped when `backup` or `import` holds the lock for a moment."""
        held = writer_lock(self.archive)
        held.__enter__()
        notices = []
        out = self.correct(lock_wait=30, sleep=lambda s: held.__exit__(None, None, None), notice=notices.append)
        self.assertEqual(out.status, "added")
        self.assertEqual([c["text"] for c in self.load(HELLO)["corrections"]], [NEW_TEXT])
        self.assertEqual(len(notices), 1)

    def test_transcription_arriving_during_an_edit_gets_a_note(self):
        """F5: the Correction is newer than the new Transcription but based on the older one."""
        based_on, shown = correct.prepare(self.archive, HELLO)
        self.run_ids(asr.DummyBackend(default=SEGS_B), [HELLO], again=True)
        with mock.patch.object(correct, "_now", return_value="2099-01-01T00:00:00+02:00"):  # clearly later than T2
            correct.add_correction(self.archive, HELLO, based_on, shown, NEW_TEXT)
        record = self.load(HELLO)
        self.assertEqual(correct.newer_transcriptions(record), 1)
        self.assertIn("1 Transcription(s) are newer", "\n".join(correct.show_text(self.archive, HELLO)))

    def test_a_correction_on_the_newest_transcription_has_no_note(self):
        self.run_ids(asr.DummyBackend(default=SEGS_B), [HELLO], again=True)
        self.correct()  # based on the newest Transcription
        self.assertEqual(correct.newer_transcriptions(self.load(HELLO)), 0)

    def test_correction_made_while_editing_is_not_lost_and_base_is_what_was_shown(self):
        based_on, shown = correct.prepare(self.archive, HELLO)
        other = correct.add_correction(self.archive, HELLO, based_on, shown, "Toinen ehti ensin")
        late = correct.add_correction(self.archive, HELLO, based_on, shown, "Myöhäinen")
        record = self.load(HELLO)
        self.assertEqual([c["id"] for c in record["corrections"]], [other.correction_id, late.correction_id])
        self.assertEqual(record["corrections"][1]["based_on"], based_on)

    def test_new_transcription_does_not_replace_a_correction(self):
        self.correct()
        self.run_ids(asr.DummyBackend(default=SEGS_B), [HELLO], again=True)
        record = self.load(HELLO)
        self.assertEqual(len(record["transcriptions"]), 2)
        self.assertEqual(correct.current_version(record)["text"], NEW_TEXT)
        self.assertEqual(correct.newer_transcriptions(record), 1)
        self.assertIn("1 Transcription(s) are newer", "\n".join(correct.show_text(self.archive, HELLO)))

    def test_old_schema_refused(self):
        record = self.load(HELLO)
        record["schema_version"] = 2
        self.save(record)
        with self.assertRaises(ArchiveError):
            correct.prepare(self.archive, HELLO)

    def test_validation_rejects_bad_corrections(self):
        self.correct()
        for mutate in (lambda c: c.pop("note"), lambda c: c.update(based_on="tr-nope"),
                       lambda c: c.update(text=5), lambda c: c.update(based_on=c["id"])):
            record = self.load(HELLO)
            mutate(record["corrections"][0])
            with self.assertRaises(records.RecordError):
                records.validate_record(record)

    def test_audio_and_other_record_untouched(self):
        other = self.path(WORLD).read_bytes()
        originals = self.snapshot(self.root / "originals")
        self.correct()
        self.assertEqual(self.path(WORLD).read_bytes(), other)
        self.assertEqual(self.snapshot(self.root / "originals"), originals)


class EditorTests(CorrectBase):
    def test_editor_gets_current_text_in_a_mode_600_file_that_is_deleted(self):
        seen = {}
        script = self.tmp / "ed.py"
        script.write_text(
            "import sys, os, stat, json\n"
            "p = sys.argv[1]\n"
            "seen = {'mode': stat.S_IMODE(os.stat(p).st_mode), 'text': open(p, encoding='utf-8').read(), 'p': p}\n"
            f"json.dump(seen, open({str(self.tmp / 'seen.json')!r}, 'w'))\n"
            "open(p, 'w', encoding='utf-8').write('Muokattu editorissa\\n')\n")
        text = correct.edit_in_editor(self.raw, editor=f"{sys.executable} {script}")
        seen = json.loads((self.tmp / "seen.json").read_text())
        self.assertEqual(seen["mode"], 0o600)
        self.assertEqual(seen["text"], self.raw + "\n")
        self.assertEqual(text.strip(), "Muokattu editorissa")
        self.assertFalse(os.path.exists(seen["p"]))
        self.assertEqual(stat.S_IMODE((self.state / "tmp").stat().st_mode), 0o700)

    def test_editor_failure_adds_nothing_and_deletes_the_file(self):
        with self.assertRaises(ArchiveError):
            correct.edit_in_editor(self.raw, editor="false")
        self.assertEqual(list((self.state / "tmp").iterdir()), [])

    def test_existing_tmp_folder_is_tightened_to_700(self):
        (self.state / "tmp").mkdir(parents=True, exist_ok=True)
        os.chmod(self.state / "tmp", 0o755)
        correct.edit_in_editor(self.raw, editor="true", notice=lambda m: None)
        self.assertEqual(stat.S_IMODE((self.state / "tmp").stat().st_mode), 0o700)

    def test_editor_that_returns_at_once_without_a_change_gets_a_hint(self):
        """F2 (b): `code` without --wait exits 0 at once; the edit would be lost without a word."""
        notices = []
        correct.edit_in_editor(self.raw, editor="true", notice=notices.append)
        self.assertEqual(len(notices), 1)
        self.assertIn("--wait", notices[0])

    def test_no_hint_when_the_text_changed(self):
        script = self.tmp / "ed.py"
        script.write_text("import sys\nopen(sys.argv[1], 'w', encoding='utf-8').write('Muutettu\\n')\n")
        notices = []
        correct.edit_in_editor(self.raw, editor=f"{sys.executable} {script}", notice=notices.append)
        self.assertEqual(notices, [])

    def test_hangup_during_the_edit_still_deletes_the_file(self):
        """F2 (a): a closed terminal sends SIGHUP; Python ended without running `finally`."""
        editor = self.tmp / "hup.py"
        editor.write_text("import os, signal, time\nos.kill(os.getppid(), signal.SIGHUP)\ntime.sleep(30)\n")
        code = textwrap.dedent(f"""
            import sys
            from voice_archive import correct
            correct.edit_in_editor("text", editor={f"{sys.executable} {editor}"!r})
        """)
        repo = Path(__file__).resolve().parent.parent
        env = {**os.environ, "VOICE_ARCHIVE_STATE": str(self.state), "PYTHONPATH": str(repo / "src")}
        result = subprocess.run([sys.executable, "-c", code], env=env, cwd=self.tmp, timeout=60,
                                capture_output=True)
        self.assertEqual(result.returncode, 129, result.stderr)
        self.assertEqual(list((self.state / "tmp").iterdir()), [])

    def test_old_edit_files_are_listed(self):
        self.assertEqual(correct.old_edit_files(), [])
        (self.state / "tmp").mkdir(parents=True, exist_ok=True)
        old = self.state / "tmp" / "correct-old.txt"
        old.write_text("x")
        self.assertEqual(correct.old_edit_files(), [old])

    def test_rescue_copy_is_mode_600_in_a_700_folder(self):
        path = correct.rescue_copy("Pelastettu teksti")
        self.assertEqual(path.read_text(encoding="utf-8"), "Pelastettu teksti")
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(path.parent.stat().st_mode), 0o700)

    def test_no_editor_set(self):
        with mock.patch.dict(os.environ, clear=False) as env:
            env.pop("VISUAL", None)
            env.pop("EDITOR", None)
            with self.assertRaises(ArchiveError):
                correct.edit_in_editor(self.raw)


class ShowAndCliTests(CorrectBase):
    def cli(self, *args):
        return self.run_cli(*args[:1], "--archive", str(self.root), *args[1:])

    def test_show_prints_text_and_versions_and_changes_nothing(self):
        self.correct()
        before = self.snapshot(self.root)
        code, out, _ = self.cli("show", HELLO)
        self.assertEqual(code, 0)
        self.assertIn(NEW_TEXT, out)
        self.assertNotIn(self.raw, out)
        self.assertIn("versions:", out)
        self.assertEqual(self.snapshot(self.root), before)

    def test_a_glob_id_never_selects_a_record(self):
        """F4: `correct 'rec-?*'` and `show 'rec-*'` acted on the first Record."""
        path = self.tmp / "new.txt"
        path.write_text(NEW_TEXT, encoding="utf-8")
        before, log_before = self.snapshot(self.root), self.changes()
        for bad in ("rec-*", "rec-?*"):
            for args in (("correct", bad, "--from-file", str(path)), ("show", bad)):
                with self.subTest(args=args):
                    code, out, err = self.cli(*args)
                    self.assertEqual(code, 2)
                    self.assertNotIn(self.raw, out)
        self.assertEqual(self.snapshot(self.root), before)
        self.assertEqual(self.changes(), log_before)

    def test_show_all_labels_machine_caption(self):
        self.correct()
        _, out, _ = self.cli("show", HELLO, "--all")
        self.assertIn(self.raw, out)
        self.assertIn("Transcription (machine caption)", out)
        self.assertIn(NEW_TEXT, out)

    def test_show_without_transcription(self):
        record = self.load(HELLO)
        record["transcriptions"], record["corrections"] = [], []
        record["processing"]["transcription"] = "pending"
        self.save(record)
        code, out, _ = self.cli("show", HELLO)
        self.assertEqual(code, 0)
        self.assertIn("no Transcription yet", out)

    def test_show_unknown_record(self):
        code, _, err = self.cli("show", "rec-0000000000000000")
        self.assertEqual(code, 2)
        self.assertIn("no such Record", err)

    def test_correct_cli_prints_no_text(self):
        f = self.tmp / "new.txt"
        f.write_text(NEW_TEXT + "\n", encoding="utf-8")
        code, out, _ = self.cli("correct", HELLO, "--from-file", str(f), "--note", "x")
        self.assertEqual(code, 0)
        self.assertIn("added", out)
        self.assertNotIn("Virtanen", out)
        self.assertNotIn(MARKER, out)
        self.assertEqual(self.load(HELLO)["corrections"][0]["note"], "x")

    def test_correct_cli_unchanged_file_adds_nothing(self):
        f = self.tmp / "same.txt"
        f.write_text(self.raw, encoding="utf-8")
        code, out, _ = self.cli("correct", HELLO, "--from-file", str(f))
        self.assertEqual(code, 0)
        self.assertIn("nothing added", out)
        self.assertEqual(self.load(HELLO)["corrections"], [])

    def editor_writing(self, text):
        script = self.tmp / "ed-cli.py"
        script.write_text(f"import sys\nopen(sys.argv[1], 'w', encoding='utf-8').write({text!r})\n")
        return mock.patch.dict(os.environ, {"EDITOR": f"{sys.executable} {script}"})

    def test_correct_cli_keeps_the_text_when_the_lock_stays_held(self):
        """The edited text was deleted with the temp file and the lock error ended the run."""
        before = self.path(HELLO).read_bytes()
        with self.editor_writing(NEW_TEXT), mock.patch.object(correct, "LOCK_WAIT_SECONDS", 0):
            with writer_lock(self.archive):
                code, out, err = self.cli("correct", HELLO)
        self.assertEqual(code, 2)
        self.assertEqual(self.path(HELLO).read_bytes(), before)
        (saved,) = (self.state / "tmp").glob("correct-rescue-*.txt")
        self.assertEqual(saved.read_text(encoding="utf-8"), NEW_TEXT)
        self.assertEqual(stat.S_IMODE(saved.stat().st_mode), 0o600)
        self.assertIn(str(saved), err)
        self.assertEqual([p.name for p in (self.state / "tmp").glob("correct-*.txt")], [saved.name])
        # the rescue copy can be added later
        code, _, _ = self.cli("correct", HELLO, "--from-file", str(saved))
        self.assertEqual(code, 0)
        self.assertEqual(self.load(HELLO)["corrections"][0]["text"], NEW_TEXT)

    def test_correct_cli_warns_about_old_edit_files(self):
        (self.state / "tmp").mkdir(parents=True, exist_ok=True)
        (self.state / "tmp" / "correct-old.txt").write_text("x")
        with self.editor_writing(NEW_TEXT):
            code, out, err = self.cli("correct", HELLO)
        self.assertEqual(code, 0)
        self.assertIn("1 old file(s)", err)
        self.assertNotIn("Virtanen", out + err)

    def test_correct_cli_missing_file(self):
        code, _, err = self.cli("correct", HELLO, "--from-file", str(self.tmp / "nope.txt"))
        self.assertEqual(code, 2)
        self.assertEqual(self.load(HELLO)["corrections"], [])

    def test_correct_survives_migrate_and_transcribe_again(self):
        self.correct()
        code, _, _ = self.run_cli("migrate", "--archive", str(self.root), "--no-timeline")
        self.assertEqual(code, 0)
        self.run_ids(asr.DummyBackend(default=SEGS_B), [HELLO], again=True)
        self.assertEqual(self.load(HELLO)["corrections"][0]["text"], NEW_TEXT)


class ReadAgainTests(CorrectBase):
    def test_correction_made_during_asr_is_kept_by_transcribe_again(self):
        def correct_meanwhile(_audio):
            self.correct(text="Ehdin ensin")
        self.run_ids(asr.DummyBackend(default=SEGS_B, on_transcribe=correct_meanwhile), [HELLO], again=True)
        record = self.load(HELLO)
        self.assertEqual([c["text"] for c in record["corrections"]], ["Ehdin ensin"])
        self.assertEqual(len(record["transcriptions"]), 2)
