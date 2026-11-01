# Voice Archive — build-ready starter (2026-11-01)

**Status:** implementation handoff, not a completed or validated application. Suitable for starting a new repository in Codex or Claude Code. This package is the *plan*; it does not include production code or real audio.

## The one-sentence product

**Record naturally; later be able to hear it, find it, and act on what matters, without having to file every thought manually.**

The user's Kodak VRC550 is the primary recorder. Short Finnish voice recordings (sometimes English, sometimes mixed) eventually become a durable, searchable, private **life log + memory archive + action inbox**. Later, optional visual connections and reflection/voice letters can reuse the same data. Galaxy S24 and UpCloud are **deferred, optional capture/transport components**, not prerequisites.

## Start here

1. Read `AGENTS.md` and `docs/01_PRODUCT_SCOPE.md`.
2. Read `docs/02_IMPLEMENTATION_PLAN.md`, `docs/03_ARCHITECTURE_AND_DATA.md`, and `docs/04_TESTS_AND_ACCEPTANCE.md`.
3. In Codex or Claude Code, paste `prompts/START_IMPLEMENTATION.md` and ask for **M0 only**. Do not commission a whole life-OS build.
4. Start with **fictional test recordings**. Real family data should not enter the project, issue tracker, telemetry, coding-agent chat, or public test fixtures.
5. Finish M0–M2 (ingest, backup, tested restore, local Finnish transcription) before evaluating optional mobile integration.

## Contents

- `AGENTS.md` — strict standing instructions to code agents.
- `docs/01_PRODUCT_SCOPE.md` — approved user goals, boundaries, deferred ideas, unknowns.
- `docs/02_IMPLEMENTATION_PLAN.md` — milestones, dependencies, go/no-go gates.
- `docs/03_ARCHITECTURE_AND_DATA.md` — portable files and data flow, failure states.
- `docs/04_TESTS_AND_ACCEPTANCE.md` — realistic synthetic Finnish cases and test plan.
- `docs/05_DECISIONS_AND_RISKS.md` — working decisions and unresolved spikes.
- `docs/06_OPTIONAL_S24_UPCLOUD.md` — deferred mobile source, encrypted relay and wake strategies.
- `prompts/START_IMPLEMENTATION.md` — first agent prompt; intentionally narrow.
- `examples/record_example.json` — example sidecar format, **illustrative and not frozen**.

## Explicit priority

**Preserve original audio > reliable restoration > discoverable playback/search > useful task extraction > pleasant exploration > advanced AI.**

Success is not lines of code or number of features. It's a working habit and an archive that can outlive any particular app.

## Test fixture

`examples/synthetic_tone.wav` is a short generated tone, not personal speech. `examples/record_example.json` refers to its exact SHA-256 and demonstrates the planned record format.

## M0 setup and usage

Needs Python 3.12. No third-party dependencies.

```bash
# Linux / macOS / WSL2
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
```

```powershell
# Windows (PowerShell)
py -3.12 -m venv .venv; .venv\Scripts\Activate.ps1
pip install -e .
```

Without installing, run `PYTHONPATH=src python3 -m voice_archive ...`.

Choose an archive folder **outside this repository and outside OneDrive or pCloud folders**. `init` refuses such paths.

```bash
export VOICE_ARCHIVE_ROOT=~/voice-archive-data      # or pass --archive PATH
voice-archive init
voice-archive import /path/to/exported-audio --dry-run   # shows what would happen
voice-archive import /path/to/exported-audio             # copy-only, source never changed
voice-archive list [--json]                              # records, or a deterministic inventory
voice-archive verify                                     # checks hashes and references, exit 1 on problems
```

Import options: `--device NAME` (default `unknown`), `--recursive` (sub-folders; symbolic links are never followed).
Supported extensions: `.wav .mp3 .m4a`. Other files are reported and skipped. `.wma` stays out until a real Kodak sample shows it is needed.

### Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -t .
python3 scripts/mutation_check.py     # breaks the code on purpose; every mutant must fail a test
```

Tests use only synthetic data, run offline, and keep the archive in a temporary folder.

### Known limits (M0)

- The writer lock uses `fcntl` on Linux/macOS and `msvcrt` on Windows. The Windows path is not tested yet.
- A repeat import counts as the same occurrence when relative path, size, mtime and hash match. Two different folders with the same relative path and mtime look the same.
- File names are stored as the OS reports them. macOS may return different Unicode forms (NFC/NFD) for the same name.
- Duration is read for WAV only. File mtime on the recorder's file system may carry a wrong time zone; it is only ever a candidate with status `unverified`.
- `fsync` calls cannot be checked by tests.
