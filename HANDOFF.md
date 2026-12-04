# HANDOFF (max 40 lines, 4 000 bytes; history in docs/LOG.md)

Milestone: M2 Local Finnish transcription (approved 2026-11-04); M3 labelling tools only; M1 closed (ADR 0003).
Slice 1 `va items` (ADR 0006 APPROVED, plan docs/plans/2026-12-02-slice-1-items.md): 1a-1d on main (e4e7c45, PR #2). Mutation run done (6 killed), merged from branch items-1d-mut. Commit per slice; push only on owner approval.
Tests (4 `tests/test_va.py` launcher tests fail in a worktree: no .venv): `mkdir -p /dev/shm/va-test && TMPDIR=/dev/shm/va-test PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -t .`

## Next
1. `va review` (ADR 0007 APPROVED): R1, A1, A2, R3 merged (LOG 2026-12-04). R2 page parked.
2. Items: `notes2` is the default (ADR 0005 (r); PR #4, 9036688). Memo/memory fault CLOSED: (s) `notes3` FAILED; wrong types get fixed with `va decide` (ADR 0007). `notes3` stays in the code, unused.
3. Scene Items (ADR 0005 (o)): tuning trial FAILED (LOG 2026-12-03). No holdout run. ROVER: CLOSED ((q) FAIL).
4. Last `va backup`: 2026-12-04 22:30 EET, Snapshot d3e1b80d (covers `labels/excluded.txt` and `sample.jsonl`). `cloud` is back to false.
5. PR #10-#12 merged (834f470): restore-test log, ADR 0005 (t), `--pending` skip, C3 closed as designed.
6. M4 gate design (ADR 0005 (u) and (v)): PR #13 merged (`39a31e1`). Sample and Labels frozen (10 development, 20 test). Test Labels validated with 0 problems, 15 explicit Todos. Q17 fallback does not apply. SHA-256 in LOG 2026-12-05. Next: M3 slice 5, counts-only scoring tool. No `va items` run on the sample.

## Decisions
- Privatemode GLM-5.3-Flash, reasoning `none`, Name list; fallback qwen3:14b. First cloud run 2026-12-03: 3 Records, attestation ok, DPA EEA wording accepted. ASR search closed, Whisper large-v3 stays (LOG 2026-12-02).
- Backup, language, Correction and WER decisions: docs/LOG.md, ADR 0003-0005.

## Open gaps
- Removal slice: align AGENTS.md "Keep original audio authoritative" with ADR 0002.
- Windows lock and paths untested. The entry records no ctranslate2 version.
- OWNER: update the Bitwarden note (RECOVERY.md is 7 210 bytes; the note has the 7 185-byte copy).
- OWNER: confirm the agent choices in LOG 2026-11-21 (M3 slice 2) and the 2FA code, `--again` and empty-text choices (s2d, s2e).
- Second holdout (Q13) cannot run yet: the 30 sample ids are not in `excluded.txt`, and `sample --force` refuses while `labels/` holds label files.
- Speakers merge: local diarization test (ADR 0004).
