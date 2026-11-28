import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RECOVERY = ROOT / "docs" / "RECOVERY.md"
HANDOFF = ROOT / "HANDOFF.md"
BITWARDEN_LIMIT = 10_000  # the limit applies to the ENCRYPTED value of a note
MARGIN = 200
HANDOFF_MAX_LINES = 40
HANDOFF_MAX_BYTES = 4_000  # long lines pass a line limit alone


def bitwarden_encrypted_length(text: str) -> int:
    """Length of a Bitwarden EncString "2.<iv>|<ciphertext>|<mac>" (AES-256-CBC, base64) for this text."""
    cipher_bytes = (len(text.encode("utf-8")) // 16 + 1) * 16  # PKCS7 padding
    return len("2.") + 24 + 1 + 4 * ((cipher_bytes + 2) // 3) + 1 + 44


class DocsSizeTests(unittest.TestCase):
    def test_recovery_md_fits_a_bitwarden_note(self):
        # The owner keeps this file in a Bitwarden note. The plain text may be about 7 400 bytes at most.
        length = bitwarden_encrypted_length(RECOVERY.read_text(encoding="utf-8"))
        self.assertLessEqual(length, BITWARDEN_LIMIT - MARGIN, f"encrypted length {length}")

    def test_handoff_is_short(self):
        # History goes to docs/LOG.md. Delete an item from HANDOFF.md when it is done.
        data = HANDOFF.read_bytes()
        lines = len(data.decode("utf-8").splitlines())
        self.assertLessEqual(lines, HANDOFF_MAX_LINES, f"HANDOFF.md has {lines} lines")
        self.assertLessEqual(len(data), HANDOFF_MAX_BYTES, f"HANDOFF.md has {len(data)} bytes")


if __name__ == "__main__":
    unittest.main()
