# 05 — Decisions and risks (2026-11-01)

## Chosen for first implementation

- **Start coding now, stop abstract reviews:** narrow M0, then milestone by milestone. Decisions should change based on measured behavior.
- **Primary source:** Kodak VRC550 via USB, short Finnish recordings, sometimes direct child speech and longer reflective recordings.
- **Processing:** own Windows 11 desktop, RTX 3060 12GB, local first. Work-owned MacBook is not a default host.
- **Preservation:** original bytes never changed; removed only under ADR 0002 (after a Verified transcript and a remote snapshot; not built yet). Portable JSON sidecars, encrypted restic → pCloud offsite (ADR 0003), demonstrated restore. Never use pCloud sync folder as the canonical archive.
- **User workflow:** no manual tagging at capture; Day/Search first; candidate task Inbox once supported. A source must remain accessible even when all AI features fail.
- **Viewer:** Obsidian is a *benchmark*, not a platform dependency. SilverBullet's wiki-like experience was rejected. A small local web UI is allowed if it lowers triage friction.
- **Later goals:** reflective voice letters, user-directed future-life questions, AI-proposed relationships, editable canvas; no AI evaluation of character or success from a thin selective audio sample.

## Decision log (D = decided, U = unresolved)

| ID | Status | Decision/unknown | Next evidence |
|---|---|---|---|
| D-01 | D | Canonical archive not in OneDrive/pCloud sync directories | `init` path warning/check |
| D-02 | D | JSON record as canonical machine metadata; generated Markdown viewer export | M0 implementation + readability review |
| D-03 | D | No cloud inference, no phone/server integration in M0–M4 | Agent tests no network |
| D-04 | D | UpCloud optional encrypted relay only for S24/remote ingress; not used for Kodak, live archive, or primary backup | Optional later transfer experiment |
| D-05 | D | S24 may be a secondary recorder feeding same PC pipeline; do not build an Android ASR app yet | Android folder access and shortcut tests later |
| D-06 | D | Existing Google Calendar may receive *user-confirmed* drafts; no blind writes | M4 calendar handoff test |
| D-07 | D | No EGM plugin for M1 (was U-09). Use a manual fresh-session review at the end of M1. | M1 end review |
| D-08 | D | Voikko not used; the guard keeps a hand-written stem list. Reason: system library dependency and word-sense ambiguity (kuusi = six or spruce). Revisit only if the stem list fails on new clips. | Guard results on new clips |
| U-01 | D | Closed 2026-12-27 for the current Kodak VRC550 only. Format: MP3 (MPEG-2 Layer III), 16 kHz stereo, 160 kbps CBR (Researcher, 2026-12-27; reported, not probed again; [plan](02_IMPLEMENTATION_PLAN.md#post-pilot-considerations-proposals-not-commitments)). File name: `DDMMYYYYHHMMSS`, local start time with no zone ([ADR 0001](adr/0001-device-clock-offset-not-zone-rules.md)). File mtime: End time only; its zone comes from the copying OS. Real files from the recorder are imported ([LOG](LOG.md), 2026-11-03 and 2026-11-16). | Still unverified: charging, USB behaviour, embedded metadata timestamps and long-term clock accuracy. A different recorder needs its own check. |
| U-02 | U | GPU/CPU transcription backend accuracy and speed on colloquial Finnish | M2 measurements |
| U-03 | U | Obsidian vs local browser daily UX | M3 synthetic vault pilot |
| U-04 | U | How often Kodak is imported; how late reminders arrive | Real pilot |
| U-05 | U | Better long-term accepted-link/canvas representation | After graph proves useful |
| U-06 | U | pCloud/rclone/restic connectivity and reliable remote restore | M1 test |
| U-07 | U | S24 background upload, trusted-side client encryption, phone reminder ACK | Deferred phone spike |
| U-08 | U | Windows S3 wake timers work consistently; Wi-Fi WoWLAN unsupported via driver | Deferred power-management spike |

## Working-method lessons

The working rules in `AGENTS.md` come from `ai-context/lessons/bagbadger.md` (copy of that project's lessons). The reverse-engineering items there do not apply to this project. A script that checks these docs for stale names is planned after M0.

## Top risks (order to address)

1. **Loss or corruption of irreplaceable audio.** Never move originals; delete only under ADR 0002 (not built yet); restore before relying on workflow.
2. **Privacy leak.** No real family data in prompts, issue tickets, cloud agent context, logs, vendor ASR services or publicly reachable sites.
3. **Clock/recall error.** File mtime can be wrong; separate recorded/import/event dates, never claim a child quote is verified from ASR alone.
4. **Import habit and time-sensitive tasks.** Offline USB capture and sleeping PC make same-day reminders unreliable unless a separate delivery/notification end-to-end test succeeds.
5. **Review backlog / wiki-like interface.** No requirement to hand-structure vault; if reviewing is tedious, reduce extraction complexity, don't add dashboards.
6. **Long-term portability.** Preserve easy-to-audit files and recovery documentation, stable IDs and migrations; SQLite/search/UI rebuildable.
7. **Sprawl.** No phone code, VPS service, AI graph, obscure plugins, scheduled wake or purpose-built OS before the Kodak base produces real benefit.
