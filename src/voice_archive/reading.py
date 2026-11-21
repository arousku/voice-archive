"""`reading`: local HTML pages to read a Transcription while the audio plays (M2 slice s2r).

A derived, read-only helper. The pages hold transcript text and a copy of the Original audio, so they live
in `<State root>/reading/` (folder mode 700, files mode 600), outside the Archive root. Nothing here writes
a Record, takes the archive lock or appends to changes.jsonl. Stdout gets counts, ids and paths only.
Each page is self-contained: inline CSS and JS, no network reference.
"""

from __future__ import annotations

import hashlib
import html
import os
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import backup_log
from . import records as rec
from .archive import Archive, ArchiveError
from .benchmark import PRIVATE_NOTE

FOLDER_NAME = "reading"
AUDIO_FOLDER = "audio"
CHUNK = 1024 * 1024


class _Skip(Exception):
    """One Record cannot get a page. The message names the reason, never transcript text."""


@dataclass
class Page:
    record_id: str
    source: str
    recorded_at: str
    duration: float | None
    segments: int


@dataclass
class Result:
    folder: Path
    pages: list[Page]
    problems: list[tuple[str, str]]


def reading_folder() -> Path:
    return backup_log.state_root() / FOLDER_NAME


def _guard_folder(archive: Archive, folder: Path) -> None:
    """The folder holds audio copies and text. It must not end up in a backup of the Archive root."""
    resolved = folder.resolve()
    root = archive.root.resolve()
    if resolved == root or root in resolved.parents:
        raise ArchiveError(f"the reading folder is inside the Archive root: {resolved}")
    if folder.is_symlink():
        raise ArchiveError(f"the reading folder is a symbolic link, refusing: {folder}")


def _private_folder(folder: Path) -> None:
    """Mode 700. mkdir's mode is masked by umask and ignored for an existing folder, so chmod."""
    folder.mkdir(parents=True, exist_ok=True)
    os.chmod(folder, 0o700)


def _write_private(path: Path, data: bytes) -> None:
    tmp = path.with_name(f".tmp-{uuid.uuid4().hex}")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as handle:
            os.fchmod(handle.fileno(), 0o600)
            handle.write(data)
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def _clear_own(folder: Path) -> None:
    """Remove the pages and audio copies of an earlier run. Anything else in the folder stays."""
    for page in folder.glob("*.html"):
        if page.is_file() and not page.is_symlink():
            page.unlink()
    audio = folder / AUDIO_FOLDER
    if audio.is_dir() and not audio.is_symlink():
        for leftover in audio.iterdir():
            if leftover.is_file() or leftover.is_symlink():
                leftover.unlink()


def clean() -> Path | None:
    """Delete the reading folder. Return it, or None when there was none."""
    folder = reading_folder()
    if folder.is_symlink():
        raise ArchiveError(f"the reading folder is a symbolic link, refusing: {folder}")
    if not folder.exists():
        return None
    shutil.rmtree(folder)
    return folder


# --- selection

def _sample_key(seed: int, rec_id: str) -> str:
    return hashlib.sha256(f"{seed}:{rec_id}".encode("utf-8")).hexdigest()


def select(archive: Archive, ids: list[str], use_all: bool, sample: int | None, seed: int) -> list[str]:
    """Explicit ids, every Record, or a seeded sample of Records that have a Transcription."""
    chosen = [bool(ids), use_all, sample is not None]
    if sum(chosen) != 1:
        raise ArchiveError("choose one of: Record ids, --all, --sample N")
    if ids:
        return list(dict.fromkeys(ids))
    stems = sorted(path.stem for path in rec.record_files(archive))
    if use_all:
        return stems
    pool = []
    for path in rec.record_files(archive):
        try:
            if rec.load_record(path)["transcriptions"]:
                pool.append(path.stem)
        except rec.RecordError:
            continue
    # Sorting by a hash of seed and id gives the same ids for the same seed on every Python version.
    return sorted(pool, key=lambda rec_id: _sample_key(seed, rec_id))[:sample]


# --- rendering

def clock(seconds: float) -> str:
    """m:ss, or h:mm:ss from one hour. Whole seconds, rounded down."""
    total = int(max(seconds, 0))
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


STYLE = """
body{font-family:system-ui,sans-serif;max-width:48rem;margin:1rem auto;padding:0 1rem;line-height:1.5}
.bar{position:sticky;top:0;background:#fff;padding:.5rem 0;border-bottom:1px solid #ccc}
audio{width:100%}
ul.segs{list-style:none;padding:0}
li.seg{cursor:pointer;padding:.25rem .5rem;border-radius:.25rem}
li.seg:hover{background:#f0f0f0}
li.seg.now{background:#ffe9a8}
.t{color:#555;font-variant-numeric:tabular-nums;margin-right:.75rem;font-size:.85em}
.meta,.note{color:#555;font-size:.9em}
table{border-collapse:collapse}
td,th{padding:.2rem .75rem;text-align:left}
""".strip()

SCRIPT = """
(function () {
  var audio = document.getElementById('player');
  var speed = document.getElementById('speed');
  var segs = [].slice.call(document.querySelectorAll('li.seg'));
  var current = null;
  segs.forEach(function (li) {
    li.addEventListener('click', function () {
      audio.currentTime = parseFloat(li.dataset.start);
      audio.play();
    });
  });
  audio.addEventListener('timeupdate', function () {
    var t = audio.currentTime, hit = null;
    for (var i = 0; i < segs.length; i++) {
      if (parseFloat(segs[i].dataset.start) <= t && t < parseFloat(segs[i].dataset.end)) hit = segs[i];
    }
    if (hit === current) return;
    if (current) current.classList.remove('now');
    if (hit) { hit.classList.add('now'); hit.scrollIntoView({block: 'nearest'}); }
    current = hit;
  });
  speed.addEventListener('change', function () {
    audio.playbackRate = parseFloat(speed.value);
    speed.blur();
  });
  document.addEventListener('keydown', function (e) {
    var tag = e.target.tagName;
    if (tag === 'AUDIO' || tag === 'SELECT') return;
    if (e.key === ' ') { e.preventDefault(); if (audio.paused) audio.play(); else audio.pause(); }
    else if (e.key === 'ArrowLeft') { audio.currentTime = Math.max(0, audio.currentTime - 5); }
    else if (e.key === 'ArrowRight') { audio.currentTime = audio.currentTime + 5; }
  });
})();
""".strip()


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def _document(title: str, body: str, script: str = "") -> str:
    tail = f"<script>\n{script}\n</script>\n" if script else ""
    return ("<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
            f"<title>{_esc(title)}</title>\n<style>\n{STYLE}\n</style>\n</head>\n<body>\n{body}\n{tail}</body>\n</html>\n")


def render_record_page(record: dict, entry: dict, audio_name: str) -> str:
    segments = [seg for seg in entry["segments"] if seg["text"].strip()]
    items = []
    for seg in segments:
        span = f"{clock(seg['start'])}–{clock(seg['end'])}"
        items.append(f'<li class="seg" data-start="{float(seg["start"])!r}" data-end="{float(seg["end"])!r}">'
                     f'<span class="t">{span}</span>{_esc(seg["text"].strip())}</li>')
    source = record["sources"][0].get("source_filename", "") if record["sources"] else ""
    recorded = record["time"].get("recorded_at_candidate") or "unknown"
    facts = [f"Source file: {source}", f"Recorded time (candidate): {recorded}", f"Model: {entry['model']}"]
    if entry.get("language"):
        facts.append(f"Language: {entry['language']}")
    note = ""
    if record["corrections"]:
        note = ('<p class="note">A Correction exists. This page shows the machine caption with timings; '
                f"use <code>voice-archive show {_esc(record['id'])}</code> for the corrected text.</p>")
    if not items:
        note += '<p class="note">This Transcription has no text segments.</p>'
    options = "".join(f'<option value="{v}"{" selected" if v == "1" else ""}>{v}x</option>'
                      for v in ("0.75", "1", "1.25", "1.5"))
    body = (f'<div class="bar"><h1>{_esc(record["id"])}</h1>\n'
            f'<audio id="player" controls preload="metadata" src="{AUDIO_FOLDER}/{_esc(audio_name)}"></audio>\n'
            f'<label>Speed <select id="speed">{options}</select></label> '
            f'<span class="note">Click a line to play from it. Space: play or pause. Arrows: 5 s.</span></div>\n'
            f'<p class="meta">{_esc(" | ".join(facts))}</p>\n{note}\n'
            f'<p><a href="index.html">All Records</a></p>\n<ul class="segs">\n' + "\n".join(items) + "\n</ul>")
    return _document(record["id"], body, SCRIPT)


def render_index(pages: list[Page]) -> str:
    rows = []
    for page in pages:
        duration = clock(page.duration) if page.duration is not None else "?"
        rows.append(f'<tr><td><a href="{_esc(page.record_id)}.html">{_esc(page.record_id)}</a></td>'
                    f"<td>{_esc(page.recorded_at)}</td><td>{duration}</td><td>{page.segments}</td>"
                    f"<td>{_esc(page.source)}</td></tr>")
    body = ("<h1>Reading pages</h1>\n"
            '<p class="note">Private: these pages hold transcript text and audio copies. '
            "Delete them with <code>voice-archive reading --clean</code> when you finish.</p>\n"
            "<table>\n<tr><th>Record</th><th>Recorded (candidate)</th><th>Length</th><th>Segments</th>"
            "<th>Source file</th></tr>\n" + "\n".join(rows) + "\n</table>")
    return _document("Reading pages", body)


# --- one Record

def _prepare(archive: Archive, rec_id: str) -> tuple[dict, dict, Path]:
    path = rec.find_record_path(archive, rec_id)
    if path is None:
        raise _Skip("no such Record")
    try:
        record = rec.load_record(path)
    except rec.RecordError as exc:
        raise _Skip(str(exc)) from None
    if not record["transcriptions"]:
        state = record["processing"].get("transcription", "unknown")
        raise _Skip(f"no Transcription (state {state})")
    return record, record["transcriptions"][-1], archive.root / record["audio"]["relative_path"]


def _copy_audio(original: Path, dest: Path, sha256: str, size: int) -> None:
    """Copy while hashing. A Record gets a page only when the copy matches the Record's hash."""
    tmp = dest.with_name(f".tmp-{uuid.uuid4().hex}")
    digest = hashlib.sha256()
    copied = 0
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with open(original, "rb") as src, os.fdopen(fd, "wb") as dst:
            os.fchmod(dst.fileno(), 0o600)
            while chunk := src.read(CHUNK):
                digest.update(chunk)
                copied += len(chunk)
                dst.write(chunk)
        if digest.hexdigest() != sha256 or copied != size:
            raise _Skip("Original does not match its hash; run verify")
        os.replace(tmp, dest)
    except FileNotFoundError:
        tmp.unlink(missing_ok=True)
        raise _Skip("Original missing or unreadable") from None
    except OSError as exc:
        tmp.unlink(missing_ok=True)
        raise _Skip(f"audio copy failed: {exc.strerror or type(exc).__name__}") from None
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def run_reading(archive: Archive, ids: list[str], notice: Callable[[str], None] = print) -> Result:
    """Write `index.html`, one page per Record and the audio copies. A bad Record is reported and skipped."""
    folder = reading_folder()
    _guard_folder(archive, folder)
    prepared, problems = [], []
    for rec_id in ids:
        try:
            prepared.append((rec_id, *_prepare(archive, rec_id)))
        except _Skip as exc:
            problems.append((rec_id, str(exc)))
    if not prepared:  # nothing to show: leave an earlier run's pages alone
        for rec_id, reason in problems:
            notice(f"{rec_id}  skipped  ({reason})")
        return Result(folder, [], problems)

    _private_folder(folder)
    _private_folder(folder / AUDIO_FOLDER)
    _clear_own(folder)
    pages = []
    for rec_id, record, entry, original in prepared:
        audio = record["audio"]
        name = rec_id + original.suffix
        try:
            _copy_audio(original, folder / AUDIO_FOLDER / name, audio["sha256"], audio["size_bytes"])
            _write_private(folder / f"{rec_id}.html", render_record_page(record, entry, name).encode("utf-8"))
        except _Skip as exc:
            problems.append((rec_id, str(exc)))
            continue
        except OSError as exc:
            problems.append((rec_id, f"page write failed: {exc.strerror or type(exc).__name__}"))
            continue
        segments = [seg for seg in entry["segments"] if seg["text"].strip()]
        duration = audio.get("duration_seconds")
        if duration is None and entry["segments"]:
            duration = max(seg["end"] for seg in entry["segments"])
        source = record["sources"][0].get("source_filename", "") if record["sources"] else ""
        pages.append(Page(rec_id, source, record["time"].get("recorded_at_candidate") or "unknown",
                          duration, len(segments)))
        notice(f"{rec_id}  page written  {len(segments)} segment(s)")
    for rec_id, reason in problems:
        if rec_id not in {page.record_id for page in pages}:
            notice(f"{rec_id}  skipped  ({reason})")
    _write_private(folder / "index.html", render_index(pages).encode("utf-8"))
    return Result(folder, pages, problems)


def windows_path(path: Path) -> str | None:
    """The same file as a Windows browser sees it under WSL, or None outside WSL."""
    distro = os.environ.get("WSL_DISTRO_NAME")
    if not distro or os.name == "nt":
        return None
    return "\\\\wsl.localhost\\" + distro + str(path.resolve()).replace("/", "\\")


def closing_lines(result: Result) -> list[str]:
    index = result.folder / "index.html"
    lines = [f"{len(result.pages)} page(s) written; open {index}"]
    win = windows_path(index)
    if win:
        lines.append(f"Windows path: {win}")
    lines += [PRIVATE_NOTE, "The pages hold audio copies. Delete them with `voice-archive reading --clean`.",
              "No Record was changed."]
    return lines
