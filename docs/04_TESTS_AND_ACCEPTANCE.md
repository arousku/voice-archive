# 04 — Tests and acceptance (no real personal audio in the repository)

## M0 synthetic fixture tests (automatable)

1. `import` source file twice → one verified original, one stable content record, repeat import tracked or idempotently ignored according to documented policy.
2. Two different file contents named `memo.wav` from different directories → different originals; no overwrite.
3. Same bytes named `a.wav` and `b.wav` → content deduplicated but provenance not lost.
4. Unicode names including `ä`, `ö`, spaces, and other scripts → no corruption/path traversal.
5. Zero-byte and unsupported files → reported and skipped without pretending success.
6. Forced interrupted copy or disk-full error → never leave a trusted finalized, hash-mismatching original; retry succeeds.
7. A malformed sidecar or partially written JSON → rejected/recovered, not silently trusted.
8. Source folder remains byte-for-byte unchanged; no device deletion command exists.
9. Missing/untrusted recorder date → `recorded_at_status=unknown`; never substituted by import time in displayed facts.
10. `verify` detects intentional corruption and missing original; importer detects changes to source bytes.
11. Test run with outbound network unavailable and outside repo archive root; no personal files or secrets enter git.
12. Both Windows and POSIX path conventions tested as far as CI permits; document observed platform-specific limits.

## M1 backup

- Encrypt a throwaway repository, snapshot a sample, restore into a fresh distinct folder, hash-compare; simulate missing credentials, expired token, server unavailable, interrupted run and remote snapshot history.
- Restore-tested pCloud destination is a hard gate to processing sensitive material. A successful `restic backup` alone is not an adequate restore test.
- Verify snapshot includes **both** original audio and record metadata, but never secrets or temporary dumps.

## M2 transcribe test corpus

| Synthetic phrase / test | Expected behavior |
|---|---|
| `Muista viedä muovit kierrätykseen.` | Action-like; no invented due date |
| `Torstaina päiväkodin vanhempainilta kuudelta.` | Calendar candidate, 06 vs 18 ambiguity unless spoken context resolves it |
| `Pitäis joskus soittaa mummolle.` | Possible intention, not automatically a definite task |
| `Ei vaan se palaveri onkin perjantaina.` | Corrective note potentially referring to earlier clip; never silently overwrite earlier facts |
| `Pitää fiksata se deploy ennen maanantaita.` | Mixed-language Finnish + English; relative time recorded as uncertain if clock unknown |
| `Valitsin lykätä sitä projektia, perheillat on tärkeämpiä.` | Personal decision with reason, **not** an AI personality verdict |
| `Kuu seuraa meidän autoa!` (performed by adult test voice) | If treated as family quote, **unverified** unless source audio personally checked |
| Pocket rustle / silence | No fabricated transcript or tasks, recording remains discoverable |

Use synthesized audio or consenting adult test speech only. **Do not embed real family/child audio in fixtures.** Meaningful Finnish ASR benchmarking should be done privately with user-controlled samples only, with a scoring notebook/tool that doesn't echo content to agent terminals.

## M3/M4 user acceptance

- Every real clip visible in Day even if transcription is absent/fails. One action to play the original clip from any search result.
- Search finds known clips, with tests for Finnish inflected name variants where feasible; show honest limits.
- Correcting a transcript doesn't rewrite raw ASR; correction survives index rebuild and migration.
- One clip can produce multiple independent candidates. A rejected candidate stays rejected after reprocessing unless explicitly reconsidered.
- Candidate clearly distinguishes candidate / reviewed / handed off / successfully scheduled, not a falsely definitive 'reminder created'.
- Late import alerts show that an old deadline may have passed; no retrospective successful notification claims.
- No cloud text/audio transfer without exact explicit approval. Restore one file by reading only recovery docs, not relying on developer memory.

## Pilot measures (not success theatre)

- Import delay distribution; number of urgent deadlines already elapsed at import.
- Time spent reviewing incoming recordings; percentage of corrections.
- Known-memory retrieval and playback speed; voluntary app opens.
- False and missed task/calendar candidates in a small user-labelled sample.
- Backup/restore completion and recovery-key location.
- If the work creates more maintenance than insight, simplify; do not inflate scope to justify sunk cost.
