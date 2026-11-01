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
