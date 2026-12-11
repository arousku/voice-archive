# HANDOFF (max 40 lines, 4 000 bytes; history in docs/LOG.md)

Milestone: M5 real-use pilot started 2026-12-06. First review 2027-01-05. See the M5 checklist in the implementation plan.
On Windows, double-click `scripts/Voice Archive.cmd` to use the existing workflow in one window.

**High-priority follow-up — M4 Actions Inbox.** The separate Todo pass found 10/15 explicit Todos (target 11), with 16 false positives among 32 additions. Improve recall and reduce review work on the 30 tuning clips before opening the fresh holdout. See the M4 plan and LOG.
Tests (4 `tests/test_va.py` launcher tests fail in a worktree: no .venv): `mkdir -p /dev/shm/va-test && TMPDIR=/dev/shm/va-test PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -t .`

## Next
0. **LLM trial round for the M4 Todo pass** (plan `docs/plans/2026-12-11-llm-trial-round.md`; LOG 2026-12-11): steps 0-0d done ((af) child rule FAIL). (ag): scope prompt `m4-todo-vague` FAIL (22/31, 47.3%, 29 false) but wins over the control. ADR 0005 (ah) + ADR 0006 zero-retention amendment APPROVED: 4 arms x 3 runs, mean marks, stop at first pass (GLM-5.3, then OpenRouter ZDR Gemma 4 31B, Claude Opus 5.5, GPT-6.1 Sol). Arm 1 (GLM-5.3) FAIL: mean false additions 18.0 > 17 (recall 23.0, precision 54.9% met). Next: arm 2 (Gemma 4 31B); arms 2-4 need the owner's OpenRouter "ZDR only" confirmation and a same-day ZDR list re-check.
1. **Summary lines tab** (plan `docs/plans/2026-12-06-summary-lines.md`): L1 `va list --lines` done (0f85da9). L2 tab done; PR #15 open (all 21 commits since #14). Owner Windows smoke test pending (plan L2 checklist).
2. `va review` (ADR 0007 APPROVED): R1, A1, A2, R3 merged (LOG 2026-12-04). R2 page parked.
3. Items: `notes2` is the default (ADR 0005 (r); PR #4, 9036688). Memo/memory fault CLOSED: (s) `notes3` FAILED; wrong types get fixed with `va decide` (ADR 0007). `notes3` stays in the code, unused.
4. Scene Items (ADR 0005 (o)): tuning trial FAILED (LOG 2026-12-03). No holdout run. ROVER: CLOSED ((q) FAIL).
5. Pilot backup baseline: 2026-12-04 22:30 EET, Snapshot d3e1b80d. Archive changes followed. The active Archive and repository have no matching restore-test entry in the local log. `cloud` remains true by owner request.
6. PR #10-#12 merged (834f470): restore-test log, ADR 0005 (t), `--pending` skip, C3 closed as designed.

## Decisions
- Privatemode GLM-5.3-Flash, reasoning `none`, Name list; fallback qwen3:14b. First cloud run 2026-12-03: 3 Records, attestation ok, DPA EEA wording accepted. ASR search closed again 2026-12-11 (ADR 0005 (aa)-(ae): Chirp 3, Gemini, OpenAI, Soniox all fail); Whisper large-v3 stays.
- Backup, language, Correction and WER decisions: docs/LOG.md, ADR 0003-0005.

## Open gaps
- Removal slice: align AGENTS.md "Keep original audio authoritative" with ADR 0002.
- Windows lock and paths untested. The entry records no ctranslate2 version.
- OWNER: update the Bitwarden note (RECOVERY.md is 7 210 bytes; the note has the 7 185-byte copy).
- OWNER: confirm the agent choices in LOG 2026-11-21 (M3 slice 2) and the 2FA code, `--again` and empty-text choices (s2d, s2e).
- Q9 weekly rate needs a known observation period. The Event time rules cover single recognized windows and can miss ranges and phrases inside a Span.
- Speakers merge: local diarization test (ADR 0004).
