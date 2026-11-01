"""Hand-listed mutation check. Copies the tree, breaks one line at a time, expects tests to fail.

Usage: python3 scripts/mutation_check.py
Runs on a copy in a temporary folder, so the real source is never changed.
A mutant that no test catches ("SURVIVED") marks a gap in the tests.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PKG = "src/voice_archive"

# (id, file, old text (must occur exactly once), new text, expected to survive?)
MUTANTS = [
    ("store-skip-copy-hash-check", "store.py", "if digest.hexdigest() != sha256 or copied != size:", "if False:", False),
    ("store-skip-post-promote-verify", "store.py", "if verified_hash != sha256 or verified_size != size:", "if False:", False),
    ("store-keep-bad-copy", "store.py", "        final.unlink()\n", "        pass\n", False),
    ("store-trust-existing-original", "store.py", "if stored_hash != sha256 or stored_size != size:", "if False:", False),
    ("store-keep-staged-on-failure", "store.py", "            staged.unlink()\n", "            pass\n", False),
    ("store-keep-old-staging", "store.py", "            leftover.unlink()\n", "            pass\n", False),
    ("store-skip-fsync", "store.py", "            os.fsync(dst.fileno())\n", "            pass\n", True),
    ("import-no-dedupe", "importer.py", "    return all(a[k] == b[k] for k in keys)", "    return False", False),
    ("import-dedupe-ignores-mtime", "importer.py", 'keys = ("source_relative_path", "size_bytes", "file_mtime_raw")', 'keys = ("source_relative_path", "size_bytes")', False),
    ("import-allow-zero-byte", "importer.py", "if path.stat().st_size == 0:", "if False:", False),
    ("import-follow-symlinks", "importer.py", "if path.is_symlink():\n        return", "if False:\n        return", False),
    ("import-dry-run-writes", "importer.py", '    if dry_run:\n        return ItemResult(relative, "imported", "dry run", rec_id)', '    if False:\n        return ItemResult(relative, "imported", "dry run", rec_id)', False),
    ("import-ignore-collision", "importer.py", 'if record["audio"]["sha256"] != sha:', "if False:", False),
    ("import-allow-txt", "importer.py", '(".wav", ".mp3", ".m4a")', '(".wav", ".mp3", ".m4a", ".txt")', False),
    ("import-skip-lock", "importer.py", "        with writer_lock(archive):\n            store.clean_staging(archive)\n            run()", "        store.clean_staging(archive)\n        run()", True),
    ("records-candidate-is-import-time", "records.py", "recorded_at_candidate=file_mtime_raw,", "recorded_at_candidate=imported_at.isoformat(),", False),
    ("records-trust-any-mtime", "records.py", "if EARLIEST_PLAUSIBLE <= mtime <= imported_at + timedelta(days=1):", "if True:", False),
    ("records-short-id", "records.py", 'return "rec-" + sha256[:16]', 'return "rec-" + sha256[:12]', False),
    ("records-allow-traversal", "records.py", ' or ".." in PurePosixPath(rel).parts', "", False),
    ("records-fixed-month", "records.py", 'f"{imported_at:%m}"', '"01"', False),
    ("verify-skip-hash-compare", "verify.py", 'if sha != audio["sha256"] or size != audio["size_bytes"]:', "if False:", False),
    ("verify-skip-orphans", "verify.py", "if stored.is_file() and stored.resolve() not in referenced:", "if False:", False),
    ("verify-skip-missing", "verify.py", "if not original.is_file():", "if False:", False),
    ("archive-allow-git-repo", "archive.py", 'if (folder / ".git").exists():', "if False:", False),
    ("archive-allow-sync-folder", "archive.py", "if any(hint in part.lower() for hint in SYNC_FOLDER_HINTS):", "if False:", False),
    ("archive-no-lock", "archive.py", "fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)", "pass", False),
    ("cli-verify-always-ok", "cli.py", "return 1 if report.problems else 0", "return 0", False),
    ("cli-import-errors-ok", "cli.py", 'return 1 if counts.get("error") else 0', "return 0", False),
]


def run_tests(tree: Path) -> bool:
    """Return True when the test suite passes in `tree`."""
    env = dict(os.environ, PYTHONPATH=str(tree / "src"), PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."],
        cwd=tree, env=env, capture_output=True, text=True, timeout=300,
    )
    return proc.returncode == 0


def main() -> int:
    survivors = []
    with tempfile.TemporaryDirectory(prefix="mutation-") as tmp:
        base = Path(tmp) / "base"
        for name in ("src", "tests", "examples"):
            shutil.copytree(ROOT / name, base / name, ignore=shutil.ignore_patterns("__pycache__"))
        if not run_tests(base):
            print("baseline tests fail: fix them before a mutation run")
            return 2
        for mutant_id, filename, old, new, expected_survivor in MUTANTS:
            tree = Path(tmp) / mutant_id
            shutil.copytree(base, tree)
            target = tree / PKG / filename
            text = target.read_text()
            if text.count(old) != 1:
                print(f"BAD MUTANT {mutant_id}: pattern found {text.count(old)} times")
                return 2
            target.write_text(text.replace(old, new))
            killed = not run_tests(tree)
            note = "" if killed else ("  (expected: tests cannot see it)" if expected_survivor else "  <-- GAP")
            print(f"{'killed  ' if killed else 'SURVIVED'} {mutant_id}{note}")
            if not killed and not expected_survivor:
                survivors.append(mutant_id)
            shutil.rmtree(tree)
    print(f"\n{len(MUTANTS)} mutants, {len(survivors)} unexpected survivor(s)")
    return 1 if survivors else 0


if __name__ == "__main__":
    sys.exit(main())
