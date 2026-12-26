# 01 — Product scope and north star

## User situation (as understood at handoff)

- Primary capture: Kodak VRC550, generally several 5–10-second voice memos per day, sometimes longer. Content often Finnish; occasional English/code-switching and potentially a child's direct speech. **Actual Kodak output format, USB behavior, clock accuracy and ASR quality remain unverified** until tested on the user's device. Update 2026-12-27: [U-01](05_DECISIONS_AND_RISKS.md#decision-log-d--decided-u--unresolved) is closed for the output format and file names of the current recorder; USB behaviour and long-term clock accuracy remain unverified.
- Processing host: user's own Windows 11 Pro desktop; Intel i5-9600K, 16 GB RAM, RTX 3060 12 GB, around 200 GB SSD headroom. Work-owned Apple laptop must not be used as a personal AI host by default.
- Privacy: original audio stays local; encrypted pCloud off-site backup is acceptable. Cloud LLM processing, if ever used, requires viewing and explicitly approving the exact outgoing content and provider/security details. Confidential compute is an **optional future evaluation**, not a promise.
- Portability: archive must be readable and migratable 10–20 years later on Windows, Linux or macOS, independently of any currently popular PKM application.
- Usability: low capture and triage friction; avoid learning a wiki or manually organizing a vault. The user disliked SilverBullet's wiki-like UI. Obsidian is an **unproven viewer candidate**, not a mandatory component. User ultimately wants both AI-suggested relationships and a rearrangeable visual canvas.
- Backups: reject reliance on the user's cumbersome powered 2 TB external HDD. Encrypted restic/rclone backup to pCloud and a **tested restore** are required; an optional later unplugged USB-powered SSD can reduce ransomware risk but is not mandatory to start.

## Core jobs

**Remember:** archive the original voice, browse by date, search transcripts, replay the exact clip, optionally verify important memories manually.

**Act:** surface likely tasks, appointments and corrections from voice; provide a quick inbox and calendar drafts. Import delay is real: a pending Kodak clip cannot trigger a timely reminder until transferred and processed.

**Reflect (later):** keep occasional deliberately recorded voice letters to future self; revisit earlier answers, decisions and motivations. AI must not infer personal worth, diagnoses or life goals from selective short memos. AI exploration of recurring ideas is optional and grounded in source evidence.

**Explore (later):** propose evidence-linked relationships and optionally export visual canvases. Preserve accepted links and layouts in portable formats. Never let an AI regeneration overwrite a manually arranged board.

## Version 0 / MVP

- Copy-only, repeatable import from a selected folder containing exported Kodak audio.
- Hash-verified originals, source provenance and honest timestamps.
- Immediate encrypted backup before heavier processing; perform tested restore.
- Local Finnish transcription adapter with original machine output retained, and an easy way to flag/correct it.
- A simple Day / Inbox / Search experience with one-click audio playback and an explicit pending queue. Either a lightweight local browser UI or an existing viewer may be chosen after a concrete experiment.
- Task and calendar **candidates**, not automatic blind commitments; multiple items per clip. Handoff to the user's existing system once chosen, with no duplicated authoritative task completion.
- No user requirement to choose tags/categories at capture time.

## Deferred — desirable, not v0 blockers

- On-device or encrypted relay from Galaxy S24, notification delivery, Windows periodic wake timers, EdgeRouter remote wake, and mobile auto-scheduling.
- AI-discovered connections, semantic search, Q&A, graph and manual canvas layouts.
- Long-term intentions / life direction / quarterly voice letters as a deliberate practice, plus optional evidence-linked reflection.
- Fully automated calendar writes or two-way task sync.
- Cloud confidential inference, custom Finnish pseudonymization, multi-user, photo archive, family sharing, always-on background listening.

## Non-goals

- A replacement for the user's entire digital life or a general-purpose phone assistant.
- Guaranteed recognition of child speech or verbatim quotations from ASR.
- An app that autonomously concludes a user failed to meet goals merely because later recordings are silent.
- A complex mobile app or server-dependent architecture before the recorder pipeline is useful.

## Criteria for a good pilot

Over 30–60 days after a usable v0: the user willingly records and imports; can find and play known clips quickly; notices fewer forgotten action candidates; review time remains acceptable; backups can be restored; any optional reflection creates insight **by the user's assessment**, not AI self-scoring.
