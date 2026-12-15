"""Command line interface: init, import, list, verify, migrate, clock-check, timeline, backup, restore-test, transcribe, correct, show, local, items, review, decide, path, benchmark, reading, sample."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from . import archive as arch
from . import records as rec
from .records import RECORD_SCHEMA, RecordError
from . import asr, backup, backup_log, benchmark, cloud, correct, importer, items, labels, local, migrate, reading, restore_test, review, sampling, timeline, todo_pass, transcribe, verify as verifier
from . import name_list as names
from . import scoring


def _language_list(text: str | None) -> list[str] | None:
    return [part.strip() for part in text.split(",") if part.strip()] if text else None


def _language_args(parser: argparse.ArgumentParser, many: bool = False) -> None:
    if many:  # benchmark: lists make one report hold the whole comparison
        parser.add_argument("--language", help="comma list, e.g. fi,auto (auto = detect); default from asr.toml")
        parser.add_argument("--multilingual", help="on, off or on,off: new detection for every 30 s window; "
                                                   "default from asr.toml")
    else:
        parser.add_argument("--language", help="fi, cs, ... or auto (detect); default from asr.toml (fi)")
        parser.add_argument("--multilingual", action=argparse.BooleanOptionalAction, default=None,
                            help="new language detection for every 30 s window; default from asr.toml")
    parser.add_argument("--languages", help="detection may only choose among these, e.g. fi,cs; default from asr.toml")


def _positive_int(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        value = 0
    if value < 1:
        raise argparse.ArgumentTypeError(f"expected a whole number of 1 or more, got {text!r}")
    return value


def _archive_arg(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--archive",
        default=os.environ.get("VOICE_ARCHIVE_ROOT"),
        help="archive root folder (or set VOICE_ARCHIVE_ROOT)",
    )


def _require_root(args: argparse.Namespace) -> Path:
    if not args.archive:
        raise arch.ArchiveError("no archive root: use --archive or VOICE_ARCHIVE_ROOT")
    return Path(args.archive)


def _timeline_arg(parser: argparse.ArgumentParser, optional: bool = True) -> None:
    parser.add_argument(
        "--timeline",
        default=os.environ.get("VOICE_ARCHIVE_TIMELINE") or str(Path.home() / "voice-archive-timeline"),
        help="Timeline folder (or set VOICE_ARCHIVE_TIMELINE; default ~/voice-archive-timeline)",
    )
    if optional:
        parser.add_argument("--no-timeline", action="store_true", help="do not update the Timeline")


def _repo_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--repo", default=backup.configured_repo(),
                        help=f"restic repository (or set RESTIC_REPOSITORY; default {backup.DEFAULT_REPO})")
    parser.add_argument("--password-file", default=str(backup.default_password_file()),
                        help="restic password file, mode 600 (or set RESTIC_PASSWORD_FILE; "
                             "default ~/.config/voice-archive/restic-password)")


def _print_timeline(result: timeline.TimelineResult) -> None:
    print(f"Timeline {result.root}: {len(result.added)} added, {len(result.removed)} removed, {result.kept} kept")
    for rel in result.blocked:
        print(f"warning: Timeline path taken by a file this tool did not make, skipped: {rel}")


def _after_write(args: argparse.Namespace, archive: arch.Archive) -> None:
    """Update the Timeline after a write. A failure here never fails the command (Q7)."""
    if args.no_timeline:
        return
    try:
        _print_timeline(timeline.update(archive, Path(args.timeline)))
    except (arch.ArchiveError, RecordError, OSError) as exc:
        print(f"warning: Timeline not updated: {exc}")


def cmd_init(args: argparse.Namespace) -> int:
    archive, created = arch.init_archive(_require_root(args))
    print(("created" if created else "already initialized") + f": {archive.root}")
    return 0


def cmd_import(args: argparse.Namespace) -> int:
    archive = arch.open_archive(_require_root(args))
    try:
        results = importer.import_folder(
            archive, Path(args.folder), device=args.device, dry_run=args.dry_run, recursive=args.recursive
        )
    except OSError as exc:
        print(f"error: {exc}")
        return 1
    counts: dict[str, int] = {}
    for item in results:
        counts[item.status] = counts.get(item.status, 0) + 1
        print(f"{item.status:17} {item.path}" + (f"  ({item.detail})" if item.detail else ""))
    summary = ", ".join(f"{n} {status}" for status, n in sorted(counts.items())) or "nothing found"
    print(("dry run: " if args.dry_run else "") + summary)
    if not args.dry_run:
        for line in migrate.time_notes(archive):
            print(f"note: {line}")
        print(backup_log.status_line(archive, backup.configured_repo()))
        _after_write(args, archive)
    return 1 if counts.get("error") else 0


def cmd_list(args: argparse.Namespace) -> int:
    archive = arch.open_archive(_require_root(args))
    if args.library:
        print(json.dumps(verifier.library_inventory(archive), indent=2, ensure_ascii=False))
        return 0
    if args.lines:
        print(json.dumps(verifier.lines_inventory(archive), indent=2, ensure_ascii=False))
        return 0
    report = verifier.verify(archive)
    if args.json:
        print(json.dumps(report.inventory, indent=2, ensure_ascii=False))
    else:
        print(backup_log.status_line(archive, backup.configured_repo()))
        for item in report.inventory:
            print(f"{item['id']}  {item['recorded_at_candidate'] or '-':25}  {item['size_bytes']:>10} B  "
                  f"x{item['occurrences']}  {item['recorded_at_status']:11}  {'local' if item['local'] else '-'}")
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    report = verifier.verify(arch.open_archive(_require_root(args)))
    for line in report.problems:
        print(f"PROBLEM: {line}")
    for line in report.notes:
        print(f"note: {line}")
    print(f"checked {report.checked} record(s), {len(report.problems)} problem(s)")
    return 1 if report.problems else 0


def cmd_migrate(args: argparse.Namespace) -> int:
    archive = arch.open_archive(_require_root(args))
    changed = migrate.migrate(archive, dry_run=args.dry_run)
    for rec_id, old_schema, old, new in changed:
        time = "time unchanged" if new == old else (
            f"{old.get('recorded_at_candidate') or '-'} -> {new['recorded_at_candidate'] or '-'}"
            f"  ({new['recorded_at_basis']})")
        print(f"{rec_id}  schema {old_schema}  {time}")
    print(("dry run: " if args.dry_run else "") + f"{len(changed)} record(s) moved to schema {RECORD_SCHEMA}")
    if not args.dry_run:
        _after_write(args, archive)
    return 0


def _date(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected YYYY-MM-DD, got {text!r}") from None


def cmd_clock_check(args: argparse.Namespace) -> int:
    archive = arch.open_archive(_require_root(args))
    check, warnings, changed = migrate.add_clock_check(
        archive, args.device, args.offset, args.checked_on, args.valid_from)
    for line in warnings:
        print(f"warning: {line}")
    print(f"{args.device}: clock offset {check['offset']} trusted from {check['valid_from']} "
          f"until {check['valid_until']} (next time change)")
    for rec_id, old, new in changed:
        print(f"{rec_id}  {old.get('recorded_at_candidate') or '-'} -> {new['recorded_at_candidate'] or '-'}"
              f"  ({new['recorded_at_status']})")
    print(f"{len(changed)} record(s) updated")
    _after_write(args, archive)
    return 0


def cmd_timeline(args: argparse.Namespace) -> int:
    archive = arch.open_archive(_require_root(args))
    _print_timeline(timeline.update(archive, Path(args.timeline), rebuild=args.rebuild))
    return 0


def cmd_backup(args: argparse.Namespace) -> int:
    """Any result except a logged snapshot prints NOT REMOTELY PROTECTED and exits non-zero."""
    try:
        print(f"backing up to {args.repo} ...", flush=True)
        snapshot = backup.run_backup(_require_root(args), args.repo, Path(args.password_file))
    except backup.LogNotWritten as exc:
        print(f"warning: {exc}")
        print("`list` and `import` will not show this backup. Fix the State root and run backup again.")
        return 1
    except (arch.ArchiveError, backup.BackupFailed, OSError) as exc:
        print(f"error: {exc}")
        print(backup.NOT_PROTECTED)
        return 1
    except KeyboardInterrupt:
        print("interrupted")
        print(backup.NOT_PROTECTED)
        return 130
    print(f"backup ok: snapshot {snapshot}")
    archive = arch.open_archive(_require_root(args))
    print(backup_log.status_line(archive, args.repo))
    print(backup_log.restore_test_line(archive.root, args.repo))
    print("A backup is not proof of recovery. Run restore-test.")
    return 0


def restore_test_name_list_line(state: str) -> str:
    """One line on the Name list since the Snapshot. No state fails the restore-test."""
    return {
        "unchanged": "Name list: unchanged since the Snapshot",
        "changed": "Name list: changed since the Snapshot (run backup)",
        "added": "Name list: added since the Snapshot (run backup)",
        "missing": f"warning: Name list: in the Snapshot, but {names.FILE} is missing from the Archive root",
        "none": "Name list: none in the Snapshot or the Archive root",
    }[state]


def cmd_restore_test(args: argparse.Namespace) -> int:
    """Exit 0 only when the Snapshot restored, every hash matched and the folder was deleted."""
    try:
        print(f"restore-test from {args.repo} ...", flush=True)
        report = restore_test.run_restore_test(_require_root(args), args.repo, Path(args.password_file))
    except (arch.ArchiveError, backup.BackupFailed, restore_test.RestoreTestFailed, OSError) as exc:
        print(f"error: {exc}")
        print(restore_test.FAILED)
        return 1
    except KeyboardInterrupt:
        print("interrupted")
        print(restore_test.FAILED)
        return 130
    print(f"Snapshot {report.snapshot_id[:8]} of {report.snapshot_path} at {report.snapshot_time}")
    print(f"restored to {report.restore_dir} (mode 700): {report.originals} Originals match their hash, "
          f"{report.records} Records, verify found 0 problems")
    print(f"Since the Snapshot: {len(report.added)} Records added, {len(report.changed)} changed, "
          f"{len(report.missing)} missing from the Archive root")
    for label, ids in (("changed", report.changed), ("missing", report.missing)):
        for rec_id in ids:
            print(f"  {label}: {rec_id}")
    if report.missing:
        print("warning: Records in the Snapshot are missing from the Archive root. Run verify.")
    print(restore_test_name_list_line(report.name_list))
    if report.cleanup_error:
        print(restore_test.FAILED)
        return 1
    counts = {"originals": report.originals, "records": report.records, "added": len(report.added),
              "changed": len(report.changed), "missing": len(report.missing)}
    try:
        backup_log.record_restore_test(datetime.now(timezone.utc), Path(report.snapshot_path), args.repo,
                                       report.snapshot_id, report.snapshot_time, counts, report.name_list)
    except (OSError, ValueError) as exc:
        print(f"warning: the restore-test passed, but its log was not written: {exc}")
        print("Fix the State root and run restore-test again.")
        return 1
    print("restore-test ok. The restore folder is deleted.")
    return 0


def _make_backend(args: argparse.Namespace, archive: arch.Archive) -> asr.Backend:
    """faster-whisper only. Never fall back to the dummy: its entries would be permanent.

    With `name_list` on, the Name list must exist and parse before the slow model load.
    Only counts and a hash prefix are printed, never a word of the list.
    """
    from . import asr_faster_whisper as fw

    config = fw.load_config({"model": args.model, "device": args.device, "language": args.language,
                             "multilingual": args.multilingual, "languages": _language_list(args.languages),
                             "name_list": args.name_list})
    name_list = None
    if config.name_list:
        name_list = names.load(archive.root, notice=lambda line: print(line, flush=True))
        if name_list is None:
            raise arch.ArchiveError(f"name_list is on, but {names.path_in(archive.root)} does not exist "
                                    f"(use --no-name-list, or set name_list = false in asr.toml)")
    print(f"loading {config.model} (device {config.device})", flush=True)
    backend = fw.FasterWhisperBackend(config, notice=lambda line: print(line, flush=True),
                                      hotwords=names.hotwords(name_list) if name_list else None,
                                      name_list_sha256=name_list.sha256 if name_list else None)
    if name_list:
        for line in names.status_lines(name_list, backend.hotwords_tokens):
            print(line, flush=True)
    return backend


def cmd_transcribe(args: argparse.Namespace) -> int:
    """Prints counts and timings only, never transcript text (ADR 0004)."""
    if args.pending == bool(args.again):
        raise arch.ArchiveError("use exactly one of --pending or --again")
    if args.again and bool(args.ids) == args.all:
        raise arch.ArchiveError("--again needs Record ids or --all, not both")
    if args.pending and (args.ids or args.all):
        raise arch.ArchiveError("--pending takes no Record ids; use --again <id>")
    if args.again and (args.retry_failed or args.limit is not None):
        raise arch.ArchiveError("--retry-failed and --limit work only with --pending")
    archive = arch.open_archive(_require_root(args))
    migrate.require_current_schema(archive, "transcribe")  # before the slow model load
    if backup_log.last_good_backup(archive.root, backup.configured_repo()) is None:
        print(backup.NOT_PROTECTED)
    if args.pending:
        ids = transcribe.select_pending(archive, args.retry_failed, args.limit)
    else:
        ids = transcribe.select_all(archive) if args.all else args.ids
    if not ids:
        print("0 Record(s) to transcribe")
        print(backup_log.status_line(archive, backup.configured_repo()))
        return 0
    backend = _make_backend(args, archive)
    print(f"{len(ids)} Record(s) to transcribe with {backend.model} on {backend.device}/{backend.compute_type}",
          flush=True)
    try:
        outcomes = transcribe.transcribe_records(archive, backend, ids, again=bool(args.again),
                                                 notice=lambda line: print(line, flush=True))
    except KeyboardInterrupt:
        print("interrupted: the current Record is left as it was")
        print(backup_log.status_line(archive, backup.configured_repo()))
        return 130
    counts: dict[str, int] = {}
    for item in outcomes:
        counts[item.status] = counts.get(item.status, 0) + 1
    total = sum(o.elapsed_seconds or 0 for o in outcomes)
    print((", ".join(f"{n} {status}" for status, n in sorted(counts.items())) or "nothing to do")
          + f"; ASR time {total:.1f}s")
    print(backup_log.status_line(archive, backup.configured_repo()))
    return 1 if counts.get("error") or counts.get("failed") else 0


def cmd_correct(args: argparse.Namespace) -> int:
    """Adds a Correction. Prints ids only, never text."""
    archive = arch.open_archive(_require_root(args))
    based_on, shown = correct.prepare(archive, args.id)
    if args.from_file:
        try:
            new_text = Path(args.from_file).read_text(encoding="utf-8")
        except (OSError, ValueError) as exc:
            raise arch.ArchiveError(f"cannot read {args.from_file}: {exc}") from None
    else:
        old_files = correct.old_edit_files()
        if old_files:
            print(f"note: {len(old_files)} old file(s) in {old_files[0].parent} may hold transcript text; "
                  "delete them when you no longer need them", file=sys.stderr)
        new_text = correct.edit_in_editor(shown)
    try:
        outcome = correct.add_correction(archive, args.id, based_on, shown, new_text, args.note or "")
    except BaseException:
        if not args.from_file:
            saved = correct.rescue_copy(new_text)
            print(f"your text is saved in {saved} (mode 600); add it later with: "
                  f"voice-archive correct <id> --from-file {saved}", file=sys.stderr)
        raise
    if outcome.status == "added":
        print(f"{args.id}  Correction {outcome.correction_id} added (based on {based_on})")
        print(backup_log.status_line(archive, backup.configured_repo()))
        return 0
    print(f"{args.id}  {outcome.detail}")
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    """Prints transcript text (`list --lines` prints only Spans and Summary lines). Changes nothing."""
    archive = arch.open_archive(_require_root(args))
    for line in correct.show_text(archive, args.id, args.all):
        print(line)
    return 0


def cmd_review(args: argparse.Namespace) -> int:
    from . import review_page

    review_page.run(arch.open_archive(_require_root(args)), args.record_id)
    return 0


_DECIDE = {"accept": "accepted", "edit": "edited", "dismiss": "dismissed"}


def cmd_decide(args: argparse.Namespace) -> int:
    """One decision on one Item (ADR 0007 amendment B3). Prints ids, never text. A refusal is exit 1."""
    archive = arch.open_archive(_require_root(args))
    if args.action != "edit" and (args.type is not None or args.summary is not None):
        raise arch.ArchiveError("--type and --summary work only with edit")
    if args.action == "edit" and args.type is None:
        raise arch.ArchiveError("edit needs --type (give the same type to keep it)")
    try:
        if args.action == "reopen":
            removed = review.reopen(archive, args.id, args.item, args.run, by=args.by)
            print(f"{args.id}  {args.item}  reopened ({removed} removed) by the {args.by}")
            return 0
        seen = review.seen_now(archive, args.id, args.item, args.run)
        review.decide(archive, args.id, args.item, seen, _DECIDE[args.action], by=args.by,
                      new_type=args.type, new_summary=args.summary)
    except review.ReviewError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    print(f"{args.id}  {args.item}  {_DECIDE[args.action]} by the {args.by}")
    return 0


def _items_test_sample(archive: arch.Archive) -> frozenset[str]:
    folder = sampling.labels_folder(archive)
    sample = folder / labels.SAMPLE_NAME
    if folder.is_symlink() or sample.is_symlink() or sample.exists():
        return frozenset(labels.read_sample(archive)["test"])
    return frozenset()


def _todo_pass_skip(archive: arch.Archive) -> frozenset[str]:
    """Labelled clips stay out of the Todo pass (ADR 0008 Q13, T1 grilling Q2): every id in labels/sample.jsonl and
    in labels/excluded.txt. A missing labels folder or file means none; a link or a bad file stops the run."""
    folder = sampling.labels_folder(archive)
    skip: set[str] = set()
    sample = folder / labels.SAMPLE_NAME
    if folder.is_symlink() or sample.is_symlink() or sample.exists():
        for ids in labels.read_sample(archive).values():
            skip.update(ids)
    excluded = folder / sampling.EXCLUDED_NAME
    if folder.is_symlink() or excluded.is_symlink() or excluded.exists():
        skip.update(sampling.read_excluded(archive))
    return frozenset(skip)


def cmd_items(args: argparse.Namespace) -> int:
    """Items from the newest Transcription (ADR 0006). Prints ids and counts, never text.

    The cloud is used only when items.toml says `cloud = true`; no flag turns it on (plan Q3).
    """
    if args.todo_rerun:
        return _todo_rerun(args)
    if args.dry_run:
        raise arch.ArchiveError("--dry-run works only with --todo-rerun")
    if args.pending == bool(args.again):
        raise arch.ArchiveError("use exactly one of --pending or --again")
    if args.again and bool(args.ids) == args.all:
        raise arch.ArchiveError("--again needs Record ids or --all, not both")
    if args.pending and (args.ids or args.all):
        raise arch.ArchiveError("--pending takes no Record ids; use --again <id>")
    if args.again and args.limit is not None:
        raise arch.ArchiveError("--limit works only with --pending")
    if args.again and args.keep_unread_before is not None:
        raise arch.ArchiveError("--keep-unread-before works only with --pending")
    if args.cloud_only and (not args.again or args.all or len(args.ids) != 1):
        raise arch.ArchiveError("--cloud-only requires --again with one explicit Record id")
    archive = arch.open_archive(_require_root(args))
    migrate.require_current_schema(archive, "items")
    config = cloud.load_config()
    if args.cloud_only:
        if not config.cloud:
            raise arch.ArchiveError("--cloud-only requires cloud = true in items.toml")
        if args.ids[0] in _items_test_sample(archive):
            raise arch.ArchiveError("Record is in the test sample; existing Items kept")
    client = items.ollama_client(config.ollama_host)  # refuses a host that is not this machine
    route = cloud.route(config)  # with cloud = true: key and send-log checks before any send (exit 2)
    todo_pass_on = route is not None and config.todo_pass  # ADR 0008: never without cloud = true
    pass_skip = _todo_pass_skip(archive) if todo_pass_on else frozenset()
    if backup_log.last_good_backup(archive.root, backup.configured_repo()) is None:
        print(backup.NOT_PROTECTED)
    if args.pending:
        excluded = frozenset()
        held_test = frozenset()
        if args.keep_unread_before is not None:
            folder = sampling.labels_folder(archive)
            path = folder / sampling.EXCLUDED_NAME
            if folder.is_symlink() or path.is_symlink() or path.exists():
                excluded = frozenset(sampling.read_excluded(archive))
            held_test = _items_test_sample(archive)
        ids = items.select_pending(archive, args.limit, cloud_on=route is not None,
                                   keep_unread_before=args.keep_unread_before, label_excluded=excluded,
                                   held_test=held_test, todo_pass_on=todo_pass_on)
    else:
        ids = items.select_all(archive) if args.all else args.ids
    if not ids:
        print("0 Record(s) to run")
        print(backup_log.status_line(archive, backup.configured_repo()))
        return 0
    pass_note = f"; Todo pass {todo_pass.MODEL} (reasoning {todo_pass.REASONING})" if todo_pass_on else ""
    if route is None:
        print(f"{len(ids)} Record(s), local model {config.local_model}", flush=True)
    elif args.cloud_only:
        print(f"1 Record(s), cloud {route.model} (reasoning {route.reasoning}){pass_note}; "
              f"replaces local Items on success; each send is logged in {route.log_path}", flush=True)
    else:
        print(f"{len(ids)} Record(s), cloud {route.model} (reasoning {route.reasoning}){pass_note}, "
              f"fallback local model {config.local_model}; each send is logged in {route.log_path}", flush=True)
    try:
        outcomes = items.run_items(archive, ids, bool(args.again), client, model=config.local_model,
                                   notice=lambda line: print(line, flush=True), cloud=route,
                                   name_list_sha256=args.name_list_sha256, cloud_only=args.cloud_only,
                                   todo_pass=todo_pass_on, pass_skip=pass_skip)
    except KeyboardInterrupt:
        print("interrupted: the current Record is left as it was")
        print(backup_log.status_line(archive, backup.configured_repo()))
        return 130
    counts: dict[str, int] = {}
    for item in outcomes:
        counts[item.status] = counts.get(item.status, 0) + 1
    pass_failed = sum(1 for item in outcomes if item.todo_pass == "failed")
    print(", ".join(f"{n} {status}" for status, n in sorted(counts.items())) or "nothing to do")
    if pass_failed:
        print(f"{pass_failed} Todo pass failed: retry mark set; run va items --pending again later")
    print(backup_log.status_line(archive, backup.configured_repo()))
    return 1 if counts.get("pending") or counts.get("error") or pass_failed else 0


def _group_counts(plan: list[tuple[str, str]]) -> str:
    counts = {group: 0 for group in items.RERUN_GROUPS}
    for _, group in plan:
        counts[group] += 1
    sends = ", ".join(f"{group} {counts[group]}" for group in items.RERUN_GROUPS[:2])
    skips = ", ".join(f"{group} {counts[group]}" for group in items.RERUN_GROUPS[2:])
    return f"{len(plan)} Record(s): {sends}; skipped: {skips}"


def _todo_rerun(args: argparse.Namespace) -> int:
    """The Todo-pass re-run (ADR 0008 Q12-Q17, slice T2): `va items --todo-rerun [--dry-run]`. Ids and counts only.

    The dry run needs no switch, sends nothing and writes nothing. The run needs cloud = true and todo_pass = true.
    """
    if args.pending or args.again or args.ids or args.all or args.limit is not None \
            or args.keep_unread_before is not None or args.cloud_only:
        raise arch.ArchiveError("--todo-rerun takes no Record ids and no --pending, --again, --all, --limit, "
                                "--keep-unread-before or --cloud-only")
    archive = arch.open_archive(_require_root(args))
    migrate.require_current_schema(archive, "items")
    config = cloud.load_config()
    todo_pass.check_prompt()  # before any send; also in the dry run
    skip = _todo_pass_skip(archive)
    plan = items.rerun_plan(archive, skip)
    unreadable = sum(1 for _, group in plan if group == "unreadable")
    if args.dry_run:
        print("Todo-pass re-run, dry run: nothing sent, nothing written")
        print(f"items.toml: cloud = {str(config.cloud).lower()}, todo_pass = {str(config.todo_pass).lower()}")
        for rec_id, group in plan:
            print(f"{rec_id}  {group}")
        print(_group_counts(plan))
        return 1 if unreadable else 0
    if not (config.cloud and config.todo_pass):
        raise arch.ArchiveError("--todo-rerun needs cloud = true and todo_pass = true in items.toml; nothing was sent")
    route = cloud.route(config)  # key and send-log checks before any send (exit 2)
    if backup_log.last_good_backup(archive.root, backup.configured_repo()) is None:
        print(backup.NOT_PROTECTED)
    print(_group_counts(plan))
    sending = sum(1 for _, group in plan if group in items.RERUN_GROUPS[:2])
    print(f"{sending} Record(s) to send: cloud {route.model} (reasoning {route.reasoning}) for notes2; "
          f"Todo pass {todo_pass.MODEL} (reasoning {todo_pass.REASONING}); no local fallback; "
          f"each send is logged in {route.log_path}", flush=True)
    try:
        outcomes = items.run_todo_rerun(archive, plan, route, notice=lambda line: print(line, flush=True),
                                        name_list_sha256=args.name_list_sha256,
                                        pass_skip=skip)
    except KeyboardInterrupt:
        print("interrupted: the current Record is left as it was")
        print(backup_log.status_line(archive, backup.configured_repo()))
        return 130
    counts: dict[str, int] = {}
    for item in outcomes:
        counts[item.status] = counts.get(item.status, 0) + 1
    pass_failed = sum(1 for item in outcomes if item.todo_pass == "failed")
    print(", ".join(f"{n} {status}" for status, n in sorted(counts.items())) or "nothing to do")
    if pass_failed:
        print(f"{pass_failed} Todo pass failed: retry mark set; run va items --pending later")
    if counts.get("not sent"):
        print(f"{counts['not sent']} not sent: run va items --todo-rerun again")
    print(backup_log.status_line(archive, backup.configured_repo()))
    failed = counts.get("pending") or counts.get("error") or counts.get("not sent") or pass_failed or unreadable
    return 1 if failed else 0


def cmd_local(args: argparse.Namespace) -> int:
    """Sets or clears the `local` flag. Prints ids only."""
    archive = arch.open_archive(_require_root(args))
    for outcome in local.set_local(archive, args.ids, off=args.off):
        print(f"{outcome.record_id}  {outcome.status}" + (f"  ({outcome.detail})" if outcome.detail else ""))
    return 0


def cmd_path(args: argparse.Namespace) -> int:
    """Prints the Original's absolute path per Record id, so the owner can play the audio. No text."""
    archive = arch.open_archive(_require_root(args))
    status = 0
    for rec_id in args.ids:
        record_path = rec.find_record_path(archive, rec_id)
        if record_path is None:
            print(f"{rec_id}  no such Record", file=sys.stderr)
            status = 2
            continue
        print(f"{rec_id}  {archive.root / rec.load_record(record_path)['audio']['relative_path']}")
    return status


def cmd_benchmark(args: argparse.Namespace) -> int:
    """Writes a private report with text; prints counts, timings and the report path only."""
    archive = arch.open_archive(_require_root(args))
    configs = benchmark.configs_for(benchmark.parse_list(args.models, "models"), args.device,
                                    _language_list(args.languages), args.condition_on_previous_text)
    setups = benchmark.parse_setups(args.language, args.multilingual, configs[0], args.name_list)
    vads = benchmark.parse_vads(args.vad)
    try:
        path = benchmark.run_benchmark(archive, args.ids, configs, vads,
                                       notice=lambda line: print(line, flush=True), setups=setups)
    except KeyboardInterrupt:
        return 130
    except OSError as exc:
        print(f"error: report not written: {exc}")
        return 1
    print(f"report: {path} (mode 600)")
    print(benchmark.PRIVATE_NOTE)
    print("No Record was changed.")
    return 0


def cmd_reading(args: argparse.Namespace) -> int:
    """Writes private HTML pages (text and audio copies) in the State root; prints counts and paths only."""
    if args.clean:
        if args.ids or args.all or args.sample is not None:
            raise arch.ArchiveError("--clean takes no Record ids, --all or --sample")
        folder = reading.clean()
        print(f"deleted {folder}" if folder else "no reading folder")
        return 0
    archive = arch.open_archive(_require_root(args))
    ids = reading.select(archive, args.ids, args.all, args.sample, args.seed)
    if not ids:
        raise arch.ArchiveError("no Records selected")
    try:
        result = reading.run_reading(archive, ids, notice=lambda line: print(line, flush=True))
    except KeyboardInterrupt:
        return 130
    except OSError as exc:
        print(f"error: pages not written: {exc.strerror or type(exc).__name__}", file=sys.stderr)
        return 1
    if not result.pages:
        print("No page written.")
        return 1
    for line in reading.closing_lines(result):
        print(line)
    return 1 if result.problems else 0


def cmd_sample(args: argparse.Namespace) -> int:
    """Picks the 30 clips of the labelled test (--test-only: the 19 Round 2 clips) from Record metadata; prints
    counts and ids only."""
    archive = arch.open_archive(_require_root(args))
    if args.seed is None:
        args.seed = sampling.ROUND_2_SEED if args.test_only else sampling.ROUND_1_SEED
    plan = sampling.build_plan(archive, args.seed, test_only=args.test_only)
    for line in sampling.report_lines(plan):
        print(line)
    if args.dry_run:
        print("Dry run: nothing written.")
        return 0
    path = sampling.write_plan(archive, plan, force=args.force)
    print(f"written: {path} (mode 600). The sample is frozen.")
    return 0


def cmd_labels(args: argparse.Namespace) -> int:
    """Checks the agent's text Labels against sample.jsonl; prints counts and ids only (ADR 0005 (u))."""
    archive = arch.open_archive(_require_root(args))
    reports = labels.check(archive)
    for line in labels.report_lines(reports):
        print(line)
    return 1 if labels.has_problems(reports) else 0


def cmd_score(args: argparse.Namespace) -> int:
    """Score the frozen test Labels against a stored Items run."""
    try:
        archive = arch.open_archive(_require_root(args))
        report = scoring.score(archive, args.test_sha256, args.engine, args.exports,
                               write_tasks=args.write_tasks, tasks_weeks=args.tasks_weeks,
                               name_list_sha256=args.name_list_sha256)
    except scoring.ScoringError as exc:
        print(json.dumps(exc.report), file=sys.stderr)
        return 2
    except (arch.ArchiveError, OSError, ValueError):
        print(json.dumps({"error": "unreadable_archive", "problems": 1, "record_ids": []}), file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2))
    mark = report["extraction_mark"]["pass"]
    return int(mark is False or (args.engine == "cloud" and report["unsupported_date_fields"] > 0))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="voice-archive", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init", help="create an empty archive")
    _archive_arg(init)
    init.set_defaults(func=cmd_init)

    imp = sub.add_parser("import", help="copy audio from a folder into the archive")
    _archive_arg(imp)
    imp.add_argument("folder", help="folder with exported audio (never modified)")
    imp.add_argument("--dry-run", action="store_true", help="show what would happen, write nothing")
    imp.add_argument("--device", default="unknown", help="source device name (default: unknown)")
    imp.add_argument("--recursive", action="store_true", help="also scan sub-folders (symlinks not followed)")
    _timeline_arg(imp)
    imp.set_defaults(func=cmd_import)

    lst = sub.add_parser("list", help="list records")
    _archive_arg(lst)
    listing = lst.add_mutually_exclusive_group()
    listing.add_argument("--json", action="store_true", help="deterministic machine-readable inventory")
    listing.add_argument("--library", action="store_true", help="JSON library rows with private machine-written topics")
    listing.add_argument("--lines", action="store_true",
                         help="JSON rows of all Items with private Summary lines and Spans (prints text)")
    lst.set_defaults(func=cmd_list)

    ver = sub.add_parser("verify", help="check hashes and references, change nothing")
    _archive_arg(ver)
    ver.set_defaults(func=cmd_verify)

    mig = sub.add_parser("migrate", help="move schema 1 to 3 records to schema 4 (raw values kept)")
    _archive_arg(mig)
    mig.add_argument("--dry-run", action="store_true", help="show the changes, write nothing")
    _timeline_arg(mig)
    mig.set_defaults(func=cmd_migrate)

    clk = sub.add_parser("clock-check", help="record that a device clock was right on a date (ADR 0001)")
    _archive_arg(clk)
    clk.add_argument("--device", required=True, help="device name used at import, e.g. kodak-vrc550")
    clk.add_argument("--offset", required=True, help="UTC offset the device clock runs on, e.g. +02:00")
    clk.add_argument("--checked-on", required=True, type=_date, help="date you compared the clock (YYYY-MM-DD)")
    clk.add_argument("--valid-from", type=_date, help="start of trust (default: last time change before the check)")
    _timeline_arg(clk)
    clk.set_defaults(func=cmd_clock_check)

    tl = sub.add_parser("timeline", help="update the Timeline folder of copies ordered by Recorded time")
    _archive_arg(tl)
    _timeline_arg(tl, optional=False)
    tl.add_argument("--rebuild", action="store_true", help="recopy every file (refused if foreign files exist)")
    tl.set_defaults(func=cmd_timeline)

    bk = sub.add_parser("backup", help="restic snapshot of the Archive root to the off-site repository (ADR 0003)")
    _archive_arg(bk)
    _repo_args(bk)
    bk.set_defaults(func=cmd_backup)

    rt = sub.add_parser("restore-test", help="restic check, restore the latest Snapshot to a temporary folder, "
                                             "check every hash, delete the folder")
    _archive_arg(rt)
    _repo_args(rt)
    rt.set_defaults(func=cmd_restore_test)
    trn = sub.add_parser("transcribe", help="add machine-caption Transcriptions (local ASR, ADR 0004)")
    _archive_arg(trn)
    trn.add_argument("ids", nargs="*", help="Record ids (with --again)")
    trn.add_argument("--pending", action="store_true", help="transcribe pending Records; never touches done ones")
    trn.add_argument("--again", action="store_true", help="add a new Transcription; older ones are kept")
    trn.add_argument("--all", action="store_true", help="with --again: every Record")
    trn.add_argument("--retry-failed", action="store_true", help="with --pending: also failed Records")
    trn.add_argument("--limit", type=_positive_int, help="with --pending: at most N Records")
    trn.add_argument("--model", help="model folder name under model_dir (default from asr.toml)")
    trn.add_argument("--device", choices=("auto", "cuda", "cpu"), help="default from asr.toml (auto)")
    _language_args(trn)
    trn.add_argument("--name-list", action=argparse.BooleanOptionalAction, default=None,
                     help=f"give the words of <Archive root>/{names.FILE} to the engine as hotwords; "
                          f"default from asr.toml (off)")
    trn.set_defaults(func=cmd_transcribe)
    cor = sub.add_parser("correct", help="add a Correction (your full text); the Transcription is kept")
    _archive_arg(cor)
    cor.add_argument("id", help="Record id")
    cor.add_argument("--from-file", help="read the new text from this file instead of $EDITOR")
    cor.add_argument("--note", help="short note stored with the Correction")
    cor.set_defaults(func=cmd_correct)

    shw = sub.add_parser("show", help="print the current text and the list of versions (prints text)")
    _archive_arg(shw)
    shw.add_argument("id", help="Record id")
    shw.add_argument("--all", action="store_true", help="print the text of every version")
    shw.set_defaults(func=cmd_show)

    itm = sub.add_parser("items", help="make Items and Summary lines from the Transcription (local model; Privatemode "
                                       "only with cloud = true in items.toml, ADR 0006)")
    _archive_arg(itm)
    itm.add_argument("ids", nargs="*", help="Record ids (with --again)")
    itm.add_argument("--pending", action="store_true", help="Records with a Transcription and no Items yet")
    itm.add_argument("--again", action="store_true", help="replace the stored Items (not when an Item has a decision)")
    itm.add_argument("--cloud-only", action="store_true",
                     help="with --again and one id: replace a local result only after a successful cloud run")
    itm.add_argument("--all", action="store_true", help="with --again: every Record")
    itm.add_argument("--limit", type=_positive_int, help="with --pending: at most N Records")
    itm.add_argument("--keep-unread-before", type=_date, metavar="DATE",
                     help="with --pending: keep older unread Records available for a holdout")
    itm.add_argument("--name-list-sha256", metavar="H", help="require the Name list with this SHA-256 before Items run")
    itm.add_argument("--todo-rerun", action="store_true",
                     help="the one Todo-pass re-run of Records with Items (ADR 0008): add-only on cloud notes2, "
                          "notes2 and the pass on notes; needs cloud = true and todo_pass = true")
    itm.add_argument("--dry-run", action="store_true", help="with --todo-rerun: print ids and groups, send nothing")
    itm.set_defaults(func=cmd_items)

    rev = sub.add_parser("review", help="review open Items in a local browser")
    _archive_arg(rev)
    rev.add_argument("record_id", nargs="?", metavar="RECORD_ID", help="review only this Record")
    rev.set_defaults(func=cmd_review)

    dec = sub.add_parser("decide", help="accept, edit, dismiss or reopen one Item (ADR 0007); prints no text")
    _archive_arg(dec)
    dec.add_argument("id", help="Record id")
    dec.add_argument("item", help="Item id, as `show` prints it (it-1 ...)")
    dec.add_argument("action", choices=("accept", "edit", "dismiss", "reopen"))
    dec.add_argument("--by", required=True, choices=review.DECIDERS, help="who decides: owner or agent")
    dec.add_argument("--run", required=True, help="the Items run time that `show` prints; a newer run refuses")
    dec.add_argument("--type", choices=items.TYPES, help="with edit: the new type")
    dec.add_argument("--summary", help="with edit: the new Summary line (one line)")
    dec.set_defaults(func=cmd_decide)

    loc = sub.add_parser("local", help="keep Records on the local model for Items (never sent to the cloud, ADR 0006)")
    _archive_arg(loc)
    loc.add_argument("ids", nargs="+", help="Record ids")
    loc.add_argument("--off", action="store_true", help="clear the flag")
    loc.set_defaults(func=cmd_local)

    pth = sub.add_parser("path", help="print the Original's path for Record ids (to play the audio); no text")
    _archive_arg(pth)
    pth.add_argument("ids", nargs="+", help="Record ids")
    pth.set_defaults(func=cmd_path)

    bm = sub.add_parser("benchmark", help="compare models and VAD on chosen Records; writes a private "
                                          "report (with text) in the State root, changes no Record")
    _archive_arg(bm)
    bm.add_argument("ids", nargs="+", help="Record ids to use as clips")
    bm.add_argument("--models", default="large-v3,large-v3-turbo",
                    help="comma-separated model folder names (default large-v3,large-v3-turbo)")
    bm.add_argument("--vad", default="on,off", help="on, off or on,off (default on,off)")
    bm.add_argument("--device", choices=("auto", "cuda", "cpu"), help="default from asr.toml (auto)")
    bm.add_argument("--condition-on-previous-text", action=argparse.BooleanOptionalAction, default=None,
                    help="--no-condition-on-previous-text: less repetition looping, text less consistent "
                         "across windows; default from asr.toml (on)")
    _language_args(bm, many=True)
    bm.add_argument("--name-list", help=f"on, off or on,off: the words of <Archive root>/{names.FILE} as "
                                        f"hotwords; default from asr.toml (off)")
    bm.set_defaults(func=cmd_benchmark)

    rd = sub.add_parser("reading", help="write local HTML pages: transcript segments that play the audio from "
                                        "a click (private: text and audio copies in the State root)")
    _archive_arg(rd)
    rd.add_argument("ids", nargs="*", help="Record ids")
    rd.add_argument("--all", action="store_true", help="every Record")
    rd.add_argument("--sample", type=_positive_int, metavar="N",
                    help="N Records that have a Transcription, picked by --seed")
    rd.add_argument("--seed", type=int, default=0, help="seed for --sample (default 0; same seed, same Records)")
    rd.add_argument("--clean", action="store_true", help="delete the reading folder and its audio copies")
    rd.set_defaults(func=cmd_reading)

    sm = sub.add_parser("sample", help="pick the 30 clips (19 with --test-only) of the labelled test from Record "
                                       "metadata and freeze "
                                       "them in <Archive root>/labels/sample.jsonl (counts and ids only)")
    _archive_arg(sm)
    sm.add_argument("--seed", type=int, default=None,
                    help="seed (default 0, or 2 with --test-only; same seed, same clips)")
    sm.add_argument("--test-only", action="store_true",
                    help="Round 2 (ADR 0005 (ak)): 19 test clips only, short 4, medium 3, long 12, seed 2 only")
    sm.add_argument("--dry-run", action="store_true", help="show the choice and the counts, write nothing")
    sm.add_argument("--force", action="store_true",
                    help="replace an existing sample.jsonl (refused while other label files exist)")
    sm.set_defaults(func=cmd_sample)

    lb = sub.add_parser("labels", help="check the agent's text Labels in <Archive root>/labels/ against "
                                       "sample.jsonl (counts and ids only; exit 1 on a problem)")
    _archive_arg(lb)
    lb.set_defaults(func=cmd_labels)

    sc = sub.add_parser("score", help="score stored Items against the frozen test Labels (counts and IDs only)")
    _archive_arg(sc)
    sc.add_argument("--test-sha256", required=True, help="frozen SHA-256 from the LOG")
    sc.add_argument("--name-list-sha256", metavar="H", help="require the stored Name list SHA-256 on every run")
    sc.add_argument("--engine", choices=("cloud", "local"), default="cloud",
                    help="stored Items run to expect (local reports counts only)")
    evidence = sc.add_mutually_exclusive_group()
    evidence.add_argument("--exports", type=Path, help="optional JSON file of exported Todo IDs and weeks observed")
    evidence.add_argument("--write-tasks", action="store_true",
                          help="write the cloud Todo list and its evidence without a weekly rate")
    evidence.add_argument("--tasks-weeks", type=_positive_int, metavar="N",
                          help="write the cloud Todo list and its evidence to the State root for N observed weeks")
    sc.set_defaults(func=cmd_score)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (arch.ArchiveError, RecordError) as exc:  # messages carry field names, never transcript text
        print(f"error: {exc}", file=sys.stderr)
        return 2
