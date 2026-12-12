# HANDOFF (max 40 lines, 4 000 bytes; history in docs/LOG.md)

Milestone: M5 real-use pilot started 2026-12-06. First review 2027-01-05. See the M5 checklist in the implementation plan.
On Windows, double-click `scripts/Voice Archive.cmd` to use the existing workflow in one window.

**High-priority follow-up — M4 Actions Inbox.** The separate Todo pass (ADR 0008, APPROVED) is being built in slices (item 0).
Tests (4 `tests/test_va.py` launcher tests fail in a worktree: no .venv): `mkdir -p /dev/shm/va-test && TMPDIR=/dev/shm/va-test PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -t .`

## Next
0. **Todo pass (ADR 0008)**: T1, T2 and T3 merged (PRs #23, #24 and #25). T4 lag report built on `todo-pass-t4`. The Holdout lag measurement and end-of-M4 review need separate approval. The T2 dry run and run are owner steps. If the dry run's `labelled` count is well under 40, stop and check for a missing Round. Before switch-on, re-read ADR 0006 Q10 for `glm-5.3`, decide H8 and take a backup. A set-up change needs a new Holdout.
1. **Summary lines tab** (plan `docs/plans/2026-12-06-summary-lines.md`): L1 `va list --lines` done (0f85da9). L2 tab done; PR #15 open (all 21 commits since #14). Owner Windows smoke test pending (plan L2 checklist).
2. `va review` (ADR 0007 APPROVED): R1, A1, A2, R3 merged (LOG 2026-12-04). R2 page parked.
3. Items: `notes2` is the default (ADR 0005 (r); PR #4, 9036688). Memo/memory fault CLOSED: (s) `notes3` FAILED; wrong types get fixed with `va decide` (ADR 0007). `notes3` stays in the code, unused.
4. Scene Items (ADR 0005 (o)): tuning trial FAILED (LOG 2026-12-03). No holdout run. ROVER: CLOSED ((q) FAIL).
5. Pilot backup baseline: 2026-12-04 22:30 EET, Snapshot d3e1b80d. Latest: Snapshot a52e2dbe (2026-12-11, after the (ak) baseline). Restore-test passed 2026-12-11 on a52e2dbe (0 added, changed or missing; LOG). `cloud` remains true by owner request.
6. PR #10-#12 merged (834f470): restore-test log, ADR 0005 (t), `--pending` skip, C3 closed as designed.

## Decisions
- Privatemode GLM-5.3-Flash, reasoning `none`, Name list; fallback qwen3:14b. First cloud run 2026-12-03: 3 Records, attestation ok, DPA EEA wording accepted. ASR search closed again 2026-12-11 (ADR 0005 (aa)-(ae): Chirp 3, Gemini, OpenAI, Soniox all fail); Whisper large-v3 stays.
- Backup, language, Correction and WER decisions: docs/LOG.md, ADR 0003-0005.

## Open gaps
- Long Unclear Records: passage trial caught 10 of 12 readable Memory Labels but added unsupported Memories. Proposed offline replay in the extraction-quality plan needs separate text review approval.
- The M4 synthetic gate stays open (docs/02). “Might” can set an Event time, and “half past noon” can pass for “noon”. Ranges can drop without an ambiguity marker. An unchecked clock suppresses the late-import marker even for a full spoken date.
- Todo pass, before switch-on: the GUI "Suggest Items" confirm names Privatemode but not the second model (`glm-5.3`); `va score` task lines label each Todo with the run model (labelled clips only, which get no pass).
- Guide: settle the past-tense must-verb form (explicit or vague) before any future Round of labels (review note, LOG 2026-12-11).
- After step 3, `replay`/`lines`/`vote` refuse the round-1 trial folders (the sample changed); their numbers stay in the LOG.
- Removal slice: align AGENTS.md "Keep original audio authoritative" with ADR 0002.
- Windows lock and paths untested. The entry records no ctranslate2 version.
- OWNER: update the Bitwarden note (RECOVERY.md is 7 210 bytes; the note has the 7 185-byte copy).
- OWNER: confirm the agent choices in LOG 2026-11-21 (M3 slice 2) and the 2FA code, `--again` and empty-text choices (s2d, s2e).
- Q9 weekly rate needs a known observation period. The Event time rules cover single recognized windows and can miss ranges and phrases inside a Span.
- Speakers merge: local diarization test (ADR 0004).
