# HANDOFF (max 40 lines; history goes to docs/LOG.md)

Milestone: M2 Local Finnish transcription (owner-approved 2026-11-04). M1 closed (ADR 0003).
Branch: main (M0-M1 were on ccr-151f37d3-rpa3fl). Commit per slice. Push only on owner approval.

## Slices
- M1 closed 2026-11-04 (s1a-s1j, F1-F7 fixed, F8 accepted). History: docs/LOG.md, docs/M1_END_REVIEW.md.
- M2 started 2026-11-04. s2a done (ADR 0004, docs/02, GLOSSARY).
- s2b done: `[asr]` extra (faster-whisper 1.2.1, av 18.1.0, cuBLAS/cuDNN wheels with ctypes preload). Spike on espeak clip: CUDA fp16 and CPU int8 both exact; CPU about 2x real time. Model large-v3-turbo in State root.
- s2c done: Record schema 3 + `migrate` (1->2->3; 2->3 drops processing.preservation, logs `removed`). clock-check refuses old-schema Records. Owner migrated the real archive 2026-11-04.
- s2d done: asr.py (Backend, DummyBackend), transcribe.py, `transcribe` CLI. The CLI has no backend until s2f and never falls back to the dummy (entries are permanent).
- s2e done: correct.py, `correct`, `show`; RECOVERY.md backup line names transcribe and correct (7 210 bytes). OWNER: update the Bitwarden note.
- s2f done: asr_faster_whisper.py (asr.toml, local folder + local_files_only, HF_HUB_OFFLINE, CUDA warm-up then CPU int8 fallback), `transcribe --device`. 3 fw-* mutants killed. s2f-delegation: .claude/agents/slice-worker.md + AGENTS.md Delegation.
- s2g done: benchmark.py, `benchmark <id>... [--models] [--vad] [--device]` (default large-v3,large-v3-turbo and on,off). Private report <State root>/benchmarks/*.md (600 in 700). OWNER before the gate: `hf download Systran/faster-whisper-large-v3 --local-dir ~/.local/state/voice-archive/models/large-v3`.
- s2h done (docs/ASR.md). s2i done: `path <id>...` prints the Original path. M2 mutation run done: 127 mutants, only store-skip-fsync survives (docs/LOG.md).
- s2j, s2k done (branch m2-5-mixed-language, not merged): language auto/multilingual/limit, benchmark language lists + per-window trace. 2026-11-16 grilling: ADR 0004 amendment 2026-11-16. Owner benchmarked a 30-min walk clip 2026-11-17: VAD on gives the better text; both runs repeat sentences. s2m done (flag `benchmark --no-condition-on-previous-text`, asr.toml key). Next: (1) owner reruns it with the flag (VAD on) and compares duplicates; decides asr.toml; (2) s2l on this branch: store the language used in new entries + ASR.md raw-probability line + add s2l to Part 2 of prompts/M2_END_REVIEW.md (file is on main only) (Sonnet 5.5 medium); (3) M2 end review (fresh session, Opus 5.5 high); (4) merge, owner sets asr.toml, then `transcribe --pending` (76 new Records wait). Ideas: pause-chunking (M3+), Canary, diarization.

## Decisions (owner-confirmed, copy literally)
- M0/M0.6: docs/LOG.md, GLOSSARY.md, docs/adr/0001. 2026-11-03 M1 grilling: docs/adr/0002, 0003, docs/02 M1 section.
- 2026-11-16 M2 language grilling: docs/adr/0004 amendment 2026-11-16 (Q1-Q9).
  - restic + rclone from apt; remote rclone:pcloud:voice-archive-restic (EU, paid Basic).
  - Snapshot = Archive root without .staging/ and .lock. No forget/prune in M1.
  - backup is manual, takes the lock, stops if import runs; failure = NOT REMOTELY PROTECTED, exit != 0.
  - Log only after exit 0, with snapshot id from --json; restic exit 3 (incomplete) = failure.
  - Status from ~/.local/state/voice-archive/backup.jsonl; lost log = "No backup known".
  - Recovery kit in owner's Bitwarden (+ optional paper); never in pCloud.
  - processing.preservation stays unused; remove at next schema change.
  - s1c: password file not mode 600 (group/other bits) = hard stop. Owner confirmed 2026-11-03: keep the hard stop.

## Open gaps
- restic 0.16.4, rclone v1.60.1. Snapshot paths are absolute; restore with `<id>:<root path>`. Excludes must be absolute. Exit 3 = incomplete. Details: docs/LOG.md.
- Removal slice must align AGENTS.md "Keep original audio authoritative" with ADR 0002.
- 265 tests pass (0 skipped with restic, model and espeak-ng present). MP3 through faster-whisper is first exercised at the owner's benchmark gate (espeak gives WAV only). The entry records the faster-whisper version, not ctranslate2. M1 close mutation run (after s1j): 115 mutants, 0 unexpected survivors (only store-skip-fsync; real-restic tests skipped).
- restore-test logs nothing; no record of the last good restore-test. `restic check` does not read all data; the full restore does.
- `backup` shows no live progress. Ctrl-C can leave a stale restic lock (RECOVERY.md covers `restic unlock`).
- Kit: RECOVERY.md goes in a Bitwarden note. The limit is 10 000 characters of the ENCRYPTED value (about 7 400 bytes of text); tests/test_docs_size.py checks it (7 210 bytes now). Setup, backup and restore-test moved to docs/BACKUP.md. Owner pasted the 7 185-byte version into Bitwarden 2026-11-04.
- Kit: GitHub login listed (private repo). Bitwarden 2FA recovery code outside Bitwarden is advice in RECOVERY.md, not a decision: owner to confirm.
- Windows lock (msvcrt) and Windows paths untested.
- ADR 0004 gap, agent's choice in s2d: `--again` failing on a `done` Record writes nothing (state stays done, no transcription_error). Owner to confirm.
- s2e choices (agent): `correct` does not wait for the lock (fails if held); empty text adds nothing, so a Record cannot be corrected to "no text". Owner to confirm.
