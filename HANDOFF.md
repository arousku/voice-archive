# HANDOFF (max 40 lines, 4 000 bytes; history in docs/LOG.md)

Milestone: M5 real-use pilot started 2026-12-06. First review 2027-01-05. See the M5 checklist in the implementation plan.
On Windows, double-click `scripts/Voice Archive.cmd` to use the existing workflow in one window.

**High-priority follow-up — M4.** It closes on its gate alone (docs/02); `tasks.md`, `.ics`, sync and handoff states wait for the pilot review.
Tests: set up .venv in each checkout per README. `mkdir -p /dev/shm/va-test && TMPDIR=/dev/shm/va-test PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -t .`

## Next
0. M5 #37–40 open. Owner on the PC, in WSL from the checkout while idle: `PYTHONPATH=src .venv/bin/python -B scripts/pilot_counts.py --private`. Keep output local. Record review time, usefulness, misses, playback times, voluntary opens, late Todos and unlogged failures separately. Check the latest backup against the last tested Snapshot. Review on 5 January (#41).
1. **M4**: end review done, four findings fixed (LOG 2026-12-13). `todo_pass = true` since 2026-12-13; re-run done. Open: the owner judges the M4 gate at the 2027-01-05 pilot review (friction included) and closes the trial work with a LOG line (ADR 0008 H7).
2. #40: last documented backup 2026-12-13. Last documented restore-test passed 2026-12-11 on an earlier Snapshot. Owner to compare current local evidence for the same Archive root and repository. `cloud` remains true by owner request.
3. R2 review page parked. Keep `notes2` and use `va decide` for wrong types (ADRs 0005 and 0007).

Post-pilot proposals: docs/02, “Post-pilot considerations”. Not commitments.

## Decisions
- Privatemode GLM-5.3-Flash, reasoning `none`, Name list; fallback qwen3:14b. First cloud run 2026-12-03: 3 Records, attestation ok, DPA EEA wording accepted. ASR search closed again 2026-12-11 (ADR 0005 (aa)-(ae): Chirp 3, Gemini, OpenAI, Soniox all fail); Whisper large-v3 stays.
- Backup, language, Correction and WER decisions: docs/LOG.md, ADR 0003-0005.

## Open gaps
- #57 [privacy audit](docs/research/privacy-data-flows-2026-12-23.md). Prioritize local HTTP proxy bypass, changes to local flags between chats and State root overlap with backups. Also review Name list overmatching, diagnostic text and allowed cloud models.
- #58 [family privacy](docs/research/family-privacy-2026-12-23.md). Owner decisions pending on consent, access, objections and succession. Legal questions separate. No policy changes.
- Long Unclear Records: passage trial caught 10 of 12 readable Memory Labels but added unsupported Memories. Proposed offline replay in the extraction-quality plan needs separate text review approval.
- Event time known limits (docs/02): ranges, unchecked clock, `saattaa` as "to escort", one-hour doubt past a clock change. Stored Summary lines are not re-checked for noon.
- Todo pass: `va score` task lines label each Todo with the run model (labelled clips only, which get no pass).
- `va score` on the 19-clip Holdout gives `pass: null` and can exit 0. That is not a pass (M4_END_REVIEW F5).
- Guide: settle the past-tense must-verb form (explicit or vague) before any future Round of labels (review note, LOG 2026-12-11).
- After step 3, `replay`/`lines`/`vote` refuse the round-1 trial folders (the sample changed); their numbers stay in the LOG.
- Removal slice: align AGENTS.md "Keep original audio authoritative" with ADR 0002.
- #53: native Windows lock and PowerShell self-test passed in CI. Explorer and real WSL integration remain untested.
- OWNER: update the Bitwarden note (RECOVERY.md is 7 210 bytes; the note has the 7 185-byte copy).
- OWNER: confirm the agent choices in LOG 2026-11-21 (M3 slice 2) and the 2FA code, `--again` and empty-text choices (s2d, s2e).
- Q9 weekly rate needs a known observation period. The Event time rules cover single recognized windows and can miss ranges and phrases inside a Span.
- Speakers merge: local diarization test (ADR 0004).
