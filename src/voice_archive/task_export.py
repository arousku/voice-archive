"""Write the private Todo list and its Q9 evidence from the same Items."""

import html
import os
import re
import shutil
import tempfile
from pathlib import Path, PurePosixPath

from .archive import Archive, ArchiveError, atomic_write_bytes, check_location, dumps_json, fsync_dir
from .backup_log import state_root
from .store import find_original


def _plain_markdown(value: str) -> str:
    text = " ".join(value.split())
    return re.sub(r"([\\`*_{\}\[\]()!~])", r"\\\1", html.escape(text, quote=False))


def write_tasks(archive: Archive, weeks: int | None, tasks: list[dict]) -> str:
    state = check_location(state_root(), "State root")
    if state.is_relative_to(archive.root):
        raise ArchiveError("put the State root outside the Archive root")
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    folder = Path(tempfile.mkdtemp(prefix=".m4-tasks-", dir=state))
    published = state / folder.name[1:]
    try:
        lines = ["# Suggested", ""]
        entries = []
        for task in tasks:
            uncertainty = " (unsure)" if task["unsure"] else ""
            identity = f'{task["record_id"]} / {task["item_id"]}'
            caption = _plain_markdown(task["span"])
            text = _plain_markdown(task["summary"]) if task["summary"] else caption
            lines.append(f'- {text}{uncertainty} — machine-written Item, {task["model"]}, `{identity}`')
            if task["summary"]:
                lines.append(f"  - Span (machine caption): {caption}")
            if task["start"] is not None and task["end"] is not None:
                original = find_original(archive, task["sha256"])
                if original is not None:
                    try:
                        relative = Path(os.path.relpath(original, folder)).as_posix()
                    except ValueError:  # Windows cannot link across drives with a relative path.
                        lines.append(f'  - Original content ID: `{task["sha256"]}`')
                    else:
                        # Encode spaces and other URI characters while keeping the link relative.
                        path = PurePosixPath("/", relative).as_uri().removeprefix("file:///")
                        lines.append(f'  - [Original audio]({path}#t={task["start"]},{task["end"]})')
            entries.append({key: task[key] for key in ("record_id", "item_id", "items_run_created_at")})
        outputs = {
            "tasks.md": ("\n".join(lines) + "\n").encode("utf-8"),
            "exports.json": dumps_json({"weeks": weeks, "items": entries}),
        }
        for name, data in outputs.items():
            path = folder / name
            atomic_write_bytes(path, data)
            path.chmod(0o600)
        fsync_dir(folder)
        if published.exists() or published.is_symlink():
            raise ArchiveError("Todo export path already exists")
        folder = folder.rename(published)
        fsync_dir(state)
    except BaseException:
        shutil.rmtree(folder)
        raise
    return folder.name
