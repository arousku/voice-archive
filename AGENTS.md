# AGENTS.md — guardrails for coding agents

This file governs work in this repository for Codex, Claude Code, or other coding agents.

## Mandatory behavior

- Follow the milestones in `docs/02_IMPLEMENTATION_PLAN.md`. **Implement only the currently requested milestone**; don't silently start subsequent phases.
- Never modify, rename, truncate, overwrite, or delete user-supplied source audio. Source imports are copy-only. A hash check alone does not authorize deleting the source.
- Do not process, read, upload, commit, share, sample, or transmit the user's real family audio to a cloud coding agent, issue tracker or LLM.
- Transcript and report text (never audio) may go to the coding agent only for a task the owner approves in chat (owner, 2026-11-30). The agent never copies that text into the repo, a test, LOG, HANDOFF or memory, and never sends it to an issue tracker or another LLM. Tests use synthetic/fictional fixture data.
- Code and tests should work offline by default, without cloud tokens, UpCloud, Obsidian, Google Calendar, or a GPU (use test doubles for ASR). A real ASR adapter may separately need model installation.
- Place archive, runtime state and secrets **outside the repository**, outside OneDrive-managed folders and pCloud synchronization folders. Add `.gitignore` protections before creating files.
- Keep original audio authoritative. Machine transcripts are **machine captions**, not verified quotations. Preserve raw ASR and user corrections as separate history.
- Keep event date, recorder timestamp, original file mtime and `imported_at` distinct. Never infer a reliable event date just because import occurred today. Treat recorder clock as suspect until calibrated.
- Preserve one recording's multiple distinct candidate items (memory + task + idea + calendar) when present. Do not enforce one category per recording.
- All AI outputs are suggestions with provenance, never facts. No invented deadlines, confirmations of completed tasks, or verified quotes.
- For code generation: prefer small standard-library components and documented interfaces; pin dependencies when introduced; add migration and restore tests. Do not rely on WSL being a security boundary.
- No automatic external calls, token purchases, production credentials, network opening, router/BIOS/Windows power configuration, or live pCloud/UpCloud modifications without explicit approval.
- Never silently mark an extracted reminder as delivered or scheduled. A phone notification is real only after explicit successful acknowledgement from its actual scheduler; not in Phase 1.
- If a proposed change adds a service, plugin, external account, or database, record why simpler options are insufficient.
- Copy `D-xx` entries in `docs/05_DECISIONS_AND_RISKS.md` as written. Never widen them. Ask the owner before you change one.
- Use the terms in `GLOSSARY.md`. Do not use the words listed under `_Avoid_`.

## Working rules (from past projects)

- Work in named slices. Each slice ends in a commit on the current branch. Push only when the owner approves.
- Before each slice, say which model and effort level fit. Mechanical work fits a mid-size model at low or medium effort.
- Keep `HANDOFF.md` at 40 lines and 4 000 bytes or fewer (`tests/test_docs_size.py`): current slice, next step, blockers. Delete an item when it is done. Put history in `docs/LOG.md`.
- Test data must disagree with the code under test. Do not derive an expected value from the code's own logic. Example: compute the expected SHA-256 by an independent method, and use fixtures with a wrong mtime.
- A passing test proves little. At the end of each milestone, break the code on purpose with hand-listed mutants. Run them on a copy of the tree. Every mutant must fail a test. Report each mutant that survives. New mutants cover only safety rules: rules where a bug loses data or shows a false OK. Per slice, run the unit tests only.
- Write each open gap in `HANDOFF.md`.
- Never wait with `pgrep -f name` in a shell loop: it matches its own command line and never ends. Wait on a PID or a marker file, with a timeout. A background-task notice can describe only its wrapper command: check that the real process ended.
- A document with an outside size limit gets a test that uses the limit's own measure. `docs/RECOVERY.md` lives in a Bitwarden note: the limit counts the encrypted value (`tests/test_docs_size.py`). After each edit, tell the owner to update the note. Do not make a second copy of a document to fit a limit.
- A fake of an external tool encodes our belief about it. Add a few tests against the real tool (restic) with data that can disagree, such as two Archive roots in one repository.
- A record of "done" (backup log, status line) names what it covers: Archive root and repository. A check for "latest" filters by what it checks.
- At each milestone, run an end review in a fresh session with a larger model, before the owner's gate on the real system.
- Choose a trial variant (prompt, guard, model) on the tuning clips only. Run the holdout once, with the chosen variant. A prompt or guard change after that run makes the holdout a tuning set; new holdout clips are then needed.
- A guard that runs clean may have a blind rule. Plant known faults in synthetic input and prove that the guard flags each one.
- After a local merge, never run `git pull --rebase`: it drops the merge. Use `git pull --ff-only`, or `--no-rebase` if the branches diverged.
- Chain a check and a commit with `&&`, never `;`. Read `git diff --stat` before you commit a trim or a size fix.
- Tests of dates and expiry (Timeline, Stale) use a fixed clock and fixed-date fixtures.
- A `slice-worker` spec names its pattern files. "As the other tests do" is not enough.
- Lessons from this project: `docs/lessons-learned.md`.
- Source of these rules: `ai-context/lessons/bagbadger.md`. That project reverse-engineers binaries, so some of its lessons do not fit here. The mutation rule was changed for this project on 2026-11-03.

## Implementation cadence

For each milestone:
1. Describe proposed files and behavioral changes briefly.
2. Implement a thin vertical slice.
3. Run automated tests and report exact commands/results.
4. Demonstrate one end-to-end scenario using fabricated data.
5. List known limitations, irreversible risks, and the next milestone **without implementing it**.

## Security/privacy defaults

- No telemetry, network callbacks, speech uploads, crash-reporting SDKs or auto-cloud AI fallback.
- No remote LLM calls, except `va items` to Privatemode under ADR 0006 (Whisper text only, switch off by default), and its Todo pass under ADR 0008 (`glm-5.3`, its own switch, also off by default). Every other remote LLM use needs its own written decision.
- Local-first and least-privilege. Never expose a localhost admin web UI on the LAN automatically; bind to `127.0.0.1` and use local auth as appropriate.
- All source file references are relative paths or content IDs, not hard-coded drive letters/usernames.

## Delegation

Plan: `docs/LOG.md`, entry "Delegation plan" (2026-11-04). Agent: `.claude/agents/slice-worker.md` (Sonnet).
- Delegate only mechanical work with a clear spec that needs many tool calls or test runs and hides no silent safety failure. Everything else stays in the main session.
- Propose each delegation to the owner as one line: slice, model, effort, worktree yes/no. Pass the effort from the approved line.
- Write the spec as `<scratchpad>/<slice>-spec.md`: goal, editable files, forbidden files, test command, done criteria, cap. The subagent writes `<scratchpad>/<slice>-report.md`. Use absolute paths.
- Only the main session edits `docs/LOG.md` and `HANDOFF.md`, and commits. Review the full diff and run the tests yourself. Call the advisor before a commit that touches a safety rule.
- A mutation report lists, per mutant, the applied diff, the killing test, and a flag for import or syntax kills. Re-run 2 or 3 mutants before you accept "0 survivors".
- Use a worktree only for large jobs. Commit first so it starts at HEAD.
