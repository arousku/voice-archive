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
6. M4 gate design: ADR 0005 (u) APPROVED (grilling Q1-Q14, branch m4-gate-design): blind agent text labels on 30 seeded clips, M3 slices 3 and 5 return, slice 4 dropped. Guide text-label section APPROVED. Slices 3 (`va labels`) and 3b (`sample`: quotas 7/5/18, no cap, no flag, `labels/excluded.txt`) done, not pushed. Sample FROZEN on the real archive (seed 0, 30 clips, LOG 2026-12-04). Development labels done (10 clips, LOG). ADR 0005 (v) APPROVED (list, verb, due rules; Q17 fallback; holdout plan). Test labels written, review 2026-12-07 FAILED 4 of 7: redo all 20 (LOG grilling Q1-Q16). ADR 0005 (w) APPROVED (choice A); old test.jsonl moved to labels/drafts/ (LOG). Redo of all 20 done (LOG 2026-12-07, sha256 b4a44537..., problems 0; high effort not confirmed). NOT frozen. ADR 0005 (x) APPROVED (one episode is one Memory; LOG). Next: second review of the 7 ids by (v), (w) and (x) (Q7, fresh session, owner approves the run), then freeze, `va backup`. No `va items` on the 30 clips before that.

## Decisions
- Privatemode GLM-5.3-Flash, reasoning `none`, Name list; fallback qwen3:14b. First cloud run 2026-12-03: 3 Records, attestation ok, DPA EEA wording accepted. ASR search closed, Whisper large-v3 stays (LOG 2026-12-02).
- Backup, language, Correction and WER decisions: docs/LOG.md, ADR 0003-0005.

## Open gaps
- Slice 5 (scoring): also print explicit-Todo and vague-Todo recall as counts beside the Q17 mark (all 31 Todos; 9 explicit). Pass mark unchanged; decided before any scoring.
- Removal slice: align AGENTS.md "Keep original audio authoritative" with ADR 0002.
- Windows lock and paths untested. The entry records no ctranslate2 version.
- OWNER: update the Bitwarden note (RECOVERY.md is 7 210 bytes; the note has the 7 185-byte copy).
- OWNER: confirm the agent choices in LOG 2026-11-21 (M3 slice 2) and the 2FA code, `--again` and empty-text choices (s2d, s2e).
- Second holdout (Q13) cannot run yet: the 30 sample ids are not in `excluded.txt`, and `sample --force` refuses while `labels/` holds label files.
- Speakers merge: local diarization test (ADR 0004).
