"""Command line interface: init, import, list, verify, migrate."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import archive as arch
from . import importer, migrate, verify as verifier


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


def cmd_init(args: argparse.Namespace) -> int:
    archive, created = arch.init_archive(_require_root(args))
    print(("created" if created else "already initialized") + f": {archive.root}")
    return 0


def cmd_import(args: argparse.Namespace) -> int:
    archive = arch.open_archive(_require_root(args))
    results = importer.import_folder(
        archive, Path(args.folder), device=args.device, dry_run=args.dry_run, recursive=args.recursive
    )
    counts: dict[str, int] = {}
    for item in results:
        counts[item.status] = counts.get(item.status, 0) + 1
        print(f"{item.status:17} {item.path}" + (f"  ({item.detail})" if item.detail else ""))
    summary = ", ".join(f"{n} {status}" for status, n in sorted(counts.items())) or "nothing found"
    print(("dry run: " if args.dry_run else "") + summary)
    return 1 if counts.get("error") else 0


def cmd_list(args: argparse.Namespace) -> int:
    report = verifier.verify(arch.open_archive(_require_root(args)))
    if args.json:
        print(json.dumps(report.inventory, indent=2, ensure_ascii=False))
    else:
        for item in report.inventory:
            print(f"{item['id']}  {item['recorded_at_candidate'] or '-':25}  {item['size_bytes']:>10} B  "
                  f"x{item['occurrences']}  {item['recorded_at_status']}")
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
    changed = migrate.migrate(arch.open_archive(_require_root(args)), dry_run=args.dry_run)
    for rec_id, old, new in changed:
        print(f"{rec_id}  {old.get('recorded_at_candidate') or '-'} -> {new['recorded_at_candidate'] or '-'}"
              f"  ({new['recorded_at_basis']})")
    print(("dry run: " if args.dry_run else "") + f"{len(changed)} record(s) moved to schema 2")
    return 0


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
    imp.set_defaults(func=cmd_import)

    lst = sub.add_parser("list", help="list records")
    _archive_arg(lst)
    lst.add_argument("--json", action="store_true", help="deterministic machine-readable inventory")
    lst.set_defaults(func=cmd_list)

    ver = sub.add_parser("verify", help="check hashes and references, change nothing")
    _archive_arg(ver)
    ver.set_defaults(func=cmd_verify)

    mig = sub.add_parser("migrate", help="move schema 1 records to schema 2 (raw values kept)")
    _archive_arg(mig)
    mig.add_argument("--dry-run", action="store_true", help="show the changes, write nothing")
    mig.set_defaults(func=cmd_migrate)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except arch.ArchiveError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
