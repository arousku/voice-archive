# 02 — Implementation plan (bounded milestones)

**Build order:** Kodak preservation → restore → local Finnish speech-to-text → daily use → action candidates → optional enhancements. **Stop after the milestone the user has approved.** Do not implement the roadmap as a monolith.

## M0 — Repository and synthetic import spike (first assignment)

**Goal:** Prove a safe, repeatable, OS-neutral import using only invented/test recordings.

Deliver:
- Python 3.12 project; `uv` recommended if present, but support a conventional `venv`/pip path. CLI entrypoint `voice-archive` (or `python -m voice_archive`). Commands: `init`, `import <folder> --dry-run`, `import <folder>`, `list`, `verify`.
- Source file scanning for explicitly supported audio extensions (initial allowlist `.wav`, `.mp3`, `.m4a`, `.wma` if a sample proves Kodak uses it; unsupported files reported, never overwritten). No assumption that VRC550 output is MP3 or WAV until a real local test establishes it.
- Import only from a user-selected source folder. Read-only/hash original, copy into archive content-addressed originals using temporary file + `fsync`/atomic rename where possible, re-hash and verify. Deduplicate identical bytes; preserve source names and import occurrences, never delete source.
- One portable, human-readable JSON sidecar per *unique audio content* with versioned schema, original filename(s), source device (`unknown` unless known), import time, candidate recorded time **with confidence/source**, duration when detectable, and processing status. Preserve raw timestamps without silently converting them to event dates.
- CLI `verify` reports broken references and hashes without modifying files. A deterministic inventory is produced in machine-readable form.
- Tests on synthetic fixtures: idempotent re-import, same filename/different bytes, different filenames/same bytes, non-audio, zero-byte, mid-copy failure, filename Unicode, interrupted run, clock missing/wrong, source non-deletion, no network, path traversal avoidance, archive outside repo.
- `README` setup for Windows, later Linux/macOS. `.gitignore` excludes archives, secrets, logs, model files and personal audio.

**Definition of done:** Rerunning import on synthetic folder doesn't duplicate audio or lose provenance; test suite passes; manual inspection of JSON is understandable; `verify` passes. **No ASR, database, web UI or cloud access in M0.**

## M0.6 — Timeline and recorder time (owner-approved 2026-11-03)

**Goal:** Let the owner play recordings in time order with only a file manager, and read the recorder's start time correctly.

Deliver: record schema 2 with Recorded time from the Kodak file name and End time from the mtime; explicit `migrate`; `clock-check` per device (ADR 0001) with an atomic recompute and a change log; a Timeline folder of copies outside the Archive root, updated after `import`, `migrate` and `clock-check`, with `timeline --rebuild`. Only reads Originals. Synthetic tests and mutants.

**Gate:** tests and mutation check pass; the owner migrates the real archive, `verify` passes, and the Timeline plays in order.

## M1 — Preservation and encrypted recoverability

**Goal:** Ensure real recordings can survive disk failure *before* they are processed.

Deliver (slim restic, ADR 0003; owner-approved 2026-11-03):
- `backup`: takes the archive lock (stops with a message if an import runs), checks that the Archive root is not in OneDrive, pCloud Drive or any auto-sync folder, and runs restic with the rclone backend to pCloud. The snapshot holds the Archive root without `.staging/` and `.lock`. Password only through `RESTIC_PASSWORD_FILE`. On failure: **NOT REMOTELY PROTECTED**, non-zero exit, nothing deleted. Not run automatically after `import`. The owner runs it promptly after an import.
- `restore-test`: `restic check`, then a full restore of the latest snapshot into a new temporary folder (mode 700, not in a sync folder). Check each Original's SHA-256 against its name, report Records changed since the snapshot, delete the folder even on failure.
- A backup log in the State root. `list` and `import` print "Last good backup: …; N Records imported since".
- `docs/RECOVERY.md` (kept under ~7 400 bytes for a Bitwarden note; setup, backup and restore-test are in `docs/BACKUP.md`): setup, Recovery kit, restore one file and all files on a new PC, `restic unlock`, credential handling, and what happens when pCloud or the network is unavailable. Don't treat the VPS relay as a backup.
- Keys never in pCloud; one copy in a separate end-to-end encrypted account (the owner's Bitwarden).
- No `forget`/`prune` until audio removal exists (ADR 0002). Tests use a fake runner and a local restic repository; no test touches pCloud.

**Gate:** One known file restored from an actual encrypted remote repository and hash-matched; Recovery kit stored outside the PC and outside pCloud. **Before real family data or ASR, demonstrate recovery.** Existing powered 2TB HDD is not a prerequisite.

## M2 — Local Finnish transcription, optional acceleration

**Goal:** Keep recordings useful even when ASR fails.

Design: ADR 0004 (owner-approved 2026-11-04). Every result is a machine caption; M2 has no Verified transcript and no child-quote flag.

Deliver, in slices:
- s2a docs. s2b spike (install, CUDA/CPU check, one espeak clip). s2c schema 3 + `migrate`.
- s2d ASR interface, dummy backend, `transcribe --pending/--again`, lock per write, failure state, hash check.
- s2e `correct`, `show`. s2f `faster-whisper` backend, `asr.toml`, real-backend tests.
- s2g `benchmark` report. s2h `docs/ASR.md` (setup, model download, offline run).
- End: eight safety mutants, fresh-session end review with a larger model, then the owner's gate.

Rules: no API calls; code never downloads a model (`local_files_only=True`); CPU fallback with a warning; no failure destroys audio; re-run adds a Transcription and never replaces an older one or a Correction; missing confidence stays unknown.

**Gate:** A small private on-device benchmark with real Kodak clips reviewed locally by the user, including latency and meaningful errors (`large-v3` vs `large-v3-turbo`, VAD on and off). Do not copy transcripts into coding-agent logs.

## Audio removal (after M2; not approved yet)

Kept selection, Verified transcript confirmation (with a speech map for recordings with little speech) and removal of other Originals under ADR 0002, with remote `forget`/`prune`. Needs its own grilling and owner approval before work starts.

## M3 — Everyday experience: Day + Search

**Goal:** Finding and replaying recordings is pleasant without manual filing.

Deliver:
- Rebuildable SQLite FTS5 (verify Finnish inflected name retrieval via comparison of tokenization/trigram or other approaches; don't assert perfect Finnish stemming). DB is an index only, not the sole copy of user data.
- Small local browser UI bound to `127.0.0.1` or an existing viewer *after a brief usability spike*. Day/timeline, player linked to source audio, recorded/imported times clearly distinguished, transcript editing/history, FTS search, failed/missing transcription visible, stable IDs, keyboard-friendly controls.
- Benchmark Obsidian on 10–20 fictional clips: day view, audio, correction, tasks; if wiki-like friction persists, do **not** force it. UI choice does not affect archive format.

- ADR 0005 (owner-approved 2026-11-19): the owner labels 30 clips from the audio during M3 (docs/research/labelled-test-plan.md); the same labels serve the M4 gate. Amendment 2026-11-21: M3 is approved for the labelled-test tools only (`va`, sampling script, label format and validator, `label` page, scoring tool; branch `m3-labels`), no extraction code. Child-note timeline layout: throwaway prototype on synthetic data in the vault pilot.
- ADR 0005 (t) and (u) (2026-12-04): the owner does not label. Slices 3 and 5 come back for text labels written by the agent (label format and validator, counts-only scoring tool); slice 4 (`label` page) is dropped. M3 closes when slice 5 is done.

**Gate:** User can retrieve 10 known synthetic or locally generated test moments and play them quickly; no source editing required; an ASR failure doesn't hide the clip.

## M4 — Actions Inbox + calendar drafts (small product)

**Status — high-priority follow-up.** ADR 0008 uses the Round 2 Holdout as evidence for recall, precision and Event time on real text. T1 through T3 are merged. T4 has synthetic evidence for the Q8 lag report.

**Close rule (owner, 2026-12-13).** M4 closes on its gate alone, including the two import lags. The `tasks.md` export, `.ics`, `sync` and the handoff states move to after the pilot review. They are not part of the M4 close.

**Still open.** The owner judges the M4 gate at the pilot review on 2027-01-05. This includes the review friction (Todos per week, false-addition share, yes or no). The LOG line that closes the trial work (ADR 0008 H7) is also open.

**Done 2026-12-13 (counts in [LOG.md](LOG.md)).** The four saved (ak) runs, re-scored, show 0 date flags in each. The re-score covers the date fields, not the Event time lines. Import lags on 19 Records: from recording to import, median 821746 s (9.5 d) and maximum 1073177 s (12.4 d). From import to Items, median about 2221300 s (25.7 d) and maximum about 3342300 s (38.7 d). The clips were held back for the test, so this second lag is not the normal delay. The end-of-M4 review is done ([M4_END_REVIEW.md](M4_END_REVIEW.md)), with no blocker, and its four findings are fixed.

**Goal:** Surface candidates without creating false obligations or missing deadlines silently.

Deliver:
- Deterministic baseline for explicit action/deadline patterns; optional **local** model can be compared using a labelled dataset if rule baseline fails. Candidate items support multiple items per clip: task, appointment, memory, thought/intention, correction.
- Each candidate cites original clip + span/transcript + provenance; mark ambiguous and missed-before-import deadlines; recorded time used only if trusted. Never auto-add deadlines on uncertain language.
- Inbox: accept, dismiss, 'thought not task', edit. Approved calendar handoff via `.ics` or validated Google Calendar prefill; user confirms in calendar. For tasks, use one existing authoritative task app/list, not a second perpetual task database. Record handoff, not speculative completion.
- Explicit states: recorded → arrived → preserved → transcribed → candidate → reviewed → handed-off; **no 'reminder scheduled' without scheduler acknowledgement.**

- ADR 0005: task and child-note candidates with a passive summary line (local model, guard, quoted-span fallback), thought-or-task owner choice, `sync` command, `tasks.md` for manual paste into Keep.
- ADR 0005 (u) (2026-12-04): Items come from `va items` (`notes2` on Privatemode, ADR 0006); M4 builds no rule baseline for Items, so the first Deliver line no longer applies to Items. M4 rules apply to due dates only.

**Gate:** Hand-labelled Finnish clips show useful recall with tolerable false positives; import lag measured; no silent wrong due dates; review friction tolerable. Since ADR 0005 (u): the evidence is blind agent labels from the Whisper text on 20 frozen test clips (extraction recall from machine text, not recall from the audio); explicit Todo recall at least 70%, precision at least 50%, zero unsupported dates on real text and zero missed planted faults on synthetic text; two import lags measured; Todos per week and their false-positive share, plus the owner's yes-or-no on that amount. Urgent reminders remain **unreliable until the phone delivery loop is actually validated**.

**Q7 synthetic findings (owner decisions, 2026-12-13).**

1. Fixed. A Todo with a soft word gets no Event time. A stored `due` on such a Todo is no longer shown. The fixed list:
   - English: might, may (also `MAY`; `May` is the month), could, should, would, `'d`, probably, ought to, oughta, hope to.
   - Finnish: the conditionals of pitää, voida, saattaa, haluta, kannattaa, tahtoa and taitaa, with the spoken short forms; saattaa and taitaa (all listed forms); varmaan, varmaa, luultavasti, vaikka, kai, ehkä and jos with their endings, `olisi hyvä`.
   - Czech: every conditional with bych, bys, bychom, byste or bysme (also kdybych); by with mohl, měl, chtěl or rád; bylo by dobré; snad, asi, nejspíš, nejspíše.
2. Fixed. A quarter or half past or to noon or midnight is not noon or midnight. A Summary line that changes one into the other is dropped. `va score` uses the same check.
3. Known limit. A multi-day range is dropped without an ambiguity marker.
4. Known limit. A full spoken date shows as said with an unchecked clock, without a late-import marker.
5. Known limit. A deadline past the next clock change can be in doubt by one hour. An import in that hour shows "may have passed". The rule takes the two Finnish offsets (+02:00 and +03:00).

**Not soft, on purpose.** These keep the Event time: can, voin, můžu, want, haluan, past-tense must (piti, musel jsem), must, need to, täytyy, pitää, musím.

**Other known limits of the soft words.**

- `saattaa` also means "to escort", so a firm `Pitää saattaa lapsi kouluun huomenna` shows no Event time.
- `varmaa` can also mean "certain" (`Varmaa on`), and `vaikka` can mean "even if". Both hide the Event time.
- `'d` can also mean "had", and `would` can be past habit. Both hide the Event time.
- The check reads only the Span. A soft word anywhere in the Span hides the Event time, also in another clause: `Petr by chtěl knihy zpátky, vrať je do pátku.` shows none.
- An English "by" before an English time word or date is not the Czech `by`. Another English "by" beside a Czech participle hides the Event time. A Czech `by` before an English time word does not count.
- A Czech third-person `by` with another participle (`Petr by zavolal`) and the `aby` forms keep the Event time.
- A capitalised `Kai` is a name, also when it starts a sentence and means "probably".
- `olisi hyvä` allows one word between. Words outside the list, for example `todennäköisesti`, keep the Event time.

**Known limits of the noon rule.** "A quarter of noon" and "ten past noon" still count as noon. The same applies to midnight. The rule acts when Items are built and in `va score`; a stored Summary line is not checked again.

**Q8 import lag evidence.** For the adopted gate, use the four saved (ak) runs from the 2026-12-11 Holdout PASS entry. Report each run over the same 19 Round 2 Holdout Records. The `lags` command in `scripts/todo_pass_trial.py` takes one saved folder name in the State root. It checks the test IDs against the trial manifest and uses the first Import occurrence and the saved run's `items_run.created_at`. Recorded time uses the stored Clock check offset. Missing, conflicting or unverified Recorded time affects only the first lag. The command parses the sample, manifest, selected Sidecars and saved runs locally. Output contains only counts, median and maximum in seconds, and the number left out of the first lag. Neither lag has a pass mark. [LOG.md](LOG.md)

## M5 — 30–60-day real pilot and decision gate

Use in normal life, tracking only operational metrics, not sensitive content: import latency, failures, restore status, ASR corrections, action hit/miss samples, review time, known-moment retrieval, whether UI gets reopened voluntarily. Address any recurring import/backlog problem before adding AI or more UIs. Two **optional** voice letters may be recorded manually (one now, one later); no coaching product needed.

**Pilot window.** Start 2026-12-06. Review after 30 days on 2027-01-05. Use the existing import, Transcription, Items and Timeline workflow.

Use the [local pilot helper](../README.md#pilot-observations) for first imports through 4 January EET.
It groups weeks from Sunday, excludes both research samples and the one-time Todo additions,
and leaves ambiguous weekly counts blank. Record useful suggestions and review minutes manually.
Check for missed actions on a separate listening sample before looking at suggestions. Time finding
the Record and hearing the words separately. Count failed attempts and voluntary opens.
Keep failures and late arrivals that the logs cannot establish in the local note.

Keep a short weekly note outside the repository. Record counts and elapsed times. Use the Recorder time only when a Clock check supports it. Leave an unmeasured field blank and use zero for a measured zero.

| Week ending | Imports and delays | Processing failures | Review minutes and Corrections | Retrieval attempts and time to playback | Voluntary opens | False and missed actions in a small checked sample | Backup and restore status |
|---|---|---|---|---|---|---|---|
| Example only | 3 imports, delays 2 h, 5 h, 1 day | 1 Transcription failure | 8 min, 1 Correction | 2/2 played, 20 s and 45 s | 2 | 1 false, 1 missed, 4 candidates checked | Backup passed, restore unmeasured |

During ordinary use, record the time from looking for a known moment to hearing it. For the action sample, check the source locally and tally only the false and missed candidates. Record successful backups and restore-tests for the active Archive and repository. Use the steps in [BACKUP.md](BACKUP.md).

**Decision:** If the habit is valuable, pick one next improvement. If not, simplify. Avoid judging a whole life from biased snippets.

## M6+ — Deferred enhancements, individually approved

- Kodak USB-C phone import: plugging in the recorder starts the app's copy of new Originals to a location set up for sync. Plugging in is the only manual step in normal use. Allow up to an hour per batch. Prioritize reliable copies and visible failures.
- Evidence-backed semantic relationships, portable accepted links and derived JSON Canvas views; generated canvases must not overwrite manually rearranged ones.
- Reflective prompts and letters, user-authored goals/questions; optional grounded Q&A, no diagnosis, personality scoring or inferred failure from silence.
- S24 as **secondary recorder** with automatic or manual encrypted transfer; UpCloud as optional temporary ciphertext relay; processing still on home PC; no remote AI assumed.
- Windows S3 periodic-wake experiment **only after** data pipeline is useful; the MT7921 currently reports `WakeOnMagicPacket: Unsupported` and is not `wake_armed`. Never make WoWLAN a dependency. Router/ethernet bridge work is an alternative only if measured urgent need warrants it.
- Return path for alert candidates requires actual phone-side acceptance/scheduling and delivery tests; 'uploaded' or 'processed' is not 'reminder set'.
- Only after user-reviewed payload and attestation/provenance testing: optional confidential remote AI adapter. Not required.

## Post-pilot considerations (proposals, not commitments)

Recorded 2026-12-27 against baseline `6a2bf0df`. Nothing here starts before the 2027-01-05 review. A change to an ADR needs a separate decision.

1. **Labelled Records before a bulk ASR rebuild.** Block reruns on labelled Records until evaluation Labels pin a Transcription or use anchors in audio milliseconds. A Label line stores a Transcription id today, but `va labels` and `va score` require it to be the newest one. A rerun therefore makes frozen Labels stale.
2. **Audio removal.** Revisit the eventual removal in [ADR 0002](adr/0002-audio-removed-only-after-verified-transcript.md). Retranscription over several years needs recoverable Originals. Removal is not built.
3. **Durable data and model output.** Layer 1 (Originals and source facts) and Layer 3 (human or agent decisions) are durable. Layer 2 is model output. Where a Sidecar mixes them, consider separating durable Corrections, Item decisions and device metadata from Layer 2. Labels and Clock checks already have their own files. Include Labels and device metadata in backup reminders and restore tests. The reminder already watches device files, but not Labels. The restore test does not compare either with the live Archive.
4. **Safe rebuild.**
   - Write an immutable run manifest (a new file, not the Sidecar) for each (`clip_id`, `run_id`) pair. `clip_id` means the Record id.
   - Build in a shadow location first, and keep a rollback.
   - Use spans in audio milliseconds as the primary spans.
   - Let Stage 2 (Item extraction) accept a chosen Transcription or Correction as an optional input.
   - Add a lock for each stage.
   - Keep an edited type and Summary line on reopen. Today reopen restores the model's values, and the edited Summary line is lost. This needs an [ADR 0007](adr/0007-item-review.md) change.
   - Freeze historical Todos when an Item decision is made (Freeze-on-Triage), so that a rebuild does not replace them.
5. **Second recorder.** A second recorder triggers a thin Stage 0 (ingest) adapter into the same pipeline. Give each `device_id` a profile for the timestamp format and the Clock check offset ([ADR 0001](adr/0001-device-clock-offset-not-zone-rules.md)); zone rules would need a new decision. Detect the codec with `ffprobe`, not by the extension alone. Add an optional `decode_channel_mode` and a browser cache for Layer 2 data only if needed.
6. **Audio timing: closed for the current recorder only** (Researcher, 2026-12-27; reported, not probed again here).
   - Evidence: a synthetic 30-minute `ffmpeg` timing test (Path A), and reported `ffprobe` results.
   - Format: MP3 (MPEG-2 Layer III), 16 kHz stereo, strict 160 kbps CBR, uniform 720-byte frames, no Xing/LAME header.
   - No VBR drift concern, and no offset math for each codec.
   - Recommended: match spans by overlap with a ±500 ms tolerance, and start playback about 300–500 ms early (preroll).
   - A different recorder needs its own check.

## Original M0 assignment (historical)

The current milestone is M5. See [HANDOFF.md](../HANDOFF.md) for active work and owner decisions.

The first assignment covered M0 alone and used synthetic data. Its original instructions are in [the launch prompt](../prompts/START_IMPLEMENTATION.md).
