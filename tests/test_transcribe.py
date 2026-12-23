"""transcribe (ADR 0004) with the dummy backend. Synthetic audio bytes only; no model, no network."""

from __future__ import annotations

import contextlib
import fcntl
import json
from datetime import datetime
from unittest import mock

from voice_archive import asr, importer, records, transcribe
from voice_archive.archive import ArchiveError, writer_lock

from .base import EET, SHA_HELLO, SHA_WORLD, ArchiveTestCase

LATE = datetime(2026, 11, 20, 12, 0, 0, tzinfo=EET)
HELLO = "rec-" + SHA_HELLO[:16]
WORLD = "rec-" + SHA_WORLD[:16]
MARKER = "Kumpulainen"  # a word that must never reach stdout or the change log
SEGS = [asr.Segment(0.0, 1.5, f" Hei {MARKER} ", -0.25, 0.01), asr.Segment(1.5, 2.0, " kolme", None, None)]
SEGS_B = [asr.Segment(0.0, 2.0, "toinen versio", -0.5, 0.2)]


class TranscribeBase(ArchiveTestCase):
    def setUp(self):
        super().setUp()
        self.make("a.mp3", b"hello")
        self.make("b.mp3", b"world")
        importer.import_folder(self.archive, self.src, now=LATE)
        self.lines: list[str] = []

    def path(self, rec_id):
        return records.find_record_path(self.archive, rec_id)

    def load(self, rec_id):
        return json.loads(self.path(rec_id).read_text(encoding="utf-8"))

    def save(self, record):
        self.path(record["id"]).write_text(json.dumps(record), encoding="utf-8")

    def changes(self) -> str:
        log = self.root / "history" / "changes.jsonl"
        return log.read_text(encoding="utf-8") if log.exists() else ""

    def run_ids(self, backend, ids, again=False, **kwargs):
        kwargs.setdefault("lock_wait", 0)
        kwargs.setdefault("sleep", lambda s: None)
        return transcribe.transcribe_records(self.archive, backend, ids, again, notice=self.lines.append, **kwargs)

    def pending(self, backend, **kwargs):
        return self.run_ids(backend, transcribe.select_pending(self.archive), **kwargs)


class TranscribeTests(TranscribeBase):
    # --- success

    def test_pending_adds_entry_and_sets_done(self):
        out = self.pending(asr.DummyBackend(script={SHA_HELLO: SEGS, SHA_WORLD: []}))
        self.assertEqual([(o.record_id, o.status, o.segments) for o in out], [(HELLO, "done", 2), (WORLD, "done", 0)])
        record = self.load(HELLO)
        self.assertEqual(record["processing"], {"transcription": "done", "items": "pending"})
        [entry] = record["transcriptions"]
        self.assertNotIn("ctranslate2_version", entry)
        self.assertEqual(entry["audio_sha256"], SHA_HELLO)
        self.assertEqual((entry["engine"], entry["model"], entry["device"]), ("dummy", "dummy-model", "cpu"))
        self.assertEqual(entry["text"], f"Hei {MARKER} kolme")
        self.assertEqual(entry["segments"][1], {"start": 1.5, "end": 2.0, "text": " kolme",
                                                "avg_logprob": None, "no_speech_prob": None})
        self.assertIn('"avg_logprob": null', self.path(HELLO).read_text(encoding="utf-8"))
        self.assertNotIn("confidence", json.dumps(entry))
        self.assertEqual(record["corrections"], [])

    def test_entry_stores_the_language_the_engine_reports_not_the_setting(self):
        backend = asr.DummyBackend(script={SHA_HELLO: SEGS, SHA_WORLD: []})
        backend.settings = {**backend.settings, "language": "auto"}
        backend.last_language = ("cs", 0.91)  # the setting says auto; the engine detected cs
        self.pending(backend)
        [entry] = self.load(HELLO)["transcriptions"]
        self.assertEqual(entry["language"], "cs")
        self.assertEqual(entry["settings"]["language"], "auto")
        self.assertNotIn("0.91", json.dumps(entry))  # no probability in the entry

    def test_entry_has_no_language_when_the_engine_reports_none(self):
        self.pending(asr.DummyBackend(script={SHA_HELLO: SEGS, SHA_WORLD: []}))
        [entry] = self.load(HELLO)["transcriptions"]
        self.assertNotIn("language", entry)

    def test_silence_is_done_with_empty_text(self):
        self.pending(asr.DummyBackend(script={SHA_HELLO: [], SHA_WORLD: []}))
        record = self.load(WORLD)
        self.assertEqual(record["processing"]["transcription"], "done")
        self.assertEqual((record["transcriptions"][0]["text"], record["transcriptions"][0]["segments"]), ("", []))

    def test_limit(self):
        self.assertEqual(transcribe.select_pending(self.archive, limit=1), [HELLO])

    # --- never replace

    def test_pending_never_touches_done(self):
        self.pending(asr.DummyBackend(default=SEGS))
        before = self.path(HELLO).read_bytes()
        self.assertEqual(transcribe.select_pending(self.archive, retry_failed=True), [])
        backend = asr.DummyBackend(default=SEGS_B)
        out = self.run_ids(backend, [HELLO])
        self.assertEqual(out[0].status, "skipped")
        self.assertEqual(backend.calls, [])
        self.assertEqual(self.path(HELLO).read_bytes(), before)

    def test_again_appends_and_keeps_older(self):
        self.pending(asr.DummyBackend(default=SEGS))
        first = self.load(HELLO)["transcriptions"][0]
        self.run_ids(asr.DummyBackend(default=SEGS_B, model="other-model"), [HELLO], again=True)
        entries = self.load(HELLO)["transcriptions"]
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0], first)
        self.assertEqual((entries[1]["model"], entries[1]["text"]), ("other-model", "toinen versio"))
        self.assertNotEqual(entries[0]["id"], entries[1]["id"])

    def test_again_keeps_correction(self):
        self.pending(asr.DummyBackend(default=SEGS))
        record = self.load(HELLO)
        correction = {"id": "co-1", "created_at": "2026-11-21T10:00:00+02:00",
                      "based_on": record["transcriptions"][0]["id"], "text": "korjattu", "note": ""}
        record["corrections"].append(correction)
        self.save(record)
        self.run_ids(asr.DummyBackend(default=SEGS_B), [HELLO], again=True)
        self.assertEqual(self.load(HELLO)["corrections"], [correction])

    # --- failure

    def test_failure_sets_failed_and_adds_no_entry(self):
        out = self.pending(asr.DummyBackend(script={SHA_HELLO: asr.AsrError("decoder broke")}, default=SEGS))
        self.assertEqual([o.status for o in out], ["failed", "done"])
        record = self.load(HELLO)
        self.assertEqual(record["processing"]["transcription"], "failed")
        self.assertEqual(record["transcriptions"], [])
        error = record["processing"]["transcription_error"]
        self.assertEqual((error["message"], error["model"]), ("AsrError: decoder broke", "dummy-model"))
        self.assertEqual(transcribe.select_pending(self.archive), [])
        self.assertEqual(transcribe.select_pending(self.archive, retry_failed=True), [HELLO])
        self.run_ids(asr.DummyBackend(default=SEGS), [HELLO])
        self.assertEqual(self.load(HELLO)["processing"], {"transcription": "done", "items": "pending"})

    def test_failed_again_keeps_done(self):
        self.pending(asr.DummyBackend(default=SEGS))
        before = self.path(HELLO).read_bytes()
        out = self.run_ids(asr.DummyBackend(default=[], script={SHA_HELLO: RuntimeError("cuda")}), [HELLO], again=True)
        self.assertEqual(out[0].status, "failed")
        self.assertEqual(self.path(HELLO).read_bytes(), before)

    def test_interrupt_leaves_record_as_it_was(self):
        before, log = self.path(HELLO).read_bytes(), self.changes()
        with self.assertRaises(KeyboardInterrupt):
            self.pending(asr.DummyBackend(script={SHA_HELLO: KeyboardInterrupt()}))
        self.assertEqual(self.path(HELLO).read_bytes(), before)
        self.assertEqual(self.changes(), log)

    # --- hash check

    def test_hash_mismatch_same_size_is_skipped(self):
        original = self.root / self.load(HELLO)["audio"]["relative_path"]
        original.chmod(0o644)
        original.write_bytes(b"jello")  # same size, different bytes
        before = self.path(HELLO).read_bytes()
        backend = asr.DummyBackend(default=SEGS)
        out = self.run_ids(backend, [HELLO])
        self.assertEqual(out[0].status, "error")
        self.assertIn("hash", out[0].detail)
        self.assertEqual(backend.calls, [])
        self.assertEqual(self.path(HELLO).read_bytes(), before)

    def test_missing_original_is_skipped(self):
        (self.root / self.load(HELLO)["audio"]["relative_path"]).unlink()
        before = self.path(HELLO).read_bytes()
        out = self.run_ids(asr.DummyBackend(default=SEGS), [HELLO])
        self.assertEqual(out[0].status, "error")
        self.assertEqual(self.path(HELLO).read_bytes(), before)

    # --- lock and re-read

    def test_lock_is_free_during_asr(self):
        def take_lock(_audio):
            with writer_lock(self.archive):
                pass  # would raise ArchiveError if transcribe held the lock
        out = self.run_ids(asr.DummyBackend(default=SEGS, on_transcribe=take_lock), [HELLO])
        self.assertEqual(out[0].status, "done")

    def test_lock_is_held_during_write(self):
        real = transcribe.atomic_write_bytes
        held = []

        def check(path, data):
            with open(self.root / ".lock", "a+b") as handle:
                try:
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    held.append(False)
                except BlockingIOError:
                    held.append(True)
            real(path, data)
        with mock.patch.object(transcribe, "atomic_write_bytes", check):
            self.pending(asr.DummyBackend(script={SHA_HELLO: SEGS, SHA_WORLD: asr.AsrError("x")}))
        self.assertEqual(held, [True, True])

    def test_record_is_read_again_before_write(self):
        def add_correction(_audio):
            record = self.load(HELLO)
            record["sources"].append(dict(record["sources"][0], source_filename="copy.mp3"))
            self.save(record)
        self.run_ids(asr.DummyBackend(default=SEGS, on_transcribe=add_correction), [HELLO])
        record = self.load(HELLO)
        self.assertEqual(len(record["sources"]), 2)
        self.assertEqual(len(record["transcriptions"]), 1)

    def test_pending_done_meanwhile_gets_no_second_entry(self):
        other = asr.DummyBackend(default=SEGS_B)

        def other_run(_audio):
            self.run_ids(other, [HELLO])
        self.run_ids(asr.DummyBackend(default=SEGS, on_transcribe=other_run), [HELLO])
        entries = self.load(HELLO)["transcriptions"]
        self.assertEqual([e["text"] for e in entries], ["toinen versio"])

    def test_lock_timeout_drops_result_and_leaves_pending(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        before = self.path(HELLO).read_bytes()
        out = self.run_ids(asr.DummyBackend(default=SEGS, on_transcribe=lambda a: stack.enter_context(
            writer_lock(self.archive))), [HELLO])
        self.assertEqual(out[0].status, "error")
        self.assertIn("lock", out[0].detail)
        self.assertEqual(self.path(HELLO).read_bytes(), before)

    def test_lock_wait_then_write(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        out = self.run_ids(asr.DummyBackend(default=SEGS, on_transcribe=lambda a: stack.enter_context(
            writer_lock(self.archive))), [HELLO], lock_wait=60, sleep=lambda s: stack.close())
        self.assertEqual(out[0].status, "done")
        self.assertIn("waiting for the archive lock", "\n".join(self.lines))

    # --- output and robustness

    def test_no_text_in_output_or_change_log(self):
        self.pending(asr.DummyBackend(default=SEGS))
        self.run_ids(asr.DummyBackend(default=SEGS), [HELLO], again=True)
        self.assertTrue(self.lines)
        self.assertNotIn(MARKER, "\n".join(self.lines))
        self.assertNotIn(MARKER, self.changes())
        self.assertIn('"command": "transcribe"', self.changes())

    def test_bad_sidecar_does_not_stop_the_run(self):
        self.path(HELLO).write_text("{broken", encoding="utf-8")
        out = self.run_ids(asr.DummyBackend(default=SEGS), [HELLO, WORLD])
        self.assertEqual([o.status for o in out], ["error", "done"])

    def test_unreadable_sidecar_is_selected_and_reported(self):
        self.path(HELLO).write_text("{broken", encoding="utf-8")
        self.assertEqual(transcribe.select_pending(self.archive), [HELLO, WORLD])
        self.assertEqual([o.status for o in self.pending(asr.DummyBackend(default=SEGS))], ["error", "done"])

    def test_write_error_is_reported_and_run_continues(self):
        real = transcribe.atomic_write_bytes
        def fail_hello(path, data):
            if path.stem == HELLO:
                raise OSError("disk full")
            real(path, data)
        before = self.path(HELLO).read_bytes()
        with mock.patch.object(transcribe, "atomic_write_bytes", fail_hello):
            out = self.pending(asr.DummyBackend(default=SEGS))
        self.assertEqual([o.status for o in out], ["error", "done"])
        self.assertIn("disk full", out[0].detail)
        self.assertEqual(self.path(HELLO).read_bytes(), before)

    def test_old_schema_refused(self):
        record = self.load(HELLO)
        record["schema_version"] = 2
        record["processing"]["preservation"] = "local-only"
        self.save(record)
        with self.assertRaises(ArchiveError):
            self.pending(asr.DummyBackend(default=SEGS))
        self.assertEqual(self.load(WORLD)["transcriptions"], [])


class TranscriptionValidationTests(TranscribeBase):
    def test_pending_with_entry_is_invalid(self):
        self.pending(asr.DummyBackend(default=SEGS))
        record = self.load(HELLO)
        record["processing"]["transcription"] = "pending"
        with self.assertRaises(records.RecordError):
            records.validate_record(record)

    def test_entry_missing_field_is_invalid(self):
        self.pending(asr.DummyBackend(default=SEGS))
        record = self.load(HELLO)
        del record["transcriptions"][0]["audio_sha256"]
        with self.assertRaises(records.RecordError):
            records.validate_record(record)

    def test_entry_for_other_audio_is_invalid(self):
        self.pending(asr.DummyBackend(default=SEGS))
        record = self.load(HELLO)
        record["transcriptions"][0]["audio_sha256"] = SHA_WORLD
        with self.assertRaises(records.RecordError):
            records.validate_record(record)


class TranscribeCliTests(TranscribeBase):
    def cli(self, backend, *args):
        with mock.patch("voice_archive.cli._make_backend", return_value=backend):
            return self.run_cli("transcribe", "--archive", str(self.root), *args)

    def test_no_model_stops_and_no_dummy_fallback(self):
        code, out, err = self.run_cli("transcribe", "--archive", str(self.root), "--pending")
        self.assertEqual(code, 2)
        self.assertIn("missing: model.bin", err)
        self.assertIn("hf download", err)
        self.assertEqual(self.load(HELLO)["transcriptions"], [])

    def test_again_with_a_glob_id_changes_nothing(self):
        """F4: `--again 'rec-*'` transcribed the first Record and logged the pattern as the id."""
        before, log_before = self.snapshot(self.root), self.changes()
        for bad in ("rec-*", "rec-?*"):
            with self.subTest(bad=bad):
                code, out, err = self.cli(asr.DummyBackend(default=SEGS), "--again", bad)
                self.assertNotEqual(code, 0)
        self.assertEqual(self.snapshot(self.root), before)
        self.assertEqual(self.changes(), log_before)

    def test_limit_below_one_is_refused(self):
        """F4: `--limit -1` meant "all but the last"."""
        for value in ("-1", "0", "x"):
            with self.subTest(value=value):
                with self.assertRaises(SystemExit) as cm:
                    self.cli(asr.DummyBackend(default=SEGS), "--pending", "--limit", value)
                self.assertEqual(cm.exception.code, 2)
        self.assertEqual(self.load(HELLO)["transcriptions"], [])
        self.assertEqual(self.load(HELLO)["processing"]["transcription"], "pending")

    def test_nothing_pending_loads_no_model(self):
        self.cli(asr.DummyBackend(default=SEGS), "--pending")
        with mock.patch("voice_archive.cli._make_backend", side_effect=AssertionError("model loaded")):
            code, out, _ = self.run_cli("transcribe", "--archive", str(self.root), "--pending")
        self.assertEqual(code, 0)
        self.assertIn("0 Record(s) to transcribe", out)

    def test_pending_prints_counts_not_text(self):
        code, out, err = self.cli(asr.DummyBackend(default=SEGS), "--pending")
        self.assertEqual(code, 0)
        self.assertIn("NOT REMOTELY PROTECTED", out)
        self.assertIn("2 done", out)
        self.assertIn("Last good backup", out)
        self.assertNotIn(MARKER, out + err)

    def test_failure_exit_code(self):
        code, out, _ = self.cli(asr.DummyBackend(default=SEGS, script={SHA_HELLO: asr.AsrError("x")}), "--pending")
        self.assertEqual(code, 1)
        self.assertIn("1 done, 1 failed", out)

    def test_again_with_ids(self):
        self.cli(asr.DummyBackend(default=SEGS), "--pending")
        code, out, _ = self.cli(asr.DummyBackend(default=SEGS_B), "--again", HELLO)
        self.assertEqual(code, 0)
        self.assertEqual(len(self.load(HELLO)["transcriptions"]), 2)
        self.assertEqual(len(self.load(WORLD)["transcriptions"]), 1)

    def test_interrupt_exit_130(self):
        code, out, _ = self.cli(asr.DummyBackend(script={SHA_HELLO: KeyboardInterrupt()}), "--pending")
        self.assertEqual(code, 130)
        self.assertIn("interrupted", out)
        self.assertEqual(self.load(HELLO)["processing"], {"transcription": "pending", "items": "pending"})

    def test_bad_flag_combinations(self):
        for args in ([], ["--pending", "--again", HELLO], ["--again"], ["--again", "--all", HELLO],
                     ["--pending", HELLO], ["--again", HELLO, "--limit", "1"]):
            with self.subTest(args=args):
                code, _, err = self.cli(asr.DummyBackend(default=SEGS), *args)
                self.assertEqual(code, 2)
                self.assertIn("error:", err)
        self.assertEqual(self.load(HELLO)["transcriptions"], [])
