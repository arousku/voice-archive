"""`sample` (M3 slice 2): the frozen sample of the labelled test. Synthetic Records only, no real audio.

Expected numbers are written by hand from the ADR (15/10/5 clips, 10 development and 20 test, 2 h cap), not
computed with the code under test.
"""

from __future__ import annotations

import hashlib
import json
import stat
import struct
import wave
from datetime import datetime
from unittest import mock

from voice_archive import importer, records, sampling
from voice_archive.archive import ArchiveError, writer_lock

from .base import EET, ArchiveTestCase

LATE = datetime(2026, 11, 20, 12, 0, 0, tzinfo=EET)
MARKER = "Kumpulainen"  # a word that must reach neither stdout nor sample.jsonl

try:
    import av  # noqa: F401
    HAVE_AV = True
except ImportError:
    HAVE_AV = False


def mode(path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


class SampleBase(ArchiveTestCase):
    def setUp(self):
        super().setUp()
        self.make("t.mp3", b"template")
        importer.import_folder(self.archive, self.src, now=LATE)
        [path] = records.record_files(self.archive)
        self.template = json.loads(path.read_text(encoding="utf-8"))
        self.folder = path.parent
        (self.archive.root / self.template["audio"]["relative_path"]).unlink()  # no Original is needed
        path.unlink()
        self.count = 0
        self.shas = {}

    def add(self, seconds, logprobs=(-0.3,), state="done", with_entry=True, end=None, name=None):
        """One synthetic Record. `seconds` None = unknown duration (an MP3). Returns its id."""
        self.count += 1
        sha = hashlib.sha256(f"record {self.count}".encode()).hexdigest()
        record = json.loads(json.dumps(self.template))
        record["id"] = f"rec-{sha[:16]}"
        record["audio"]["sha256"] = sha
        record["audio"]["duration_seconds"] = seconds
        record["audio"]["relative_path"] = f"originals/sha256/{sha[:2]}/{sha}.mp3"
        self.shas[record["id"]] = sha
        record["processing"] = {"transcription": state, "items": "pending"}
        if state == "failed":
            record["processing"]["transcription_error"] = {"at": "2026-11-20T12:00:00+02:00", "message": "x", "model": "m"}
        if with_entry:
            segments = [{"start": 0.0, "end": end if end is not None else 1.0, "text": f" {MARKER} ",
                         "avg_logprob": lp, "no_speech_prob": 0.01} for lp in logprobs]
            record["transcriptions"] = [{
                "id": "tr-1", "created_at": "2026-11-20T12:00:00+02:00", "engine": "dummy", "engine_version": "0",
                "model": "m", "model_sha256": "0" * 64, "device": "cpu", "compute_type": "none", "settings": {},
                "audio_sha256": sha, "elapsed_seconds": 1.0, "text": f"{MARKER}", "segments": segments}]
        else:
            record["transcriptions"] = []
        (self.folder / f"{record['id']}.json").write_text(json.dumps(record), encoding="utf-8")
        return record["id"]

    def fill(self, short=40, medium=30, long=20, long_seconds=100.0):
        """A pool that is larger than the quotas. Short clips from 1 s, medium from 16 s, long from 61 s."""
        for i in range(short):
            self.add(1.0 + i * 0.3)
        for i in range(medium):
            self.add(16.0 + i)
        for i in range(long):
            self.add(long_seconds + i)

    def sample(self, *args):
        return self.run_cli("sample", "--archive", str(self.root), *args)

    @property
    def target(self):
        return self.root / "labels" / "sample.jsonl"

    def lines(self):
        return [json.loads(line) for line in self.target.read_text(encoding="utf-8").splitlines()]


class LengthGroupTests(ArchiveTestCase):
    def test_boundaries_are_inclusive_at_the_top_of_each_group(self):
        self.assertEqual(sampling.length_group(0.5), "short")
        self.assertEqual(sampling.length_group(15.0), "short")  # exactly 15 s is "up to 15 s"
        self.assertEqual(sampling.length_group(15.001), "medium")
        self.assertEqual(sampling.length_group(60.0), "medium")  # exactly 60 s is "15 to 60 s"
        self.assertEqual(sampling.length_group(60.001), "long")

    def test_the_quotas_are_the_adr_numbers(self):
        dev = sum(d for d, _ in sampling.QUOTAS.values())
        test = sum(t for _, t in sampling.QUOTAS.values())
        self.assertEqual((dev, test), (10, 20))
        self.assertEqual([sum(sampling.QUOTAS[g]) for g in ("short", "medium", "long")], [15, 10, 5])
        self.assertEqual(sampling.CAP_SECONDS, 7200.0)


class PlanTests(SampleBase):
    def test_counts_per_length_group_and_split(self):
        self.fill()
        code, out, err = self.sample()
        self.assertEqual((code, err), (0, ""))
        lines = self.lines()
        self.assertEqual(len(lines), 30)
        self.assertEqual(len({line["id"] for line in lines}), 30)
        cell = lambda g, n: sum(1 for x in lines if x["group"] == g and x["length_group"] == n)  # noqa: E731
        self.assertEqual([cell("development", n) for n in ("short", "medium", "long")], [5, 3, 2])
        self.assertEqual([cell("test", n) for n in ("short", "medium", "long")], [10, 7, 3])
        self.assertEqual(sum(1 for x in lines if x["no_item_candidate"]), 5)
        self.assertEqual({tuple(sorted(x)) for x in lines},
                         {("group", "id", "length_group", "no_item_candidate", "seed")})

    def test_each_clip_is_in_the_group_its_length_says(self):
        self.fill()
        by_id = {}
        for path in records.record_files(self.archive):
            r = json.loads(path.read_text(encoding="utf-8"))
            by_id[r["id"]] = r["audio"]["duration_seconds"]
        self.sample()
        for line in self.lines():
            self.assertEqual(sampling.length_group(by_id[line["id"]]), line["length_group"])

    def test_same_seed_same_file_other_seed_other_file(self):
        self.fill()
        self.sample("--seed", "7")
        first = self.target.read_bytes()
        self.sample("--seed", "7", "--force")
        self.assertEqual(self.target.read_bytes(), first)
        self.sample("--seed", "8", "--force")
        self.assertNotEqual(self.target.read_bytes(), first)
        self.assertTrue(all(line["seed"] == 8 for line in self.lines()))

    def test_dev_and_test_clips_are_the_seeded_order_not_the_file_order(self):
        # The first 5 short clips of the seeded order are the development ones.
        self.fill()
        ids = [r["id"] for r in (json.loads(p.read_text(encoding="utf-8")) for p in records.record_files(self.archive))
               if r["audio"]["duration_seconds"] <= 15.0]
        expected = sorted(ids, key=lambda i: hashlib.sha256(f"3:{i}".encode()).hexdigest())[:15]
        self.sample("--seed", "3")
        got = [x["id"] for x in self.lines() if x["length_group"] == "short"]
        self.assertEqual(sorted(got), sorted(expected))
        dev = {x["id"] for x in self.lines() if x["length_group"] == "short" and x["group"] == "development"}
        self.assertEqual(dev, set(expected[:5]))

    def test_the_two_noisiest_clips_and_a_clip_without_any_number_are_no_item_candidates(self):
        # A pool of exactly 30, so every clip is chosen. Noise is the mean of the segment avg_logprob values.
        for _ in range(12):
            self.add(5.0, (-0.1,))
        silent = self.add(5.0, (), end=0.0)  # no segments: no number at all
        noisy_a = self.add(5.0, (-2.0, -1.0))  # mean -1.5
        self.add(5.0, (-0.9, None))  # mean -0.9: the None is ignored; third lowest, so not one of the noisy 2
        for _ in range(10):
            self.add(30.0, (-0.1,))
        for _ in range(5):
            self.add(90.0, (-0.1,))
        plan = sampling.build_plan(self.archive, 0)
        flagged = {e.record_id for e in plan.entries if e.no_item_candidate}
        self.assertEqual(len(flagged), 5)
        self.assertIn(silent, flagged)   # lowest: nothing was recognised
        self.assertIn(noisy_a, flagged)  # then -1.5
        self.assertEqual(len(flagged - {silent, noisy_a}), 3)  # the other 3 come from the seeded order

    def test_the_plan_writes_nothing(self):
        self.fill()
        before = self.snapshot(self.root)
        sampling.build_plan(self.archive, 0)
        self.assertEqual(self.snapshot(self.root), before)


class PoolTests(SampleBase):
    def test_pending_failed_damaged_and_text_less_records_are_skipped_and_counted(self):
        self.fill()
        self.add(5.0, state="pending", with_entry=False)
        self.add(5.0, state="failed", with_entry=False)
        self.add(5.0, state="done", with_entry=False)  # done without an entry cannot happen; still no crash
        (self.folder / "rec-0000000000000001.json").write_text("{not json", encoding="utf-8")
        code, out, _ = self.sample("--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("skipped: 1 damaged Record, 3 no done Transcription", out)

    def test_an_unknown_length_is_read_from_the_header_then_from_the_speech_end(self):
        self.fill()
        header = self.add(None)
        self.add(None, end=44.0)  # no header answer: the speech end is used
        self.add(None, end=0.0)  # no header answer and no speech: unknown
        asked = []

        def reader(path):
            asked.append(path.name)
            return 45.0 if path.name == f"{self.shas[header]}.mp3" else None

        plan = sampling.build_plan(self.archive, 0, reader=reader)
        self.assertEqual(plan.sources, {"record": 90, "header": 1, "speech-end": 1})
        self.assertEqual(plan.skipped, {"length unknown": 1})
        self.assertEqual(plan.pool, 92)
        self.assertEqual(plan.pool_by_length, {"short": 40, "medium": 32, "long": 20})  # 45 s and 44 s are medium
        self.assertEqual(len(asked), 3)  # only the three Records without a duration

    def test_a_record_with_a_known_duration_never_opens_the_audio(self):
        self.fill()
        sampling.build_plan(self.archive, 0, reader=lambda path: self.fail("the audio was opened"))

    def test_a_group_that_cannot_be_filled_stops_and_writes_nothing(self):
        self.fill(long=4)  # 4 long clips, 5 needed; the other groups have plenty
        before = self.snapshot(self.root)
        code, out, err = self.sample()
        self.assertEqual(code, 2)
        self.assertIn("cannot fill the long group: need 5, found 4", err)
        self.assertFalse((self.root / "labels").exists())
        self.assertEqual(self.snapshot(self.root), before)

    def test_a_group_is_never_filled_from_another_group(self):
        self.fill(short=14)  # one short clip too few
        code, _, err = self.sample()
        self.assertEqual(code, 2)
        self.assertIn("cannot fill the short group: need 15, found 14", err)


class CapTests(SampleBase):
    def test_the_total_never_goes_over_two_hours_and_long_candidates_are_skipped(self):
        # 6 walk clips of 1800 s and 4 of 100 s are long. Five walks would be 9000 s: at most 3 walks fit.
        for i in range(6):
            self.add(1800.0 + i)
        for i in range(4):
            self.add(100.0 + i)
        self.fill(long=0)
        skipped = []
        for seed in range(20):
            plan = sampling.build_plan(self.archive, seed)
            self.assertLessEqual(plan.total_seconds, 7200.0, f"seed {seed}")
            self.assertEqual(len(plan.entries), 30)
            skipped.append(plan.skipped_for_cap)
        self.assertTrue(any(skipped), "no seed hit the cap: the test does not test it")

    def test_when_no_draw_fits_the_run_stops_with_counts(self):
        for i in range(8):
            self.add(1800.0 + i)  # only walk clips are long: 5 would be 9000 s
        self.fill(long=0)
        code, _, err = self.sample()
        self.assertEqual(code, 2)
        self.assertIn("cannot fill the long group", err)
        self.assertIn("skipped for the 2-hour cap", err)
        self.assertFalse((self.root / "labels").exists())

    def test_exactly_two_hours_is_allowed_and_a_little_more_is_not(self):
        # Hand sum: 15 * 10 s + 10 * 20 s + 5 * 1370 s = 150 + 200 + 6850 = 7200 s.
        for _ in range(15):
            self.add(10.0)
        for _ in range(10):
            self.add(20.0)
        for _ in range(5):
            self.add(1370.0)
        self.assertEqual(sampling.build_plan(self.archive, 0).total_seconds, 7200.0)
        self.add(1370.0)  # a sixth long clip changes nothing: only 5 are drawn
        self.assertEqual(sampling.build_plan(self.archive, 0).total_seconds, 7200.0)

    def test_half_a_second_over_two_hours_is_refused(self):
        for _ in range(15):
            self.add(10.0)
        for _ in range(10):
            self.add(20.0)
        for _ in range(5):
            self.add(1370.1)  # 5 * 1370.1 = 6850.5 s, total 7200.5 s
        code, _, err = self.sample()
        self.assertEqual(code, 2)
        self.assertIn("found 4", err)


class FileTests(SampleBase):
    def test_folder_700_file_600_no_text_in_the_file_or_stdout(self):
        self.fill()
        code, out, err = self.sample()
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(mode(self.root / "labels"), 0o700)
        self.assertEqual(mode(self.target), 0o600)
        self.assertNotIn(MARKER, out)
        self.assertNotIn(MARKER, self.target.read_text(encoding="utf-8"))
        self.assertIn("written:", out)
        self.assertIn(str(self.target), out)
        self.assertIn("development: short 5, medium 3, long 2", out)
        self.assertIn("test: short 10, medium 7, long 3", out)
        self.assertEqual(sorted(p.name for p in (self.root / "labels").iterdir()), ["sample.jsonl"])

    def test_an_existing_folder_with_open_mode_is_tightened(self):
        self.fill()
        (self.root / "labels").mkdir(mode=0o755)
        (self.root / "labels").chmod(0o755)
        self.sample()
        self.assertEqual(mode(self.root / "labels"), 0o700)

    def test_a_frozen_sample_is_not_replaced_without_force(self):
        self.fill()
        self.sample()
        before = self.target.read_bytes()
        code, _, err = self.sample("--seed", "5")
        self.assertEqual(code, 2)
        self.assertIn("frozen", err)
        self.assertEqual(self.target.read_bytes(), before)

    def test_force_replaces_the_sample_but_not_while_label_files_exist(self):
        self.fill()
        self.sample()
        self.assertEqual(self.sample("--seed", "5", "--force")[0], 0)
        (self.root / "labels" / "labels.jsonl").write_text("{}\n", encoding="utf-8")
        before = self.target.read_bytes()
        code, _, err = self.sample("--seed", "6", "--force")
        self.assertEqual(code, 2)
        self.assertIn("--force refused", err)
        self.assertEqual(self.target.read_bytes(), before)

    def test_dry_run_writes_nothing_but_prints_the_choice(self):
        self.fill()
        before = self.snapshot(self.root)
        code, out, _ = self.sample("--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("Dry run: nothing written.", out)
        self.assertIn("chosen: 30 clips", out)
        self.assertEqual(self.snapshot(self.root), before)

    def test_the_run_needs_the_write_lock(self):
        self.fill()
        with writer_lock(self.archive):
            code, _, err = self.sample()
        self.assertEqual(code, 2)
        self.assertIn("write lock", err)
        self.assertFalse(self.target.exists())

    def test_a_symbolic_link_as_labels_folder_is_refused(self):
        self.fill()
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        (self.root / "labels").symlink_to(elsewhere)
        code, _, err = self.sample()
        self.assertEqual(code, 2)
        self.assertIn("symbolic link", err)
        self.assertEqual(list(elsewhere.iterdir()), [])

    def test_a_failed_write_leaves_no_temporary_file_and_no_sample(self):
        self.fill()
        plan = sampling.build_plan(self.archive, 0)
        with mock.patch.object(sampling.os, "replace", side_effect=OSError("disk")):
            with self.assertRaises(OSError):
                sampling.write_plan(self.archive, plan)
        self.assertEqual([p.name for p in (self.root / "labels").iterdir()], [])

    def test_the_run_changes_no_record_and_verify_ignores_labels(self):
        # A real import, so verify has Originals to check.
        self.make("a.wav", b"abc", mtime=1_700_000_000)
        importer.import_folder(self.archive, self.src, now=LATE)
        records_before = self.snapshot(self.archive.records)
        plan = sampling.Plan(seed=0, entries=[sampling.Entry("rec-ba7816bf8f01cfea", "test", "short", False, 3.0)])
        sampling.write_plan(self.archive, plan)
        self.assertEqual(self.snapshot(self.archive.records), records_before)
        code, out, _ = self.run_cli("verify", "--archive", str(self.root))
        self.assertEqual(code, 0, out)


class DurationReaderTests(ArchiveTestCase):
    @staticmethod
    def wav(path, seconds, rate=8000):
        with wave.open(str(path), "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(rate)
            handle.writeframes(struct.pack("<h", 0) * int(seconds * rate))

    def test_a_missing_or_damaged_file_is_unknown(self):
        self.assertIsNone(sampling.container_duration(self.tmp / "nothing.mp3"))
        (self.tmp / "junk.mp3").write_bytes(b"not audio at all")
        self.assertIsNone(sampling.container_duration(self.tmp / "junk.mp3"))

    def test_without_av_the_duration_is_unknown(self):
        with mock.patch.dict("sys.modules", {"av": None}):
            self.assertIsNone(sampling.container_duration(self.tmp / "x.wav"))

    def test_a_wav_header_gives_its_length(self):
        if not HAVE_AV:
            self.skipTest("av (the [asr] extra) is not installed")
        path = self.tmp / "tone.wav"
        self.wav(path, 2.5)
        self.assertAlmostEqual(sampling.container_duration(path), 2.5, places=2)
