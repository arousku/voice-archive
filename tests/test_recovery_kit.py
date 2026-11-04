import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "make_recovery_kit.py"


def load():
    spec = importlib.util.spec_from_file_location("make_recovery_kit", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class RecoveryKitTests(unittest.TestCase):
    def test_kit_is_generated_from_recovery_md(self):
        kit = load()
        self.assertEqual(kit.TARGET.read_text(encoding="utf-8"), kit.build(),
                         "run: python3 scripts/make_recovery_kit.py")

    def test_kit_fits_a_bitwarden_note(self):
        kit = load()
        self.assertLessEqual(len(kit.build()), kit.LIMIT)


if __name__ == "__main__":
    unittest.main()
