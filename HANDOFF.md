# HANDOFF (max 40 lines, 4 000 bytes; history in docs/LOG.md)

Milestone: M2 Local Finnish transcription (approved 2026-11-04); M3 labelling tools only; M1 closed (ADR 0003).
Slice 1 `va items` (ADR 0006 APPROVED, plan docs/plans/2026-12-02-slice-1-items.md): 1a-1d on main (e4e7c45, PR #2). Mutation run done (6 killed), merged from branch items-1d-mut. Commit per slice; push only on owner approval.
Tests (4 `tests/test_va.py` launcher tests fail in a worktree: no .venv): `mkdir -p /dev/shm/va-test && TMPDIR=/dev/shm/va-test PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -t .`

## Next
1. OWNER chooses: M3 slices 3-5 (parked) or the remote ceiling test (deferred, ADR 0005).
2. Scene Items (ADR 0005 (o)): tuning trial FAILED (LOG 2026-12-03); `notes` stays default; built on docs-1c-confirm (not merged). No holdout run.
3. ROVER trial: plan docs/plans/2026-12-03-rover-trial.md RUN: arm A FAIL, arm B PASS (ceiling only; LOG). Arm C PASS; (q) holdout picked (LOG, keep from `va items`); (q) RUN: OWNER judges `<State root>/summary-trials/pm-q/judging.txt`; then open `key.json` (pass: voted better on 3 more clips than worse).
4. OWNER: `va backup` (Records changed by the cloud run of 2026-12-03). `cloud` is back to false.

## Decisions
- Privatemode GLM-5.3-Flash, reasoning `none`, Name list; fallback qwen3:14b. First cloud run 2026-12-03: 3 Records, attestation ok, DPA EEA wording accepted. ASR search closed, Whisper large-v3 stays (LOG 2026-12-02).
- Backup, language, Correction and WER decisions: docs/LOG.md, ADR 0003-0005.

## Open gaps
- Removal slice: align AGENTS.md "Keep original audio authoritative" with ADR 0002.
- `restore-test` logs nothing. Windows lock and paths untested. The entry records no ctranslate2 version.
- OWNER: update the Bitwarden note (RECOVERY.md is 7 210 bytes; the note has the 7 185-byte copy).
- OWNER: confirm the agent choices in LOG 2026-11-21 (M3 slice 2) and the 2FA code, `--again` and empty-text choices (s2d, s2e). `sample` not yet run on the real archive: `va sample --dry-run` first.
- Speakers merge: local diarization test (ADR 0004). M3 slices 3-5 parked since 2026-11-21.
