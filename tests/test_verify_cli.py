import json
import os
from pathlib import Path

from voice_archive import archive as arch
from voice_archive import importer, records, verify

from .base import NOW, ArchiveTestCase


class VerifyAndCliTests(ArchiveTestCase):
    def import_two(self):
        self.make("a.wav", b"abc", mtime=1_700_000_000)
        self.make("b.wav", b"hello", mtime=1_700_000_100)
        importer.import_folder(self.archive, self.src, now=NOW)

    # 10
    def test_verify_clean_archive(self):
        self.import_two()
        report = verify.verify(self.archive)
        self.assertEqual((report.checked, report.problems), (2, []))

    def test_verify_detects_corruption_missing_and_orphan(self):
        self.import_two()
        originals = self.files(self.archive.originals)
        originals[0].write_bytes(b"corrupt")
        originals[1].unlink()
        (self.archive.originals / "ab").mkdir(exist_ok=True)
        (self.archive.originals / "ab" / ("ab" * 32 + ".wav")).write_bytes(b"stray")
        problems = verify.verify(self.archive).problems
        self.assertTrue(any("does not match" in p for p in problems), problems)
        self.assertTrue(any("missing original" in p for p in problems), problems)
        self.assertTrue(any("orphan" in p for p in problems), problems)

    def test_verify_does_not_modify_archive(self):
        self.import_two()
        (self.archive.staging / "x.part").write_bytes(b"x")
        before = self.snapshot(self.root)
        code, out, _ = self.run_cli("verify", "--archive", str(self.root))
        self.assertEqual(self.snapshot(self.root), before)
        self.assertEqual(code, 0)
        self.assertIn("leftover staging", out)

    def test_importer_detects_changed_source_bytes(self):
        self.make("a.wav", b"abc", mtime=1_700_000_000)
        importer.import_folder(self.archive, self.src, now=NOW)
        self.make("a.wav", b"hello", mtime=1_700_000_000)  # same name, new bytes
        results = importer.import_folder(self.archive, self.src, now=NOW)
        self.assertEqual(results[0].status, "imported")
        self.assertEqual(len(records.record_files(self.archive)), 2)

    def test_list_json_is_deterministic(self):
        self.import_two()
        first = self.run_cli("list", "--json", "--archive", str(self.root))
        second = self.run_cli("list", "--json", "--archive", str(self.root))
        self.assertEqual(first, second)
        inventory = json.loads(first[1])
        self.assertEqual([i["id"] for i in inventory], sorted(i["id"] for i in inventory))

    def test_cli_end_to_end(self):
        root = self.tmp / "cli-archive"
        self.assertEqual(self.run_cli("init", "--archive", str(root))[0], 0)
        self.make("a.wav", b"abc")
        code, out, _ = self.run_cli("import", str(self.src), "--archive", str(root), "--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("dry run", out)
        self.assertEqual(self.run_cli("import", str(self.src), "--archive", str(root))[0], 0)
        code, out, _ = self.run_cli("import", str(self.src), "--archive", str(root))
        self.assertIn("already-imported", out)
        self.assertEqual(self.run_cli("verify", "--archive", str(root))[0], 0)

    def test_cli_error_exit_codes(self):
        self.assertEqual(self.run_cli("verify", "--archive", str(self.tmp / "nope"))[0], 2)
        self.make("a.wav", b"abc")
        os.environ.pop("VOICE_ARCHIVE_ROOT", None)
        self.assertEqual(self.run_cli("import", str(self.src))[0], 2)

    # 11
    def test_archive_outside_repo_and_sync_folders(self):
        repo_like = self.tmp / "project"
        (repo_like / ".git").mkdir(parents=True)
        with self.assertRaises(arch.ArchiveError):
            arch.init_archive(repo_like / "archive")
        with self.assertRaises(arch.ArchiveError):
            arch.init_archive(self.tmp / "OneDrive - Work" / "archive")
        with self.assertRaises(arch.ArchiveError):
            arch.init_archive(self.tmp / "pCloudDrive" / "archive")

    def test_init_is_repeatable_and_keeps_marker(self):
        marker = self.root / arch.MARKER
        before = marker.read_bytes()
        _, created = arch.init_archive(self.root)
        self.assertFalse(created)
        self.assertEqual(marker.read_bytes(), before)

    def test_source_code_has_no_network_modules(self):
        banned = ("socket", "urllib", "http", "requests", "ftplib", "smtplib", "ssl", "asyncio")
        package = Path(importer.__file__).parent
        for path in package.glob("*.py"):
            for line in path.read_text().splitlines():
                stripped = line.strip()
                if stripped.startswith(("import ", "from ")):
                    words = stripped.replace(",", " ").split()
                    module = words[1].split(".")[0] if len(words) > 1 else ""
                    # ADR 0006: items.py talks to the local Ollama with urllib, and to nothing else. It refuses a
                    # host that is not this machine (test_items.py checks that).
                    if path.name == "items.py" and module == "urllib":
                        continue
                    # ADR 0007: the review page binds only to IPv4 loopback. urllib.parse decodes form data.
                    if path.name == "review_page.py" and words[1] in ("http.server", "urllib.parse"):
                        continue
                    self.assertFalse(module in banned, f"{path.name}: {stripped}")

    def test_cli_verify_exits_1_on_problem(self):
        self.import_two()
        self.files(self.archive.originals)[0].write_bytes(b"corrupt")
        code, out, _ = self.run_cli("verify", "--archive", str(self.root))
        self.assertEqual(code, 1)
        self.assertIn("PROBLEM", out)

    def test_cli_import_exits_1_when_a_file_fails(self):
        self.make("a.wav", b"abc")
        self.run_cli("import", str(self.src), "--archive", str(self.root))
        self.files(self.archive.originals)[0].write_bytes(b"corrupt")
        self.make("b.wav", b"abc")
        code, out, _ = self.run_cli("import", str(self.src), "--archive", str(self.root))
        self.assertEqual(code, 1)
        self.assertIn("error", out)
