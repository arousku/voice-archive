"""Command line interface: init, import, list, verify."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import archive as arch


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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="voice-archive", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init", help="create an empty archive")
    _archive_arg(init)
    init.set_defaults(func=cmd_init)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except arch.ArchiveError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
