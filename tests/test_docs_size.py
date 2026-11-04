import unittest
from pathlib import Path

RECOVERY = Path(__file__).resolve().parent.parent / "docs" / "RECOVERY.md"
BITWARDEN_NOTE_LIMIT = 10_000


class DocsSizeTests(unittest.TestCase):
    def test_recovery_md_fits_a_bitwarden_note(self):
        # The owner keeps this file in a Bitwarden note (max 10 000 characters).
        self.assertLessEqual(len(RECOVERY.read_text(encoding="utf-8")), BITWARDEN_NOTE_LIMIT)


if __name__ == "__main__":
    unittest.main()
