import unittest
from pathlib import Path

RECOVERY = Path(__file__).resolve().parent.parent / "docs" / "RECOVERY.md"
BITWARDEN_LIMIT = 10_000  # the limit applies to the ENCRYPTED value of a note
MARGIN = 200


def bitwarden_encrypted_length(text: str) -> int:
    """Length of a Bitwarden EncString "2.<iv>|<ciphertext>|<mac>" (AES-256-CBC, base64) for this text."""
    cipher_bytes = (len(text.encode("utf-8")) // 16 + 1) * 16  # PKCS7 padding
    return len("2.") + 24 + 1 + 4 * ((cipher_bytes + 2) // 3) + 1 + 44


class DocsSizeTests(unittest.TestCase):
    def test_recovery_md_fits_a_bitwarden_note(self):
        # The owner keeps this file in a Bitwarden note. The plain text may be about 7 400 bytes at most.
        length = bitwarden_encrypted_length(RECOVERY.read_text(encoding="utf-8"))
        self.assertLessEqual(length, BITWARDEN_LIMIT - MARGIN, f"encrypted length {length}")


if __name__ == "__main__":
    unittest.main()
