# Item review: `va review`, one local page with audio

Status: **APPROVED** by the owner on 2026-12-04 ("ok" to "Do you approve ADR 0007 and the plan"). Design from the owner grilling of the same day (Q1-Q7).

## Why

Items stay `open`: no command accepts, edits or dismisses them. A wrong type (memo and memory get swapped, ADR 0005 (s)) cannot be fixed.

## Decisions

- **Q1.** `va review` comes before M3 slices 3-5 and the remote ceiling test.
- **Q2-Q3.** `va review` starts a small server on `127.0.0.1` with a one-time token and opens one browser page (standard library only). Each Item shows an audio player that starts at its Span, the type, the Summary line and the Span.
- **Q4.** The owner can accept, edit (type and Summary line) or dismiss. The Span never changes. The model's own type and Summary line are kept beside the owner's.
- **Q5.** A later `va items` run never overwrites a decision. It skips a whole Record that has a decided Item, so its open Items stay too (owner 2026-12-04; this replaces the grilling answer "only open Items may be replaced").
- **Q6.** The queue holds all open Items, oldest recording first. `va review <id>` shows one Record. The owner can skip and quit.
- **Q7.** Not in this version: adding an Item by hand, a todo list, a growth log.

## Agent choices (approved with this ADR)

- **A1. Storage.** The Item in `derived_items` gets `decision` (`accepted`, `edited` or `dismissed`) and `decided_at`. An edit changes `type` and `summary` and adds `model: {type, other_name, summary}`. No new Record schema, so no `va migrate`. Each decision adds a change-log line without text.
- **A2.** (Now part of Q5.)
- **A3. Types.** The page offers memory, todo and memo. An `other` Item can stay `other` or move to one of the three.
- **A4. Undo.** The page can undo the last decision of the session. No other way back in this version.
- **A5. Server safety.** Bind to `127.0.0.1` only, random port. Every request needs the token; the `Host` header must be local; no CORS. The server serves only the page and the Originals of queued Records, read-only. No outside resource in the page. It stops on quit or Ctrl-C.
- **A6. No Items text in logs.** The server prints no text and logs no request line.

## Amendment 2026-12-04: the agent reviews the text

Status: **APPROVED** by the owner on 2026-12-04 ("Ok").

The owner does not run `va review` ("I do not want to run va review"). The agent reviews the Items from their text ("You review the text", owner 2026-12-04: this is the chat approval that AGENTS.md needs to read text).

- **B1. Provenance.** Each decision stores `decided_by`: `owner` or `agent`. The change-log line holds it too. `va show` says "by the agent" or "by the owner". An agent decision is a suggestion with provenance. It is never the owner's judgement.
- **B2. Reading.** The agent reads one Record at a time with `va show <id>`: the Items, the Summary lines, the Spans and the current text. The text stays in the session. It never goes into the repo, LOG, HANDOFF, memory, an issue tracker or another LLM. LOG gets counts only.
- **B3. Writing.** A new command `va decide <id> <item> accept|dismiss|edit|reopen --by agent|owner --run <items_run time>` calls the R1 code: the lock, the read again and the stale checks. Edit takes `--type` and `--summary`. `reopen` makes an Item open again and puts back the model's values; with `--by agent` it reopens only an agent decision.
- **B4. Rules for the agent.** Types follow the GLOSSARY (Memory, Todo, Memo; `other` may stay). A Summary line holds only what its Span says. Dismiss an Item the speaker would not care about in a week. When the text is garbled or the agent is not sure, the Item stays open: the agent does not guess. The agent hears no audio.
- **B5.** Q5 stays: an agent decision also stops a rerun of that Record.
- **B6.** The page (Q2-Q3, A5-A6, plan slice R2) is parked. R1 stays as it is.

## Prototype reopened 2026-12-15

The owner requested the R2 browser page. Run it with `va review [RECORD_ID]` and open the printed loopback URL. The page records owner decisions. The agent still uses `va decide` under B1–B5.
