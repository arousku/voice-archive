"""`labels` (M3 slice 3, ADR 0005 (u)): the check of the agent's text Labels. Synthetic Records and text only.

Expected counts and messages are written by hand from the ADR and the labelling guide. sample.jsonl is written
by hand here, never by `sampling`.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime

from voice_archive import importer, labels, records

from .base import EET, ArchiveTestCase

LATE = datetime(2026, 11, 20, 12, 0, 0, tzinfo=EET)
MARKER = "Kumpulainen"  # a word in every text and Span: it must never reach stdout or stderr

TEXT_A = f"Muista ostaa maitoa huomenna. {MARKER} soitti eilen. Idea: kirjahylly eteiseen."
TEXT_B = f"Nyt laitan kupin tähän. {MARKER} {MARKER} tuli."


class LabelsBase(ArchiveTestCase):
    def setUp(self):
        super().setUp()
        self.make("t.mp3", b"template")
        importer.import_folder(self.archive, self.src, now=LATE)
        [path] = records.record_files(self.archive)
        self.template = json.loads(path.read_text(encoding="utf-8"))
        self.folder = path.parent
        path.unlink()
        self.count = 0
        self.labels_dir = self.root / "labels"
        self.labels_dir.mkdir(mode=0o700)

    def add(self, texts: tuple[str, ...]) -> str:
        """One synthetic Record with one Transcription per text; the last text is the newest."""
        self.count += 1
        sha = hashlib.sha256(f"labels record {self.count}".encode()).hexdigest()
        record = json.loads(json.dumps(self.template))
        record["id"] = f"rec-{sha[:16]}"
        record["audio"]["sha256"] = sha
        record["processing"] = {"transcription": "done", "items": "pending"}
        record["transcriptions"] = [{
            "id": f"tr-{n}", "created_at": f"2026-11-2{n}T12:00:00+02:00", "engine": "dummy",
            "engine_version": "0", "model": "m", "model_sha256": "0" * 64, "device": "cpu", "compute_type": "none",
            "settings": {}, "audio_sha256": sha, "elapsed_seconds": 1.0, "text": text,
            "segments": [{"start": 0.0, "end": 1.0, "text": text, "avg_logprob": -0.3, "no_speech_prob": 0.01}]}
            for n, text in enumerate(texts, start=1)]
        (self.folder / f"{record['id']}.json").write_text(json.dumps(record), encoding="utf-8")
        return record["id"]

    def sample(self, development: list[str], test: list[str]) -> None:
        lines = [json.dumps({"id": i, "group": "development", "length_group": "short", "seed": 0}) for i in development]
        lines += [json.dumps({"id": i, "group": "test", "length_group": "short", "seed": 0}) for i in test]
        (self.labels_dir / "sample.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")

    def write(self, group: str, lines: list, mode: int = 0o600) -> bytes:
        body = "".join((line if isinstance(line, str) else json.dumps(line, ensure_ascii=False)) + "\n"
                       for line in lines).encode("utf-8")
        path = self.labels_dir / f"{group}.jsonl"
        path.write_bytes(body)
        os.chmod(path, mode)
        return body

    def labels(self) -> tuple[int, str, str]:
        code, out, err = self.run_cli("labels", "--archive", str(self.root))
        self.assertNotIn(MARKER, out + err)
        self.assertNotIn("maitoa", out + err)
        return code, out, err


def line(rec_id, labels, transcription="tr-1", no_items=None, skipped=0):
    return {"id": rec_id, "transcription": transcription,
            "no_items": (not labels) if no_items is None else no_items, "skipped": skipped, "labels": labels}


def todo(span, due=None, explicit="explicit"):
    return {"type": "todo", "span": span, "due": due, "explicit": explicit}


def memory(span):
    return {"type": "memory", "span": span, "due": None, "explicit": None}


def memo(span):
    return {"type": "memo", "span": span, "due": None, "explicit": None}


class ValidFiles(LabelsBase):
    def test_complete_clean_file_prints_counts_and_its_sha256(self):
        a, b, t = self.add((TEXT_A,)), self.add((TEXT_B,)), self.add((TEXT_A,))
        self.sample([a, b], [t])
        body = self.write("development", [
            line(a, [todo("Muista ostaa maitoa huomenna.", due="huomenna"),
                     memory(f"{MARKER} soitti eilen."), memo("Idea: kirjahylly eteiseen.")]),
            line(b, [], skipped=2)])
        code, out, _ = self.labels()
        self.assertEqual(code, 0)
        self.assertIn("development: 2 of 2 clips; labels: memory 1, todo 1, memo 1 (explicit todo 1); "
                      "no items 1; skipped 2; problems 0", out)
        self.assertIn(f"sha256 development.jsonl: {hashlib.sha256(body).hexdigest()}", out)
        self.assertIn("test: test.jsonl not written yet (0 of 1 clips)", out)

    def test_incomplete_file_lists_missing_ids_and_prints_no_sha256(self):
        a, b = self.add((TEXT_A,)), self.add((TEXT_B,))
        self.sample([a, b], [])
        self.write("development", [line(a, [memo("Idea: kirjahylly eteiseen.")])])
        code, out, _ = self.labels()
        self.assertEqual(code, 0)
        self.assertIn(f"not labelled: {b}", out)
        self.assertNotIn("sha256", out)

    def test_white_space_in_the_span_is_squashed(self):
        a = self.add((TEXT_A,))
        self.sample([a], [])
        self.write("development", [line(a, [todo("Muista  ostaa\nmaitoa huomenna.", explicit="vague")])])
        code, out, _ = self.labels()
        self.assertEqual(code, 0, out)
        self.assertIn("(explicit todo 0)", out)


class TestOnlySample(LabelsBase):
    """A Round 2 sample (`sample --test-only`, ADR 0005 (ak)): test clips only, no development clips."""

    def setUp(self):
        super().setUp()
        self.a, self.b = self.add((TEXT_A,)), self.add((TEXT_B,))
        self.sample([], [self.a, self.b])

    def test_read_sample_gives_an_empty_development_list(self):
        self.assertEqual(labels.read_sample(self.archive), {"development": [], "test": [self.a, self.b]})

    def test_the_test_file_is_checked_and_frozen_and_development_is_shown_as_none(self):
        body = self.write("test", [line(self.a, [todo("Muista ostaa maitoa huomenna.", due="huomenna")]),
                                   line(self.b, [])])
        code, out, _ = self.labels()
        self.assertEqual(code, 0, out)
        self.assertIn("development: no development clips in this sample", out)
        self.assertNotIn("development.jsonl not written yet", out)
        self.assertIn("test: 2 of 2 clips; labels: memory 0, todo 1, memo 0 (explicit todo 1); no items 1; "
                      "skipped 0; problems 0", out)
        self.assertIn(f"sha256 test.jsonl: {hashlib.sha256(body).hexdigest()}", out)

    def test_a_development_file_left_from_round_1_is_a_problem(self):
        self.write("test", [line(self.a, []), line(self.b, [])])
        self.write("development", [line(self.a, [])])
        code, out, _ = self.labels()
        self.assertEqual(code, 1)
        self.assertIn(f"development.jsonl line 1 {self.a}: not a development clip of the sample", out)


class Problems(LabelsBase):
    def setUp(self):
        super().setUp()
        self.a = self.add((TEXT_A,))
        self.b = self.add((TEXT_B,))
        self.sample([self.a], [self.b])

    def assert_problem(self, lines, expected, group="development"):
        self.write(group, lines)
        code, out, _ = self.labels()
        self.assertEqual(code, 1, out)
        self.assertIn(expected, out)
        self.assertNotIn("sha256", out)

    def test_span_not_in_the_text(self):
        self.assert_problem([line(self.a, [memo("kirjahylly olohuoneeseen")])],
                            f"development.jsonl line 1 {self.a}: label 1: span is not in the newest Transcription")

    def test_span_case_must_match(self):
        self.assert_problem([line(self.a, [memo("idea: kirjahylly eteiseen.")])],
                            "label 1: span is not in the newest Transcription")

    def test_span_that_occurs_twice(self):
        self.assert_problem([line(self.b, [memory(MARKER)])],
                            "label 1: span occurs 2 times in the Transcription; make it longer", group="test")

    def test_empty_span(self):
        self.assert_problem([line(self.a, [memo("  ")])], "label 1: span is not a non-empty string")

    def test_unknown_type(self):
        self.assert_problem([line(self.a, [{"type": "task", "span": "Idea: kirjahylly eteiseen.", "due": None,
                                            "explicit": None}])], "label 1: type is not memory, todo or memo")

    def test_due_on_a_memory(self):
        self.assert_problem([line(self.a, [{"type": "memory", "span": f"{MARKER} soitti eilen.",
                                            "due": "eilen", "explicit": None}])],
                            "label 1: due is set on a memory (todo only)")

    def test_explicit_on_a_memo(self):
        self.assert_problem([line(self.a, [{"type": "memo", "span": "Idea: kirjahylly eteiseen.", "due": None,
                                            "explicit": "vague"}])], "label 1: explicit is set on a memo (todo only)")

    def test_due_not_in_the_text(self):
        self.assert_problem([line(self.a, [todo("Muista ostaa maitoa huomenna.", due="perjantaina")])],
                            "label 1: due is not in the newest Transcription")

    def test_empty_due(self):
        self.assert_problem([line(self.a, [todo("Muista ostaa maitoa huomenna.", due="")])],
                            "label 1: due is not null or a non-empty string")

    def test_todo_without_explicit(self):
        self.assert_problem([line(self.a, [todo("Muista ostaa maitoa huomenna.", explicit=None)])],
                            "label 1: explicit is not explicit or vague")

    def test_same_type_and_span_twice(self):
        self.assert_problem([line(self.a, [memo("Idea: kirjahylly eteiseen."), memo("Idea:  kirjahylly eteiseen.")])],
                            "label 2: same type and span as an earlier label")

    def test_unknown_label_key(self):
        self.assert_problem([line(self.a, [dict(memo("Idea: kirjahylly eteiseen."), words="x")])],
                            "label 1: keys differ (unknown: 1; missing: none)")

    def test_stale_transcription(self):
        c = self.add(("vanha teksti", TEXT_A))
        self.sample([c], [])
        self.assert_problem([line(c, [memo("Idea: kirjahylly eteiseen.")], transcription="tr-1")],
                            f"{c}: transcription is not the newest Transcription id (stale or wrong)")

    def test_span_only_in_an_older_transcription(self):
        c = self.add((TEXT_A, "uusi teksti"))
        self.sample([c], [])
        self.assert_problem([line(c, [memo("Idea: kirjahylly eteiseen.")], transcription="tr-2")],
                            "label 1: span is not in the newest Transcription")

    def test_clip_of_the_other_group(self):
        self.assert_problem([line(self.b, [], skipped=0)], f"{self.b}: not a development clip of the sample")

    def test_clip_not_in_the_sample(self):
        self.assert_problem([line("rec-0123456789abcdef", [])], "rec-0123456789abcdef: not a development clip")

    def test_second_line_for_a_clip(self):
        self.assert_problem([line(self.a, [memo("Idea: kirjahylly eteiseen.")]), line(self.a, [])],
                            f"line 2 {self.a}: second line for this clip")

    def test_no_items_true_with_labels(self):
        self.assert_problem([line(self.a, [memo("Idea: kirjahylly eteiseen.")], no_items=True)],
                            "no_items is true but labels are given")

    def test_no_items_false_without_labels(self):
        self.assert_problem([line(self.a, [], no_items=False)], "no_items is false but no label is given")

    def test_negative_or_bool_skipped(self):
        self.assert_problem([line(self.a, [], skipped=-1)], "skipped is not a whole number of 0 or more")
        self.assert_problem([line(self.a, [], skipped=True)], "skipped is not a whole number of 0 or more")

    def test_missing_line_key(self):
        data = line(self.a, [])
        del data["skipped"]
        self.assert_problem([data], "keys differ (unknown: 0; missing: skipped)")

    def test_unknown_field_names_do_not_leak_into_output(self):
        self.assert_problem([{**line(self.a, []), MARKER: True}], "keys differ (unknown: 1; missing: none)")
        self.assert_problem([line(self.a, [{**todo("Muista ostaa maitoa huomenna."), MARKER: True}])],
                            "keys differ (unknown: 1; missing: none)")

    def test_not_json_line_names_no_content(self):
        self.assert_problem([f'{{"id": "{self.a}", "span": "{MARKER}"'], "development.jsonl line 1: not JSON")

    def test_empty_line(self):
        self.assert_problem([line(self.a, []), ""], "development.jsonl line 2: empty line")

    def test_mode_other_than_600(self):
        self.write("development", [line(self.a, [])], mode=0o644)
        code, out, _ = self.labels()
        self.assertEqual(code, 1)
        self.assertIn("development.jsonl: mode is not 600", out)
        self.assertNotIn("sha256", out)

    def test_symbolic_link_file_is_refused(self):
        target = self.tmp / "elsewhere.jsonl"
        target.write_text(json.dumps(line(self.a, [])) + "\n", encoding="utf-8")
        (self.labels_dir / "development.jsonl").symlink_to(target)
        code, out, _ = self.labels()
        self.assertEqual(code, 1)
        self.assertIn("development.jsonl: a symbolic link, refusing", out)

    def test_record_that_does_not_exist(self):
        ghost = "rec-fedcba9876543210"
        self.sample([ghost], [])
        self.assert_problem([line(ghost, [])], f"{ghost}: no such Record")


class Sample(LabelsBase):
    def test_missing_sample_is_an_error(self):
        code, _, err = self.labels()
        self.assertEqual(code, 2)
        self.assertIn("no sample", err)

    def test_bad_sample_line(self):
        (self.labels_dir / "sample.jsonl").write_text('{"id": "rec-1", "group": "test"}\n', encoding="utf-8")
        code, _, err = self.labels()
        self.assertEqual(code, 2)
        self.assertIn("sample.jsonl line 1: bad id or group", err)

    def test_reads_only(self):
        a = self.add((TEXT_A,))
        self.sample([a], [])
        self.write("development", [line(a, [memo("Idea: kirjahylly eteiseen.")])])
        before = self.snapshot(self.root)
        self.labels()
        self.assertEqual(self.snapshot(self.root), before)
