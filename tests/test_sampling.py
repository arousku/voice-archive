"""`sample` (M3 slice 2): the frozen sample of the labelled test. Synthetic Records only, no real audio.

Expected numbers are written by hand from ADR 0005 (u) and owner Q15 (7/5/18 clips, 10 development and 20 test,
no cap, Records the agent has read left out), not computed with the code under test.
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
        self.labels = self.root / "labels"
        self.labels.mkdir(mode=0o700)
        self.exclude()

    def exclude(self, *ids):
        """Write labels/excluded.txt with these ids (none: an empty file)."""
        (self.labels / "excluded.txt").write_text("".join(f"{i}\n" for i in ids), encoding="utf-8")

    def add(self, seconds, logprobs=(-0.3,), state="done", with_entry=True, end=None, name=None, items=False):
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
        if items:  # an Items run: the agent has read this Record (A2)
            record["processing"]["items"] = "done"
            record["items_run"] = {"where": "cloud", "created_at": "2026-12-04T01:00:00+02:00"}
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

    def test_the_quotas_are_the_owner_numbers(self):
        dev = sum(d for d, _ in sampling.QUOTAS.values())
        test = sum(t for _, t in sampling.QUOTAS.values())
        self.assertEqual((dev, test), (10, 20))
        self.assertEqual([sum(sampling.QUOTAS[g]) for g in ("short", "medium", "long")], [7, 5, 18])
        self.assertEqual([sampling.QUOTAS[g][0] for g in ("short", "medium", "long")], [2, 2, 6])
        self.assertFalse(hasattr(sampling, "CAP_SECONDS"))


class PlanTests(SampleBase):
    def test_counts_per_length_group_and_split(self):
        self.fill()
        code, out, err = self.sample()
        self.assertEqual((code, err), (0, ""))
        lines = self.lines()
        self.assertEqual(len(lines), 30)
        self.assertEqual(len({line["id"] for line in lines}), 30)
        cell = lambda g, n: sum(1 for x in lines if x["group"] == g and x["length_group"] == n)  # noqa: E731
        self.assertEqual([cell("development", n) for n in ("short", "medium", "long")], [2, 2, 6])
        self.assertEqual([cell("test", n) for n in ("short", "medium", "long")], [5, 3, 12])
        self.assertEqual({tuple(sorted(x)) for x in lines}, {("group", "id", "length_group", "seed")})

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
        # The first 2 short clips of the seeded order are the development ones.
        self.fill()
        ids = [r["id"] for r in (json.loads(p.read_text(encoding="utf-8")) for p in records.record_files(self.archive))
               if r["audio"]["duration_seconds"] <= 15.0]
        expected = sorted(ids, key=lambda i: hashlib.sha256(f"3:{i}".encode()).hexdigest())[:7]
        self.sample("--seed", "3")
        got = [x["id"] for x in self.lines() if x["length_group"] == "short"]
        self.assertEqual(sorted(got), sorted(expected))
        dev = {x["id"] for x in self.lines() if x["length_group"] == "short" and x["group"] == "development"}
        self.assertEqual(dev, set(expected[:2]))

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
        self.fill(long=17)  # 17 long clips, 18 needed; the other groups have plenty
        before = self.snapshot(self.root)
        code, out, err = self.sample()
        self.assertEqual(code, 2)
        self.assertIn("cannot fill the long group: need 18, found 17", err)
        self.assertFalse(self.target.exists())
        self.assertEqual(self.snapshot(self.root), before)

    def test_a_group_is_never_filled_from_another_group(self):
        self.fill(short=6)  # one short clip too few
        code, _, err = self.sample()
        self.assertEqual(code, 2)
        self.assertIn("cannot fill the short group: need 7, found 6", err)


class TestOnlyTests(SampleBase):
    """Round 2 (ADR 0005 (ak) H1, build-chain step 2): 19 test clips, short 4, medium 3, long 12, seed 2 only.
    Numbers written by hand from the ADR; the seeded order is computed here with hashlib, not by `sampling`."""

    def test_the_test_only_quotas_and_seed_are_the_owner_numbers(self):
        self.assertEqual({name: sampling.TEST_ONLY_QUOTAS[name] for name in ("short", "medium", "long")},
                         {"short": (0, 4), "medium": (0, 3), "long": (0, 12)})
        self.assertEqual(sampling.ROUND_2_SEED, 2)
        self.assertEqual(sampling.QUOTAS, {"short": (2, 5), "medium": (2, 3), "long": (6, 12)})  # round 1 kept

    def test_all_four_short_clips_and_the_seeded_medium_and_long_clips_go_to_test(self):
        self.fill(short=4, medium=9, long=20)
        ids = {}
        for path in records.record_files(self.archive):
            r = json.loads(path.read_text(encoding="utf-8"))
            ids.setdefault(sampling.length_group(r["audio"]["duration_seconds"]), []).append(r["id"])
        def seeded(name, n):
            return sorted(ids[name], key=lambda i: hashlib.sha256(f"2:{i}".encode()).hexdigest())[:n]
        # The file order would give other clips: the fixture tells the seeded order from the file order.
        self.assertNotEqual(set(seeded("long", 12)), set(ids["long"][:12]))
        self.assertNotEqual(set(seeded("medium", 3)), set(ids["medium"][:3]))
        code, out, err = self.sample("--test-only")
        self.assertEqual((code, err), (0, ""))
        lines = self.lines()
        self.assertEqual(len(lines), 19)
        self.assertEqual({x["group"] for x in lines}, {"test"})
        self.assertEqual({x["seed"] for x in lines}, {2})
        by_group = lambda name: sorted(x["id"] for x in lines if x["length_group"] == name)  # noqa: E731
        self.assertEqual(by_group("short"), sorted(ids["short"]))
        self.assertEqual(by_group("medium"), sorted(seeded("medium", 3)))
        self.assertEqual(by_group("long"), sorted(seeded("long", 12)))
        self.assertIn("development: short 0, medium 0, long 0", out)
        self.assertIn("test: short 4, medium 3, long 12", out)
        self.assertNotIn(MARKER, out)

    def test_three_short_clips_stop_the_run_and_nothing_is_borrowed(self):
        self.fill(short=3, medium=30, long=20)
        before = self.snapshot(self.root)
        code, _, err = self.sample("--test-only")
        self.assertEqual(code, 2)
        self.assertIn("cannot fill the short group: need 4, found 3", err)
        self.assertFalse(self.target.exists())
        self.assertEqual(self.snapshot(self.root), before)

    def test_a_long_group_of_eleven_stops_the_run(self):
        self.fill(short=10, medium=10, long=11)
        code, _, err = self.sample("--test-only", "--dry-run")
        self.assertEqual(code, 2)
        self.assertIn("cannot fill the long group: need 12, found 11", err)

    def test_only_the_fixed_round_2_seed_is_accepted(self):
        self.fill()
        before = self.snapshot(self.root)
        for seed in ("0", "1", "3"):
            code, _, err = self.sample("--test-only", "--seed", seed)
            self.assertEqual(code, 2)
            self.assertIn("fixed Round 2 seed 2", err)
        self.assertEqual(self.snapshot(self.root), before)
        with self.assertRaises(ArchiveError):
            sampling.build_plan(self.archive, 0, test_only=True)
        self.assertEqual(self.sample("--test-only", "--seed", "2")[0], 0)
        first = self.target.read_bytes()
        self.assertEqual(self.sample("--test-only", "--force")[0], 0)
        self.assertEqual(self.target.read_bytes(), first)

    def test_the_default_run_keeps_seed_0_and_thirty_clips(self):
        self.fill()
        self.assertEqual(self.sample()[0], 0)
        lines = self.lines()
        self.assertEqual((len(lines), {x["seed"] for x in lines}), (30, {0}))
        self.assertEqual(sum(x["group"] == "development" for x in lines), 10)

    def test_the_pool_rule_leaves_out_listed_ids_and_read_records(self):
        # 6 short clips: one in excluded.txt, one with an Items run; exactly the other 4 must be chosen.
        short = [self.add(2.0 + i) for i in range(5)]
        read = self.add(9.0, items=True)
        self.exclude(short[0])
        self.fill(short=0)
        before = self.snapshot(self.root)
        code, out, _ = self.sample("--test-only", "--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("Dry run: nothing written.", out)
        self.assertIn("chosen: 19 clips", out)
        self.assertEqual(self.snapshot(self.root), before)
        chosen = {row.split()[0] for row in out.splitlines() if row.startswith("rec-") and " short " in row}
        self.assertEqual(chosen, set(short[1:]))
        self.assertNotIn(read, out)


class NoCapTests(SampleBase):
    def test_long_walk_clips_are_not_capped(self):
        # 18 walk clips of 1800 s: 9 hours of long audio. The old 2-hour cap would refuse; now all fit.
        for i in range(18):
            self.add(1800.0 + i)
        self.fill(long=0)
        plan = sampling.build_plan(self.archive, 0)
        self.assertEqual(len(plan.entries), 30)
        self.assertGreater(plan.total_seconds, 9 * 3600.0)


class ExclusionTests(SampleBase):
    def test_an_excluded_id_is_never_chosen_and_is_counted(self):
        # Exactly 7 short clips are left after 3 are excluded, so all 7 left must be chosen.
        shorts = [self.add(2.0 + i) for i in range(10)]
        self.fill(short=0)
        self.exclude(*shorts[:3], "rec-0123456789abcdef")  # the last id names no Record
        code, out, err = self.sample()
        self.assertEqual((code, err), (0, ""))
        chosen = {x["id"] for x in self.lines()}
        self.assertFalse(chosen & set(shorts[:3]))
        self.assertEqual(chosen & set(shorts), set(shorts[3:]))
        self.assertIn("skipped: 3 in excluded.txt", out)
        self.assertIn("excluded.txt: 4 ids (1 name no Record of this archive)", out)

    def test_a_record_with_an_items_run_is_left_out_without_a_list(self):
        read = [self.add(3.0 + i, items=True) for i in range(5)]
        self.fill(short=7)  # exactly the 7 short clips needed besides the 5 read ones
        code, out, _ = self.sample()
        self.assertEqual(code, 0)
        self.assertFalse({x["id"] for x in self.lines()} & set(read))
        self.assertIn("5 has Items (read by the agent)", out)

    def test_a_missing_list_stops_the_run(self):
        self.fill()
        (self.labels / "excluded.txt").unlink()
        code, _, err = self.sample("--dry-run")
        self.assertEqual(code, 2)
        self.assertIn("excluded.txt", err)
        self.assertIn("list the Records the agent has read", err)
        self.assertFalse(self.target.exists())

    def test_a_line_that_is_no_id_stops_the_run(self):
        self.fill()
        (self.labels / "excluded.txt").write_text("rec-0123456789abcdef\n" + MARKER + "\n", encoding="utf-8")
        code, out, err = self.sample()
        self.assertEqual(code, 2)
        self.assertIn("excluded.txt line 2: not a Record id", err)
        self.assertNotIn(MARKER, out + err)
        self.assertFalse(self.target.exists())

    def test_a_linked_list_is_refused(self):
        self.fill()
        elsewhere = self.tmp / "ids.txt"
        elsewhere.write_text("", encoding="utf-8")
        (self.labels / "excluded.txt").unlink()
        (self.labels / "excluded.txt").symlink_to(elsewhere)
        code, _, err = self.sample()
        self.assertEqual(code, 2)
        self.assertIn("symbolic link", err)

    def test_force_is_allowed_next_to_the_list(self):
        self.fill()
        self.sample()
        self.assertEqual(self.sample("--seed", "5", "--force")[0], 0)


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
        self.assertIn("development: short 2, medium 2, long 6", out)
        self.assertIn("test: short 5, medium 3, long 12", out)
        self.assertEqual(sorted(p.name for p in (self.root / "labels").iterdir()), ["excluded.txt", "sample.jsonl"])

    def test_an_existing_folder_with_open_mode_is_tightened(self):
        self.fill()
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
        for path in self.labels.iterdir():
            path.unlink()
        self.labels.rmdir()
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
        self.assertEqual([p.name for p in (self.root / "labels").iterdir()], ["excluded.txt"])

    def test_the_run_changes_no_record_and_verify_ignores_labels(self):
        # A real import, so verify has Originals to check.
        self.make("a.wav", b"abc", mtime=1_700_000_000)
        importer.import_folder(self.archive, self.src, now=LATE)
        records_before = self.snapshot(self.archive.records)
        plan = sampling.Plan(seed=0, entries=[sampling.Entry("rec-ba7816bf8f01cfea", "test", "short", 3.0)])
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
