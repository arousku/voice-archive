# Item review: `va review`, one local page with audio

Status: **DRAFT.** The design is from the owner grilling of 2026-12-04 (Q1-Q7, owner agreed). The owner has not yet approved this text. No code before that.

## Why

Items stay `open`: no command accepts, edits or dismisses them. A wrong type (memo and memory get swapped, ADR 0005 (s)) cannot be fixed.

## Decisions

- **Q1.** `va review` comes before M3 slices 3-5 and the remote ceiling test.
- **Q2-Q3.** `va review` starts a small server on `127.0.0.1` with a one-time token and opens one browser page (standard library only). Each Item shows an audio player that starts at its Span, the type, the Summary line and the Span.
- **Q4.** The owner can accept, edit (type and Summary line) or dismiss. The Span never changes. The model's own type and Summary line are kept beside the owner's.
- **Q5.** A later `va items` run may replace open Items only; it never overwrites a decision. OPEN: A2 is stricter than this; the owner decides before the approval.
- **Q6.** The queue holds all open Items, oldest recording first. `va review <id>` shows one Record. The owner can skip and quit.
- **Q7.** Not in this version: adding an Item by hand, a todo list, a growth log.

## Agent choices (the owner confirms or changes them with the approval)

- **A1. Storage.** The Item in `derived_items` gets `decision` (`accepted`, `edited` or `dismissed`) and `decided_at`. An edit changes `type` and `summary` and adds `model: {type, other_name, summary}`. No new Record schema, so no `va migrate`. Each decision adds a change-log line without text.
- **A2. Reruns.** As built today: `va items` skips a whole Record that has a decided Item. Its open Items are not replaced either.
- **A3. Types.** The page offers memory, todo and memo. An `other` Item can stay `other` or move to one of the three.
- **A4. Undo.** The page can undo the last decision of the session. No other way back in this version.
- **A5. Server safety.** Bind to `127.0.0.1` only, random port. Every request needs the token; the `Host` header must be local; no CORS. The server serves only the page and the Originals of queued Records, read-only. No outside resource in the page. It stops on quit or Ctrl-C.
- **A6. No Items text in logs.** The server prints no text and logs no request line.
