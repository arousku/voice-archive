# Paste into Codex or Claude Code

You are implementing the first milestone of my privacy-first Kodak VRC550 voice archive. The repository contains `AGENTS.md` and `docs/01` through `docs/06`; read them first.

**Implement M0 ONLY** (as defined in `docs/02_IMPLEMENTATION_PLAN.md`): a minimal Python 3.12 CLI for safe, repeatable copy-only audio import into an archive located OUTSIDE this repository, with SHA-256 verification, portable JSON sidecars, honest timestamp provenance, list/verify/dry-run functions, and automated synthetic-fixture tests.

Constraints:
- **Never read, upload, test against, summarize, or commit any real family recordings.** All fixtures fictional or synthetic; no secrets or private audio.
- Do not build transcription, remote backup, web UI, task extraction, AI/LLM, Obsidian integration, phone synchronization or UpCloud code yet.
- Do not send anything to remote endpoints. Make the tests pass with network disconnected.
- Never modify or delete a source audio file, including after successful import.
- Avoid dependency-heavy architecture and premature abstractions.
- `recorded_at`, `imported_at`, and `event_at` are distinct. Treat device clock as unverified.

First reply with (a) your understanding of the M0 boundary, (b) a proposed minimal file tree, (c) five critical tests, and (d) any single hard blocker. Then implement M0 in the repository; run tests; summarize exact commands/results and next recommendation. Stop after M0.
