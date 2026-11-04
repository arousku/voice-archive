"""Timeline: a folder of playable copies ordered by Recorded time. Only reads Originals.

The folder is rebuildable and never backed up. A manifest in the marker file lists the
files this tool made. Other files are left alone; `rebuild` refuses to run while they exist.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path, PurePosixPath

from . import records as rec
from .archive import Archive, ArchiveError, atomic_write_bytes, check_location, dumps_json, writer_lock

MARKER = ".voice-archive-timeline.json"
TIMELINE_SCHEMA = 1
TMP_PREFIX = ".tmp-timeline-"
UNSAFE_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
SHA_RE = re.compile(r"^[0-9a-f]{64}$")


class TimelineError(ArchiveError):
    """The Timeline cannot be updated. Never affects the archive itself."""


@dataclass
class TimelineResult:
    root: Path
    added: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    kept: int = 0
    blocked: list[str] = field(default_factory=list)  # wanted path is taken by a file we did not make


def check_timeline_location(path: Path, archive: Archive) -> Path:
    root = check_location(path)
    archive_root = archive.root.resolve()
    if root == archive_root or root.is_relative_to(archive_root) or archive_root.is_relative_to(root):
        raise TimelineError(f"the Timeline must be outside the archive root and not contain it: {root}")
    return root


def _undated_stem(name: str, rec_id: str) -> str:
    """A safe basename stem from a source file name, or the record id."""
    stem = name.rsplit(".", 1)[0] if "." in name[1:] else name
    if not stem or "/" in stem or "\\" in stem or stem.startswith(".") or ".." in stem:
        return rec_id
    stem = UNSAFE_CHARS.sub("_", stem).rstrip(" .")
    return stem or rec_id


def desired_layout(archive: Archive) -> dict[str, tuple[dict, float | None]]:
    """Map Timeline path -> (Record, mtime timestamp or None). Deterministic."""
    entries = []
    for path in rec.record_files(archive):
        record = rec.load_record(path)
        if record["schema_version"] != rec.RECORD_SCHEMA:
            raise TimelineError("some records use an older schema: run `voice-archive migrate` first")
        ext = PurePosixPath(record["audio"]["relative_path"]).suffix.lower()
        candidate = record["time"].get("recorded_at_candidate")
        if candidate:
            start = datetime.fromisoformat(candidate)
            base = f"{start:%Y-%m-%d}/{start:%H-%M-%S}"
            entries.append(((0, start.replace(tzinfo=None).isoformat(), record["id"]), base, ext, record,
                            start.timestamp()))
        else:
            stem = _undated_stem(record["sources"][0]["source_filename"], record["id"])
            entries.append(((1, stem, record["id"]), f"undated/{stem}", ext, record, None))
    layout: dict[str, tuple[dict, float | None]] = {}
    for _, base, ext, record, stamp in sorted(entries, key=lambda e: e[0]):
        rel, n = f"{base}{ext}", 1
        while rel in layout:
            n += 1
            rel = f"{base}-{n}{ext}"
        layout[rel] = (record, stamp)
    return layout


def _inside(root: Path, rel: str) -> Path:
    """Resolve a manifest path and refuse anything that leaves the Timeline root."""
    pure = PurePosixPath(rel)
    if not pure.parts:
        raise TimelineError(f"unsafe path in Timeline manifest: {rel!r}")
    target = root.joinpath(*pure.parts)
    if not target.parent.resolve().is_relative_to(root):
        raise TimelineError(f"Timeline path leaves the folder: {rel!r}")
    return target


def _load_manifest(root: Path) -> dict[str, str]:
    marker = root / MARKER
    if not marker.exists():
        if any(root.iterdir()):
            raise TimelineError(f"folder is not empty and is not a Timeline: {root}")
        return {}
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
        files = data["files"]
        if data.get("schema_version") != TIMELINE_SCHEMA or not isinstance(files, dict):
            raise ValueError("unexpected shape")
        if not all(isinstance(k, str) and isinstance(v, str) and SHA_RE.match(v) for k, v in files.items()):
            raise ValueError("bad file entry")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise TimelineError(f"unreadable Timeline marker {marker}: {exc}") from None
    for rel in files:
        _inside(root, rel)
    return dict(files)


def _save_manifest(root: Path, files: dict[str, str]) -> None:
    atomic_write_bytes(root / MARKER, dumps_json({
        "schema_version": TIMELINE_SCHEMA,
        "kind": "voice-archive-timeline",
        "note": "Copies for listening. Rebuildable; never an Original. Do not keep your own files here.",
        "files": dict(sorted(files.items())),
    }))


def _walk_files(root: Path) -> list[str]:
    found = []
    for current, dirs, files in os.walk(root, followlinks=False):
        dirs.sort()
        for name in sorted(files):
            found.append((Path(current) / name).relative_to(root).as_posix())
    return found


def _prune_empty_dirs(root: Path) -> None:
    for current, _, _ in sorted(os.walk(root, followlinks=False), key=lambda w: -len(w[0])):
        folder = Path(current)
        if folder != root and not folder.is_symlink() and not any(folder.iterdir()):
            folder.rmdir()


def update(archive: Archive, path: Path, rebuild: bool = False) -> TimelineResult:
    """Make the Timeline match the Records. `rebuild` recopies every file."""
    root = check_timeline_location(path, archive)
    with writer_lock(archive):
        layout = desired_layout(archive)
        if root.exists() and not root.is_dir():
            raise TimelineError(f"Timeline path is not a folder: {root}")
        root.mkdir(parents=True, exist_ok=True)
        manifest = _load_manifest(root)
        saved = dict(manifest) if (root / MARKER).exists() else None
        for rel in _walk_files(root):
            if PurePosixPath(rel).name.startswith(TMP_PREFIX):
                (root / rel).unlink()  # our own leftover from an interrupted run
        unknown = [rel for rel in _walk_files(root) if rel != MARKER and rel not in manifest]
        if rebuild and unknown:
            raise TimelineError("rebuild refused: the Timeline holds files this tool did not make: "
                                + ", ".join(unknown[:10]) + (" ..." if len(unknown) > 10 else ""))
        result = TimelineResult(root)
        for rel, sha in sorted(manifest.items()):
            wanted = layout.get(rel)
            if rebuild or wanted is None or wanted[0]["audio"]["sha256"] != sha:
                target = _inside(root, rel)
                if os.path.lexists(target):
                    target.unlink()
                del manifest[rel]
                result.removed.append(rel)
        planned = []
        for rel, (record, stamp) in layout.items():
            target = _inside(root, rel)
            if rel in manifest and target.is_file():
                result.kept += 1
                if stamp is not None and target.stat().st_mtime != stamp:
                    os.utime(target, (stamp, stamp))  # Recorded time changed, same name
            elif rel not in manifest and os.path.lexists(target):
                result.blocked.append(rel)
            else:
                planned.append((rel, target, record, stamp))
        for rel, _, record, _ in planned:
            manifest[rel] = record["audio"]["sha256"]
        if manifest != saved:
            _save_manifest(root, manifest)  # before copying, so a crash leaves only known paths
        for rel, target, record, stamp in planned:
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_name(f"{TMP_PREFIX}{uuid.uuid4().hex}")
            shutil.copyfile(archive.root / record["audio"]["relative_path"], tmp)
            if stamp is not None:
                os.utime(tmp, (stamp, stamp))
            os.replace(tmp, target)
            result.added.append(rel)
        _prune_empty_dirs(root)
    result.removed = [r for r in result.removed if r not in result.added]
    return result
