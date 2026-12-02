# HANDOFF (max 40 lines, 4 000 bytes; history in docs/LOG.md)

Milestone: M2 Local Finnish transcription (approved 2026-11-04); M3 labelling tools only; M1 closed (ADR 0003).
Slice 1 `va items` (ADR 0006 APPROVED, plan docs/plans/2026-12-02-slice-1-items.md): 1a and 1b on main (2b074ef). 1c pushed as branch items-1c (137aa79), not merged. 1d (docs) on items-1c, committed, not pushed. Commit per slice; push only on owner approval.
Tests (4 `tests/test_va.py` launcher tests fail in a worktree: no .venv): `mkdir -p /dev/shm/va-test && TMPDIR=/dev/shm/va-test PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -t .`

## Next
1. OWNER: merge items-1c (with 1d). Then `va backup`, `va migrate --dry-run`, `va migrate`, `va verify` (schema 4).
2. OWNER before the first cloud run: `cd node/privatemode && npm ci`. Agent re-reads the Privatemode Trust page, DPA and prices first (ADR 0006 Q10). Only then `cloud = true` in items.toml, then `va items --pending --limit 3`. Default stays `cloud = false`.
3. OWNER decides: the optional mutation run for 1a-1c (safety mutants in the plan, 1d).
4. OWNER confirms the 1c agent choices (LOG 2026-12-02): maxRetries 0; exit 7 setup and no-node falls back local; helper returns attestation and finish_reason, "length" = bad answer; reasoning none..max unchecked; key check runs with 0 Records; empty text = done; verify() error = offline only for network errors; lock file made with `--package-lock-only`.
5. OWNER decides 3 open points from 1b: the test_verify_cli allow-list for urllib in items.py; no quality gate in `va items`; the plan says nothing about the extra drops (todo from a question, duplicate Item).
6. Try a default `transcribe` run on one Record with a Correction and one without; then choose: M3 slices 3-5 (parked) or the remote ceiling test (deferred, ADR 0005).

## Decisions
- Privatemode GLM-5.3-Flash, reasoning `none`, Name list; fallback qwen3:14b. ASR search closed, Whisper large-v3 stays (LOG 2026-12-02).
- Backup, language, Correction and WER decisions: docs/LOG.md, ADR 0003-0005.

## Open gaps
- Removal slice: align AGENTS.md "Keep original audio authoritative" with ADR 0002.
- `restore-test` logs nothing. Windows lock and paths untested. The entry records no ctranslate2 version.
- OWNER: update the Bitwarden note (RECOVERY.md is 7 210 bytes; the note has the 7 185-byte copy).
- OWNER: confirm the agent choices in LOG 2026-11-21 (M3 slice 2) and the 2FA code, `--again` and empty-text choices (s2d, s2e). `sample` not yet run on the real archive: `va sample --dry-run` first.
- Speakers merge: local diarization test (ADR 0004). M3 slices 3-5 parked since 2026-11-21.
