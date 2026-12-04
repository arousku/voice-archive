# HANDOFF (max 40 lines, 4 000 bytes; history in docs/LOG.md)

Milestone: M2 Local Finnish transcription (approved 2026-11-04); M3 labelling tools only; M1 closed (ADR 0003).
Slice 1 `va items` (ADR 0006 APPROVED, plan docs/plans/2026-12-02-slice-1-items.md): 1a-1d on main (e4e7c45, PR #2). Mutation run done (6 killed), merged from branch items-1d-mut. Commit per slice; push only on owner approval.
Tests (4 `tests/test_va.py` launcher tests fail in a worktree: no .venv): `mkdir -p /dev/shm/va-test && TMPDIR=/dev/shm/va-test PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -t .`

## Next
1. `va review` (ADR 0007 APPROVED, docs/plans/2026-12-04-review.md): R1, A1, A2 and R3 done and merged to main (owner approved push and merge 2026-12-04). A2: the agent decided 5 of 11 Items (LOG 2026-12-04). R3: docs, 12 review mutants all killed. R2 page parked. Next: the owner chooses between M3 slices 3-5 and the remote ceiling test (ADR 0007 Q1 put `va review` first).
2. Items: `notes2` is the default (ADR 0005 (r); PR #4, 9036688). Memo/memory fault CLOSED: (s) `notes3` FAILED; wrong types get fixed with `va decide` (ADR 0007). `notes3` stays in the code, unused.
3. Scene Items (ADR 0005 (o)): tuning trial FAILED (LOG 2026-12-03). No holdout run. ROVER: CLOSED ((q) FAIL).
4. Last `va backup`: 2026-12-04 10:13 EET, Snapshot c0273c8f (after A2; no archive write since). `cloud` is back to false.
5. Branch restore-log, not pushed: C1 restore-test log done. ADR 0005 (t) DRAFT: remote ceiling test closed, owner will not label (M3 slices 3-5 stay parked; M4 gate has no labels). Waits for the owner's "approved". Then C2 or C3 (owner's choice).

## Decisions
- Privatemode GLM-5.3-Flash, reasoning `none`, Name list; fallback qwen3:14b. First cloud run 2026-12-03: 3 Records, attestation ok, DPA EEA wording accepted. ASR search closed, Whisper large-v3 stays (LOG 2026-12-02).
- Backup, language, Correction and WER decisions: docs/LOG.md, ADR 0003-0005.

## Open gaps
- Removal slice: align AGENTS.md "Keep original audio authoritative" with ADR 0002.
- Windows lock and paths untested. The entry records no ctranslate2 version.
- OWNER: update the Bitwarden note (RECOVERY.md is 7 210 bytes; the note has the 7 185-byte copy).
- OWNER: confirm the agent choices in LOG 2026-11-21 (M3 slice 2) and the 2FA code, `--again` and empty-text choices (s2d, s2e). `sample` not yet run on the real archive: `va sample --dry-run` first.
- R1: a `retry_cloud` Record can get a decision; with the switch on, `va items --pending` then selects and skips it each run (ADR 0007 Q5).
- A2: rec-0581817fcf934098 keeps 6 open Items (machine caption with misheard words). No decision, so `va items --again` may replace them (it reads the Transcription, never a Correction).
- Speakers merge: local diarization test (ADR 0004). M3 slices 3-5 parked since 2026-11-21; the owner will not label (2026-12-04).
