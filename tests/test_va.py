import os
import subprocess
import tempfile
import unittest
from pathlib import Path

VA = Path(__file__).resolve().parent.parent / "scripts" / "va"
VENV_CLI = VA.parent.parent / ".venv" / "bin" / "voice-archive"


def run_va(args, env_extra=None, exe=VA):
    env = {k: v for k, v in os.environ.items() if k != "VOICE_ARCHIVE_ROOT"}
    env.update(env_extra or {})
    return subprocess.run([str(exe), *args], capture_output=True, text=True, env=env)


class VaLauncherTests(unittest.TestCase):
    def test_help_lists_common_commands_and_archive_root(self):
        r = run_va(["help"], {"VOICE_ARCHIVE_ROOT": "/some/root"})
        self.assertEqual(r.returncode, 0)
        self.assertIn("va transcribe --pending", r.stdout)
        self.assertIn("/some/root", r.stdout)

    def test_no_arguments_shows_help(self):
        self.assertIn("va list", run_va([]).stdout)

    def test_default_archive_root_is_in_home(self):
        r = run_va(["help"], {"HOME": "/home/nobody"})
        self.assertIn("/home/nobody/voice-archive-data", r.stdout)

    def test_works_through_a_symbolic_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            link = Path(tmp) / "va"
            link.symlink_to(VA)
            r = run_va(["help"], exe=link)
            self.assertEqual(r.returncode, 0)
            self.assertIn("va list", r.stdout)

    @unittest.skipUnless(VENV_CLI.exists(), "no .venv with voice-archive")
    def test_other_commands_reach_voice_archive_with_the_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = run_va(["list"], {"VOICE_ARCHIVE_ROOT": tmp})
            # A folder that is no Archive gives a clear error, not "no archive root".
            self.assertNotIn("no archive root", r.stderr)


if __name__ == "__main__":
    unittest.main()
