# HANDOFF (max 40 lines; history goes to docs/LOG.md)

Milestone: M2 Local Finnish transcription (owner-approved 2026-11-04). M1 closed (ADR 0003).
Branch: m3-labels (docs slice, from m2-7-reading). m2-7-reading (s2r) merged into main 2026-11-21 (d092701, not pushed) after the owner checked page, player, click-to-play, speed and keys in the Windows browser; which audio formats were in that sample is unknown. Commit per slice. Push only on owner approval. Plan: A summary trial script DONE, A2a done, 460 tests pass (gist, guard fixes, `--numbers`, gate code with empty thresholds; LOG 2026-11-22). A2b done, 470 tests pass (gate set: mean no_speech > 0.30, chars/s < 1.0, logprob < -1.0; `--numbers --all`; quote is span; LOG 2026-11-22). Next: OWNER runs `summary_trial.py --numbers --all` and re-runs the 5 clips (en, then `--lang fi`); then B WER, C ADR amendment (types, Stale, en default).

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
- s2j to s2m done and merged into main 2026-11-17: language auto/multilingual/limit, benchmark language lists + per-window trace, `benchmark --no-condition-on-previous-text` (worse on the 30-min clip; default stays true), entry `language`. Owner benchmark of a 30-min walk clip: VAD on is better; 3 places of repeated sentences stay (accepted). M2 end review done 2026-11-17 (docs/M2_END_REVIEW.md). Fixes on branch m2-6-review-fixes: s2n done (F1, F4, F6), s2o done (`correct` waits for the lock and saves a rescue file, F2, F5), s2p done (F3 model files, F7 tests, F8: 25 new mutants, 152 in all; 323 tests pass), s2q done (F9 docs and wording). Next: merge to main on owner approval, then asr.toml and `transcribe --pending`. Then: owner sets asr.toml (large-v3, auto, languages fi+cs, vad_filter true), then `transcribe --pending` (76 new Records wait). Ideas: pause-chunking (M3+), hide repeats in a display view (M3+), Canary, diarization. 2026-11-19: M3/M4 design agreed (ADR 0005, docs/research/labelled-test-plan.md, local-llm-task-lines.md). `transcribe --pending` done 2026-11-19 (108 done, 2395 s), backup ed737841 ok. 2026-11-21 s2r done: `reading <id>...|--all|--sample N|--clean` writes HTML pages (segments click to play, audio copy) to <State root>/reading/; owner first run tests Windows-browser playback from WSL. Owner read 16 clips; grilling Q1-Q16 done; ADR 0005 amendment 2026-11-21, GLOSSARY Label, docs/labelling-guide.md (draft, owner to review). M3 approved for the labelling tools only. M3 slice 1 done (`scripts/va`; owner links it: `ln -s ~/code/voice-archive/scripts/va ~/.local/bin/va`). Slice 2 done 2026-11-21: `voice-archive sample [--seed N] [--dry-run] [--force]` (src/voice_archive/sampling.py, tests/test_sampling.py, 29 tests, 16 of 19 hand mutants killed, the 3 survivors have no effect), NOT yet run on the real archive: owner runs `va sample --dry-run` first. Slices 3-5 on m3-labels (label format, `label` page, scoring tool) are PARKED since the 2026-11-21 grilling (docs/LOG.md). No extraction code. Owner ideas parked: fictional fi+cs test recording for a local vs hosted ASR check.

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
- 354 tests pass (0 skipped with restic, model and espeak-ng present). MP3 through faster-whisper is first exercised at the owner's benchmark gate (espeak gives WAV only). The entry records the faster-whisper version, not ctranslate2. M1 close mutation run (after s1j): 115 mutants, 0 unexpected survivors (only store-skip-fsync; real-restic tests skipped).
- restore-test logs nothing; no record of the last good restore-test. `restic check` does not read all data; the full restore does.
- Windows lock (msvcrt) and Windows paths untested. `backup` shows no live progress. Ctrl-C can leave a stale restic lock (RECOVERY.md covers `restic unlock`).
- Kit: RECOVERY.md goes in a Bitwarden note. The limit is 10 000 characters of the ENCRYPTED value (about 7 400 bytes of text); tests/test_docs_size.py checks it (7 210 bytes now). Setup, backup and restore-test moved to docs/BACKUP.md. Owner pasted the 7 185-byte version into Bitwarden 2026-11-04.
- Kit: GitHub login listed (private repo). Bitwarden 2FA recovery code outside Bitwarden is advice in RECOVERY.md, not a decision: owner to confirm.
- ADR 0004 gap, agent's choice in s2d: `--again` failing on a `done` Record writes nothing (state stays done, no transcription_error). Owner to confirm.
- s2e choices (agent): empty text adds nothing, so a Record cannot be corrected to "no text". Owner to confirm. (s2o: `correct` now waits up to 60 s for the lock, then saves the text to a rescue file.)
- OWNER to confirm before the first `sample` run (agent choices, ADR silent): dev/test split by largest remainder (short 5/10, medium 3/7, long 2/3); 5 no-item candidates = the 2 lowest mean avg_logprob of the 30 (no number = lowest) + 3 seeded; a clip that would break the 2 h cap is skipped, a group that cannot be filled stops the run; length from Record, else PyAV header (MP3 unverified), else speech end; sample.jsonl keys id, group, length_group, no_item_candidate, seed.
