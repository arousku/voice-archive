"""restore-test: prove that the latest Snapshot can be restored (ADR 0003).

restic check, then a full restore of the latest Snapshot into a new temporary folder
(mode 700, not in a sync folder), then hash checks. The folder is deleted even on failure.
This module never writes to the Archive root.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import stat
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from . import archive as arch
from . import backup
from . import name_list as names
from . import records as rec
from . import store
from . import verify as verifier

FAILED = "RESTORE TEST FAILED"
SNAPSHOT_ID = re.compile(r"^[0-9a-f]{64}$")
ORIGINAL_NAME = re.compile(r"^([0-9a-f]{64})\.[A-Za-z0-9]+$")


class RestoreTestFailed(Exception):
    """The Snapshot could not be restored or the restored files are wrong."""


@dataclass
class RestoreReport:
    snapshot_id: str = ""
    snapshot_time: str = ""
    snapshot_path: str = ""
    restore_dir: Path | None = None
    originals: int = 0
    records: int = 0
    added: list[str] = field(default_factory=list)      # Records in the Archive root, not in the Snapshot
    changed: list[str] = field(default_factory=list)    # sidecar bytes differ
    missing: list[str] = field(default_factory=list)    # in the Snapshot, not in the Archive root
    name_list: str = ""  # one of NAME_LIST_STATES; never a failure (older Snapshots have no list)
    cleanup_error: str = ""


def latest_snapshot(stdout: str, root: str) -> tuple[str, str, str]:
    """(id, time, path) from `restic snapshots --json --path <root> latest`.

    The Snapshot must hold exactly `root`. restic's `latest` without --path is the newest
    Snapshot of any Archive root, which once let another Archive's Snapshot pass (M1 review F2).
    """
    try:
        snapshots = json.loads(stdout)
    except ValueError:
        raise RestoreTestFailed("restic snapshots gave output that is not JSON") from None
    if not isinstance(snapshots, list) or not snapshots:
        raise RestoreTestFailed(f"the repository has no Snapshot of {root}: run backup first")
    latest = snapshots[-1]
    snapshot_id = latest.get("id") if isinstance(latest, dict) else None
    paths = latest.get("paths") if isinstance(latest, dict) else None
    if not isinstance(snapshot_id, str) or not SNAPSHOT_ID.match(snapshot_id):
        raise RestoreTestFailed(f"restic snapshots gave no valid snapshot id: {snapshot_id!r}")
    if paths != [root]:
        raise RestoreTestFailed(f"Snapshot {snapshot_id[:8]} holds {paths!r}, not this Archive root {root}")
    return snapshot_id, str(latest.get("time", "?")), root


def check_restored(folder: Path, report: RestoreReport) -> None:
    """Every Original's SHA-256 must equal its file name, and verify must find no problem."""
    try:
        restored = arch.open_archive(folder)
    except arch.ArchiveError as exc:
        raise RestoreTestFailed(f"restored folder is not an archive: {exc}") from None
    bad = []
    for path in sorted(p for p in restored.root.joinpath("originals").rglob("*") if not p.is_dir()):
        rel = path.relative_to(restored.root).as_posix()
        match = ORIGINAL_NAME.match(path.name)
        if path.is_symlink() or not match or path.parent != restored.originals / match.group(1)[:2]:
            bad.append(f"unexpected file in originals: {rel}")
            continue
        sha, _size = store.hash_file(path)
        if sha != match.group(1):
            bad.append(f"hash does not match file name: {rel}")
        report.originals += 1
    result = verifier.verify(restored)
    report.records = result.checked
    bad.extend(result.problems)
    if bad:
        raise RestoreTestFailed("restored files are wrong:\n" + "\n".join(bad))


def compare_records(live: arch.Archive, restored_root: Path, report: RestoreReport) -> None:
    """Which Records changed in the Archive root since the Snapshot. Reads bytes only."""
    restored = arch.Archive(restored_root)

    def sidecars(archive: arch.Archive) -> dict[str, Path]:
        return {p.relative_to(archive.root).as_posix(): p for p in rec.record_files(archive)}

    now, then = sidecars(live), sidecars(restored)
    report.added = sorted(Path(r).stem for r in now.keys() - then.keys())
    report.missing = sorted(Path(r).stem for r in then.keys() - now.keys())
    report.changed = sorted(Path(r).stem for r in now.keys() & then.keys()
                            if now[r].read_bytes() != then[r].read_bytes())


NAME_LIST_STATES = ("unchanged", "changed", "added", "missing", "none")


def compare_name_list(live: arch.Archive, restored_root: Path, report: RestoreReport) -> None:
    """The Name list in the Archive root against the Snapshot, by bytes only (it is private text)."""
    def read(root: Path) -> bytes | None:
        try:
            return names.path_in(root).read_bytes()
        except FileNotFoundError:
            return None

    now, then = read(live.root), read(restored_root)
    if now is None and then is None:
        report.name_list = "none"
    elif then is None:
        report.name_list = "added"
    elif now is None:
        report.name_list = "missing"
    else:
        report.name_list = "unchanged" if now == then else "changed"


def make_restore_dir(live_root: Path) -> Path:
    """A new folder with mode 700, not in a sync folder or git repository, not near the Archive root."""
    parent = arch.check_location(Path(tempfile.gettempdir()), "restore folder")
    if parent.is_relative_to(live_root):
        raise arch.ArchiveError(f"restore folder would be inside the Archive root: {parent}")
    folder = Path(tempfile.mkdtemp(prefix="voice-archive-restore-", dir=parent))
    mode = stat.S_IMODE(folder.stat().st_mode)
    if mode & 0o077:
        remove_tree(folder)
        raise arch.ArchiveError(f"restore folder {folder} has mode {mode:o}, not 700")
    return folder


def remove_tree(folder: Path) -> None:
    """Delete the restored copy. restic restores folder modes, so make folders writable first."""
    for dirpath, dirnames, _files in os.walk(folder):
        for name in dirnames:
            path = os.path.join(dirpath, name)
            if not os.path.islink(path):
                os.chmod(path, 0o700)
    os.chmod(folder, 0o700)
    shutil.rmtree(folder)


def run_restore_test(root: Path, repo: str, password_file: Path,
                     runner: backup.Runner | None = None) -> RestoreReport:
    """Raise ArchiveError, BackupFailed (password file) or RestoreTestFailed on failure.

    If the restore folder cannot be deleted, a warning with its path is printed here,
    because a raised exception carries no report; report.cleanup_error is then set.
    """
    runner = runner or backup.default_runner()
    live = arch.open_archive(root)
    env = backup.restic_env(backup.check_password_file(password_file, live.root))
    report = RestoreReport()

    result = runner(["restic", "-r", repo, "check"], env)
    if result.returncode != 0:
        raise RestoreTestFailed(f"restic check exit {result.returncode}{backup.stderr_tail(result.stderr)}")
    result = runner(["restic", "-r", repo, "snapshots", "--json", "--path", str(live.root), "latest"], env)
    if result.returncode != 0:
        raise RestoreTestFailed(f"restic snapshots exit {result.returncode}{backup.stderr_tail(result.stderr)}")
    report.snapshot_id, report.snapshot_time, report.snapshot_path = latest_snapshot(result.stdout, str(live.root))

    folder = make_restore_dir(live.root)
    report.restore_dir = folder
    try:
        result = runner(["restic", "-r", repo, "restore", f"{report.snapshot_id}:{report.snapshot_path}",
                         "--target", str(folder)], env)
        if result.returncode != 0:
            raise RestoreTestFailed(f"restic restore exit {result.returncode}{backup.stderr_tail(result.stderr)}")
        check_restored(folder, report)
        compare_records(live, folder, report)
        compare_name_list(live, folder, report)
    finally:
        try:
            remove_tree(folder)
        except OSError as exc:
            report.cleanup_error = str(exc)
        if report.cleanup_error or folder.exists():
            report.cleanup_error = report.cleanup_error or "folder still exists"
            print(f"warning: restore folder not deleted ({report.cleanup_error}). "
                  f"It holds private audio. Delete it by hand: {folder}")
    return report
