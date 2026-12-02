"""Record schema 4, `migrate` 3 -> 4 and `va local` (ADR 0006, slice 1a). Synthetic data only."""

from __future__ import annotations

import json

from voice_archive import asr, correct, local, migrate, records, verify
from voice_archive.archive import ArchiveError, writer_lock

from .test_transcribe import HELLO, SEGS, WORLD, TranscribeBase

RUN = {"created_at": "2026-12-02T10:00:00+02:00", "where": "cloud", "model": "fake-model"}


class SchemaFourTests(TranscribeBase):
    def v4(self, **processing):
        record = self.load(HELLO)
        record["processing"].update(processing)
        return record

    def test_a_new_record_is_schema_4_with_items_pending(self):
        record = self.load(HELLO)
        self.assertEqual(record["schema_version"], 4)
        self.assertEqual(record["processing"], {"transcription": "pending", "items": "pending"})
        self.assertEqual(record["derived_items"], [])
        self.assertNotIn("items_run", record)

    def test_items_state_must_be_known(self):
        for state in ("running", None, "Done"):
            with self.subTest(state=state), self.assertRaises(records.RecordError):
                records.validate_record(self.v4(items=state))
        record = self.v4()
        del record["processing"]["items"]
        with self.assertRaises(records.RecordError):
            records.validate_record(record)

    def test_items_run_exists_exactly_when_items_is_done_or_retry_cloud(self):
        with self.assertRaises(records.RecordError):
            records.validate_record(dict(self.v4(), items_run=RUN))  # pending with items_run
        for state in ("done", "retry_cloud"):
            with self.subTest(state=state), self.assertRaises(records.RecordError):
                records.validate_record(self.v4(items=state))  # no items_run
        records.validate_record(dict(self.v4(items="done"), items_run=RUN))

    def test_retry_cloud_needs_a_local_run_and_no_local_flag(self):
        local_run = dict(RUN, where="local")
        records.validate_record(dict(self.v4(items="retry_cloud"), items_run=local_run))
        with self.assertRaises(records.RecordError):
            records.validate_record(dict(self.v4(items="retry_cloud"), items_run=RUN))  # a cloud run
        with self.assertRaises(records.RecordError):
            records.validate_record(dict(self.v4(items="retry_cloud", items_local=True), items_run=local_run))

    def test_items_local_is_true_or_absent(self):
        records.validate_record(self.v4(items_local=True))
        for value in (False, "yes", 1, None):
            with self.subTest(value=value), self.assertRaises(records.RecordError):
                records.validate_record(self.v4(items_local=value))

    def test_derived_items_must_be_a_list_of_objects(self):
        for value in (None, {}, ["x"]):
            with self.subTest(value=value), self.assertRaises(records.RecordError):
                records.validate_record(dict(self.v4(), derived_items=value))
        records.validate_record(dict(self.v4(), derived_items=[{"id": "it-1"}]))

    def test_schema_3_stays_readable_and_needs_no_items_state(self):
        record = self.v3()
        records.validate_record(record)
        self.assertEqual(record["schema_version"], 3)

    def v3(self):
        record = self.load(HELLO)
        record["schema_version"] = 3
        del record["processing"]["items"]
        return record


class MigrateThreeToFourTests(TranscribeBase):
    def write_v3(self, rec_id=HELLO, **changes):
        record = self.load(rec_id)
        record["schema_version"] = 3
        del record["processing"]["items"]
        record.update(changes)
        self.save(record)
        return record

    def test_v3_gets_items_pending_and_keeps_everything_else(self):
        self.pending(asr.DummyBackend(default=SEGS))
        before = self.write_v3()
        result = migrate.migrate(self.archive)
        self.assertEqual([r[:2] for r in result], [(HELLO, 3)])
        after = self.load(HELLO)
        expected = json.loads(json.dumps(before))
        expected["schema_version"] = 4
        expected["processing"]["items"] = "pending"
        self.assertEqual(after, expected)
        entry = json.loads(self.changes().splitlines()[-1])
        self.assertEqual((entry["command"], entry["from_schema"], entry["to_schema"]), ("migrate", 3, 4))
        self.assertEqual(entry["removed"], {})
        self.assertEqual(self.load(WORLD)["schema_version"], 4)  # already 4: untouched
        self.assertEqual(migrate.migrate(self.archive), [])  # second run changes nothing
        self.assertEqual(verify.verify(self.archive).notes, [])

    def test_dry_run_writes_nothing(self):
        self.write_v3()
        snap = self.snapshot(self.root)
        self.assertEqual(len(migrate.migrate(self.archive, dry_run=True)), 1)
        self.assertEqual(self.snapshot(self.root), snap)

    def test_v3_with_derived_items_stops_the_migration_and_writes_nothing(self):
        self.write_v3(HELLO)  # sorted first: must not be written either
        self.write_v3(WORLD, derived_items=[{"id": "it-1"}])
        before = {p.name: p.read_bytes() for p in records.record_files(self.archive)}
        with self.assertRaises(ArchiveError) as ctx:
            migrate.migrate(self.archive)
        self.assertIn(WORLD, str(ctx.exception))
        self.assertEqual({p.name: p.read_bytes() for p in records.record_files(self.archive)}, before)
        self.assertEqual(self.changes(), "")

    def test_commands_that_write_wait_for_the_migration(self):
        self.write_v3()
        with self.assertRaises(ArchiveError) as ctx:
            local.set_local(self.archive, [HELLO])
        self.assertIn("migrate", str(ctx.exception))
        with self.assertRaises(ArchiveError):
            self.run_ids(asr.DummyBackend(default=SEGS), [HELLO])

    def test_the_cli_says_schema_4(self):
        self.write_v3()
        code, out, _ = self.run_cli("migrate", "--archive", str(self.root), "--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("dry run: 1 record(s) moved to schema 4", out)


class LocalFlagTests(TranscribeBase):
    def flag(self, rec_id=HELLO):
        return self.load(rec_id)["processing"].get("items_local")

    def test_set_and_clear(self):
        out = local.set_local(self.archive, [HELLO])
        self.assertEqual([(o.record_id, o.status) for o in out], [(HELLO, "set")])
        self.assertIs(self.flag(), True)
        self.assertIsNone(self.flag(WORLD))
        out = local.set_local(self.archive, [HELLO], off=True)
        self.assertEqual([o.status for o in out], ["cleared"])
        self.assertNotIn("items_local", self.load(HELLO)["processing"])

    def test_the_flag_changes_nothing_else(self):
        before = self.load(HELLO)
        local.set_local(self.archive, [HELLO])
        local.set_local(self.archive, [HELLO], off=True)
        self.assertEqual(self.load(HELLO), before)

    def test_two_ids_and_a_repeated_id(self):
        out = local.set_local(self.archive, [HELLO, WORLD, HELLO])
        self.assertEqual([o.record_id for o in out], [HELLO, WORLD])
        self.assertTrue(self.flag(HELLO) and self.flag(WORLD))

    def test_a_flag_already_set_or_clear_writes_nothing(self):
        local.set_local(self.archive, [HELLO])
        before, log = self.path(HELLO).read_bytes(), self.changes()
        self.assertEqual(local.set_local(self.archive, [HELLO])[0].status, "unchanged")
        self.assertEqual(local.set_local(self.archive, [WORLD], off=True)[0].status, "unchanged")
        self.assertEqual(self.path(HELLO).read_bytes(), before)
        self.assertEqual(self.changes(), log)

    def test_an_unknown_id_stops_before_any_write(self):
        before, log = self.path(HELLO).read_bytes(), self.changes()
        for ids in ([HELLO, "rec-0000000000000000"], [HELLO, "rec-*"]):
            with self.assertRaises(ArchiveError):
                local.set_local(self.archive, ids)
        self.assertEqual(self.path(HELLO).read_bytes(), before)
        self.assertEqual(self.changes(), log)

    def test_retry_cloud_becomes_done_when_the_flag_is_set(self):
        record = self.load(HELLO)
        record["processing"]["items"] = "retry_cloud"
        record["items_run"] = dict(RUN, where="local")
        self.save(record)
        local.set_local(self.archive, [HELLO])
        after = self.load(HELLO)
        self.assertEqual((after["processing"]["items"], after["processing"]["items_local"]), ("done", True))
        self.assertEqual(after["items_run"], record["items_run"])  # the Items stay as they were
        local.set_local(self.archive, [HELLO], off=True)
        self.assertEqual(self.load(HELLO)["processing"]["items"], "done")  # clearing does not bring the flag back

    def test_done_and_pending_keep_their_state(self):
        record = self.load(HELLO)
        record["processing"]["items"] = "done"
        record["items_run"] = RUN
        self.save(record)
        local.set_local(self.archive, [HELLO, WORLD])
        self.assertEqual(self.load(HELLO)["processing"]["items"], "done")
        self.assertEqual(self.load(WORLD)["processing"]["items"], "pending")

    def test_a_change_log_line_holds_ids_only(self):
        self.pending(asr.DummyBackend(default=SEGS))
        raw = self.load(HELLO)["transcriptions"][0]["text"]
        local.set_local(self.archive, [HELLO])
        entry = json.loads(self.changes().splitlines()[-1])
        self.assertEqual((entry["command"], entry["record"], entry["items_local"], entry["items"]),
                         ("local", HELLO, True, "pending"))
        self.assertNotIn(raw, self.changes())

    def test_the_writer_lock_is_taken(self):
        with writer_lock(self.archive), self.assertRaises(ArchiveError):
            local.set_local(self.archive, [HELLO])
        self.assertIsNone(self.flag())

    def test_old_schema_is_refused(self):
        record = self.load(HELLO)
        record["schema_version"] = 2
        self.save(record)
        with self.assertRaises(ArchiveError) as ctx:
            local.set_local(self.archive, [HELLO])
        self.assertIn("migrate", str(ctx.exception))


class LocalCliTests(TranscribeBase):
    def cli(self, *args):
        return self.run_cli(*args, "--archive", str(self.root))

    def test_va_local_on_and_off_prints_ids_only(self):
        code, out, _ = self.cli("local", HELLO)
        self.assertEqual((code, out.strip()), (0, f"{HELLO}  set"))
        code, out, _ = self.cli("local", "--off", HELLO)
        self.assertEqual((code, out.strip()), (0, f"{HELLO}  cleared"))
        code, out, _ = self.cli("local", "--off", HELLO)
        self.assertEqual((code, out.strip()), (0, f"{HELLO}  unchanged  (was not local)"))

    def test_an_unknown_id_gives_exit_2(self):
        code, _, err = self.cli("local", "rec-0000000000000000")
        self.assertEqual(code, 2)
        self.assertIn("no such Record", err)

    def test_list_shows_the_flag_in_a_column_and_in_json(self):
        self.cli("local", HELLO)
        _, out, _ = self.cli("list")
        rows = {line.split()[0]: line.split() for line in out.splitlines() if line.startswith("rec-")}
        self.assertEqual((rows[HELLO][-1], rows[WORLD][-1]), ("local", "-"))
        _, out, _ = self.cli("list", "--json")
        flags = {item["id"]: item["local"] for item in json.loads(out)}
        self.assertEqual(flags, {HELLO: True, WORLD: False})

    def test_show_says_local_yes_only_for_a_flagged_record(self):
        self.pending(asr.DummyBackend(default=SEGS))
        self.assertNotIn("local: yes", correct.show_text(self.archive, HELLO))
        local.set_local(self.archive, [HELLO])
        self.assertIn("local: yes", correct.show_text(self.archive, HELLO))
        self.assertNotIn("local: yes", correct.show_text(self.archive, WORLD))
        code, out, _ = self.cli("show", HELLO)
        self.assertIn("local: yes", out.splitlines())
