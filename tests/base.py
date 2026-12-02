"""Shared test helpers. Fixtures are synthetic. No network, no personal audio."""

from __future__ import annotations

import contextlib
import io
import os
import socket
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from voice_archive import archive as arch
from voice_archive import backup, cli, cloud

REPO = Path(__file__).resolve().parent.parent
EET = timezone(timedelta(hours=2))
NOW = datetime(2026, 3, 5, 12, 0, 0, tzinfo=EET)

# Known SHA-256 test vectors. Written down by hand, not computed by the code under test.
SHA_ABC = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
SHA_HELLO = "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"
SHA_WORLD = "486ea46224d1bb4fb680f34f7c9ad96a8f24ec88be73ea8e5a6c65260e9cb8a7"
SHA_TONE = "75bb51f64a27fc8886a8a41b48e24fa4bd653faa583b1d9fd0a8046c63965360"


def _no_network(*args, **kwargs):
    raise AssertionError("network access attempted in a test")


def _no_real_runner():
    raise AssertionError("a test tried to run real restic or rclone")


def _no_real_helper():
    raise AssertionError("a test tried to run the real Privatemode helper")


def make_model_folder(folder: Path, weights: bytes = b"hello") -> Path:
    """A fake CTranslate2 model folder with the three files the backend requires."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "model.bin").write_bytes(weights)
    (folder / "tokenizer.json").write_text("{}", encoding="utf-8")
    (folder / "preprocessor_config.json").write_text("{}", encoding="utf-8")
    return folder


class ArchiveTestCase(unittest.TestCase):
    def setUp(self):
        for name in ("connect", "connect_ex", "bind", "sendto"):
            patcher = mock.patch.object(socket.socket, name, _no_network)
            patcher.start()
            self.addCleanup(patcher.stop)
        runner = mock.patch.object(backup, "default_runner", _no_real_runner)
        runner.start()
        self.addCleanup(runner.stop)
        helper = mock.patch.object(cloud, "default_helper_command", _no_real_helper)  # never a real send
        helper.start()
        self.addCleanup(helper.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        # Never let a test write a Timeline into the real home folder.
        self.timeline = self.tmp / "timeline"
        self.state = self.tmp / "state"  # never touch the real State root
        env = mock.patch.dict(os.environ, {"VOICE_ARCHIVE_TIMELINE": str(self.timeline),
                                           "VOICE_ARCHIVE_STATE": str(self.state)})
        env.start()
        self.addCleanup(env.stop)
        self.src = self.tmp / "kodak"
        self.src.mkdir()
        self.root = self.tmp / "archive"
        self.archive, _ = arch.init_archive(self.root)

    def make(self, name: str, data: bytes, mtime: float | None = None, folder: Path | None = None) -> Path:
        path = (folder or self.src) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        if mtime is not None:
            os.utime(path, (mtime, mtime))
        return path

    def run_cli(self, *args: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def snapshot(self, folder: Path) -> dict:
        """Names, bytes and mtimes of every entry under `folder`."""
        state = {}
        for path in sorted(folder.rglob("*")):
            rel = path.relative_to(folder).as_posix()
            state[rel] = (path.read_bytes(), path.stat().st_mtime_ns) if path.is_file() else None
        return state

    def files(self, folder: Path) -> list[Path]:
        return sorted(p for p in folder.rglob("*") if p.is_file())
