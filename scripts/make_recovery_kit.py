"""Build docs/RECOVERY_KIT.md from docs/RECOVERY.md (the single source). Bitwarden notes allow 10 000 characters.

Run: python3 scripts/make_recovery_kit.py          (writes the file)
Check: python3 scripts/make_recovery_kit.py --check (exit 1 if the file is stale or too long)
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent / "docs"
SOURCE, TARGET = DOCS / "RECOVERY.md", DOCS / "RECOVERY_KIT.md"
SECTIONS = ("Shell setup for the restic commands", "Restore one file", "Restore everything on a new PC", "Problems")
LIMIT = 10_000
HEADER = """# Recovery kit (short copy for Bitwarden)

GENERATED from docs/RECOVERY.md by scripts/make_recovery_kit.py. Do not edit; edit RECOVERY.md.
Full guide: docs/RECOVERY.md in the project (GitHub `arousku/voice-archive`, private).
Need: restic password (in Bitwarden), pCloud login + 2FA codes, GitHub login + 2FA codes.
Repository: `rclone:pcloud:voice-archive-restic` (rclone remote `pcloud`, EU region).
Without the restic password the backup is lost.

"""


def build() -> str:
    text = SOURCE.read_text(encoding="utf-8")
    parts = re.split(r"(?m)^(?=## )", text)
    chosen = []
    for name in SECTIONS:
        found = [p for p in parts if p.startswith(f"## {name}")]
        if len(found) != 1:
            raise SystemExit(f"RECOVERY.md has no single section starting with '## {name}'")
        chosen.append(found[0].rstrip() + "\n")
    return HEADER + "\n".join(chosen)


def main() -> int:
    kit = build()
    if len(kit) > LIMIT:
        print(f"kit is {len(kit)} characters, over the {LIMIT} limit")
        return 1
    if "--check" in sys.argv:
        if not TARGET.exists() or TARGET.read_text(encoding="utf-8") != kit:
            print("docs/RECOVERY_KIT.md is stale; run scripts/make_recovery_kit.py")
            return 1
        return 0
    TARGET.write_text(kit, encoding="utf-8")
    print(f"wrote {TARGET} ({len(kit)} characters)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
