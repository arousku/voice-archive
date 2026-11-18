# M2 end review (D-07)

Date: 2026-11-17. Fresh session, Opus 5.5, high effort. Scope: `prompts/M2_END_REVIEW.md` Part 1 (main at HEAD `bb2bc64`) and Part 2 (merge `e72eb63`: s2j, s2k, s2m, s2l). Compared with ADR 0004 (all amendments), docs/02 M2, docs/04, docs/ASR.md, GLOSSARY.md and AGENTS.md. No code changed in this review.

## Tests

- `PYTHONPATH=src python3 -m unittest discover -s tests -t .` as written: **297 tests, 296 errors** ("archive root is inside a git repository (/tmp)"). Cause: an empty folder `/tmp/.git` (dated 2026-11-15) on this PC. LOG 2026-11-17 (s2m) saw the same.
- Same command with `TMPDIR=/var/tmp/va-review`: **297 tests OK in 98 s, 0 skipped**. The 8 real-ASR tests (model `large-v3-turbo` in the State root, espeak-ng) and the 5 real-restic tests ran.

## Method

Demos ran on fabricated audio (byte strings, espeak-ng) in scratch Archives under `/var/tmp/va-review`, with `VOICE_ARCHIVE_ROOT` unset and `VOICE_ARCHIVE_STATE` on the session scratchpad. Demo scripts `d1`–`d9` were in the session scratchpad (`demos/`); they are not kept in the repository. The offline demos ran in a network namespace (`unshare -rn`), so no packet could leave. The real Archive and the real State root were not read; only the real-ASR tests loaded the model. Some read-only commands at the start (git, cat, grep, ls on the repository and on site-packages) ran without the env prefix. Every command that ran project code had it.
Safety rule definition used for mutants: data loss, false OK, or transcript text leak (ADR 0004 counts "transcribe prints text" as a safety mutant).

## Findings (most severe first)

Status (2026-11-17, branch m2-6-review-fixes): F1, F4, F6 fixed in s2n. F2, F5 and the `correct` lock gap fixed in s2o. F3, F7, F8 fixed in s2p. F9 fixed in s2q. All findings closed.

### F1 — high, false OK in permanent entries: language codes are not checked
`_checked` accepts any lowercase letters for `language` and `languages`. Its own rule says "a typo must not fall back to a default silently".
- `languages = ["fi", "cz"]` (`cz` instead of `cs`): `_DetectionProxy` keeps only `fi`, so every clip is forced to Finnish. This silently brings back the s2j bug (Czech written as Finnish-looking text). The owner's next step is to write exactly this key.
- `languages = ["fin", "ces"]`: no code matches, `kept` is empty, and the proxy falls back to all languages. Detection is unlimited, but the entry `settings.languages` says it was limited.
- `language = "fin"`: faster-whisper's `Tokenizer` raises `ValueError` inside the CUDA warm-up. The code reports "warning: CUDA not usable (ValueError: 'fin' is not a valid language code …)", loads on CPU, then marks every Record `failed`.
Demo: `d3_lang_typo.py` (config accepted; proxy picks `sk` with the limit `fin,ces`, `fi` with `fi,cz`), `d4_lang_typo_run.py` (CUDA warning, then both Records `failed`).
Fix proposal: check every code against `faster_whisper.tokenizer._LANGUAGE_CODES` (or `WhisperModel.supported_languages`) in the backend constructor, after the import, so the core install stays dependency-free. Check before the CUDA warm-up, so a config error is never shown as a CUDA problem. In the proxy, an empty `kept` list is an error, not a fallback. Check `benchmark --language` lists the same way.
Trade-off: a code list tied to the faster-whisper version; a new Whisper language needs a new pin anyway.

### F2 — medium, leak and lost edit: the editor temp file outlives `correct`
`edit_in_editor` deletes the file in `finally`. Two exit paths miss it:
- (a) SIGHUP (the owner closes the terminal while the editor is open) ends Python without `finally`. The mode-600 file with the full current text stays in `<State root>/tmp/`.
- (b) An editor that hands off and exits 0 at once (`code` without `--wait`, a common VS Code setup on WSL; `gedit` when it is already open). `correct` reads the unchanged file, prints "text not changed; nothing added", and deletes the file. The editor then saves the owner's text to a new file with the default mode (644). The owner's edit is lost, and the text stays on disk.
Nothing sweeps `<State root>/tmp/` later. Editors that keep backups (Emacs `file~`) leave copies there too. `tmp/` is made with mode 700 only when it is new; an existing folder is not tightened (`benchmark` does `chmod`).
Demo: `d5_editor.py` → (a) `left: correct-…, 0o600, text inside`; (b) "nothing added", `left: correct-…, 0o644`.
Fix proposal: at the start of `correct`, warn about and offer to delete old `correct-*.txt` files; `chmod 700` the folder like `report_folder`; when the text is unchanged and the editor returned in under about 2 s, say "did the editor wait? use `code --wait`"; document `EDITOR="code --wait"` in ASR.md. Optionally catch SIGHUP and SIGTERM during the editor call.
Trade-off: the sweep needs a prompt or a flag; a silent delete could remove a file the owner still has open.

### F3 — low, offline: the model pre-check covers `model.bin` only
faster-whisper 1.2.1 loads `tokenizer.json` from the model folder. When it is missing, it calls `tokenizers.Tokenizer.from_pretrained("openai/whisper-tiny")`, a Hub download. `local_files_only=True` does not cover this call. Only `HF_HUB_OFFLINE=1` stops it.
Demo (network namespace): without the variable, the call tried `https://huggingface.co/openai/whisper-tiny/…` 6 times (23 s). With `_import_whisper_model()` first, it failed at once with `LocalEntryNotFoundError`, also when `huggingface_hub` was imported before the variable was set (`d9_offline_order.py`). So the guard holds with the pinned versions; it is the only guard for this path.
Fix proposal: require `tokenizer.json` and `preprocessor_config.json` next to `model.bin` (in the backend and in `benchmark.check_models`), with the `hf download` hint. The owner's folders very likely have both files: the real tests and the owner's `large-v3` runs need the 128-mel config. A second reason for the check: with `HF_HUB_OFFLINE=1`, a cached `openai/whisper-tiny` tokenizer in the HF cache would load without a message, and the run would use a tokenizer that is not the model's own.
Trade-off: none worth naming.

### F4 — low, audit trail: a Record id is a glob pattern
`find_record_path` passes the id to `glob`. `transcribe --again 'rec-*'` transcribes the first Record and logs `"record": "rec-*"` in `changes.jsonl`. `correct 'rec-?*'` and `path '*'` act on the first Record. Bash passes an unquoted `rec-*` as is when no file in the current folder matches.
Demo: `d2_glob_id.py`.
Fix proposal: validate ids with `records.ID_RE` in the CLI (all commands that take ids) and in `find_record_path`. Also refuse `--limit` below 1 (`--limit -1` now means "all but the last").

### F5 — low, false OK: `show` gives no note for a Transcription that arrives during an edit
`newer_transcriptions` counts Transcriptions created after the newest Correction. `correct` reads the version without the lock, so `transcribe --again` can add T2 while the editor is open. The Correction is then based on T1, is newer than T2, and `show` prints no note. Only the versions line ("Correction on tr-…") shows it.
Demo: `d7_newer_note.py`.
Fix proposal: count Transcriptions that are not the chain's root and were created after the root Transcription (not after the Correction). Or, in `add_correction`, print a note when the newest Transcription is not the one the chain is based on.

### F6 — low: a damaged Sidecar gives a traceback in `migrate` and `path`
`load_record` raises `RecordError`, which `cli.main` does not catch (it catches `ArchiveError`). `migrate` (also `--dry-run`) and `path` end in a Python traceback. Nothing is written, so it is safe, but it is not the "error: …" form.
Demo: `d6_damaged.py`.
Fix proposal: catch `RecordError` in `main` like `ArchiveError`, or turn it into `ArchiveError` in `migrate._plan` and `cmd_path`.

### F7 — low, tests: three fakes and one real test claim more than they prove
- `test_detection_limited_to_fi_and_cs_picks_the_right_one_for_clips_of_known_language` (real engine) does not show that the limit changes a decision: espeak `fi` and `cs` clips are likely detected right without it. It proves the proxy is called and parses tokens. Add a real case where the limit must win, for example the `fi` clip with `languages = ("cs", "sk")` → `used` is `cs` or `sk`, never `fi`.
- `window_model` makes one detection at window 0 for `auto` + `multilingual`. faster-whisper 1.2.1 makes two: one in `transcribe()` before decoding, one per window in `generate_segments` (including the first). The real report then has an extra line "window from `-`" for each `auto+multi` run. Cosmetic, but the fake encodes a wrong belief.
- `test_entry_stores_the_language_the_engine_reports_not_the_setting` uses setting `fi` with engine `cs`. faster-whisper 1.2.1 cannot do that: with a fixed language, `info.language` is that language. Harmless; the auto case in `test_cli_entry_stores_the_engine_language` is the real one.
- `test_import_sets_hf_offline` checks that the variable is set after the call, not before the import. F3's demo shows the order does not matter with the pinned versions, so this is a note only.

### F8 — low, mutation record (question 6)
`scripts/mutation_check.py` has 127 mutants. Every pattern occurs exactly once at HEAD, so no mutant went stale after s2j–s2m. `benchmark.py` has no mutant: the s2g hand mutants (folder chmod, O_EXCL, model pre-check, hash check, text in notice, partial report) are in LOG only, so the next milestone run does not repeat them.
New rules that need mutants (permanent entries would state a false setting, or text could leak):
- the proxy limit acts (`kept` is used) and, after F1, an empty limit is an error;
- the entry `language` comes from the engine (`last_language`), not from `settings.language`;
- `settings` records `languages` and `condition_on_previous_text: false` when they are set;
- the s2g benchmark privacy rules above (move them into the script).
No mutants needed: benchmark setup lists, the per-window trace and its `start` times, the report header lines, `--multilingual/--no-multilingual` parsing, `_window_line` formatting. They change no Record and print no text.

### F9 — low, documentation drift (question 7)
- ADR 0004 has no s2m amendment: `condition_on_previous_text` is missing from the `asr.toml` key list, and the rule "stored in `settings` only when false" is only in ASR.md and LOG.
- ASR.md: "With `multilingual` the entry holds … the first detection". With a fixed `language` plus `multilingual`, `info.language` is the fixed code, so the entry can say `fi` for windows decoded as Czech. The owner's target config (`auto`, multilingual off) does not hit it.
- HANDOFF Open gaps: "265 tests pass"; now 297.
- Status note text: "Records changed since (migrate, clock-check or transcribe)". `correct` triggers it too.
- GLOSSARY `_Avoid_` words in new output: the benchmark report prints "Source file" (Original); `transcribe` prints "result dropped" (Transcription); `correct --help` and ASR.md say "raw ASR text".
- RECOVERY.md: the backup line names `transcribe` and `correct`; `tests/test_docs_size.py` passes (7 210 bytes). No drift.

## Known open gaps (HANDOFF)

- **`correct` does not wait for the lock — confirmed, and worse than HANDOFF says. Medium, data loss.** This is the only data-loss path in the archive code (question 1); F2 (b) loses an edit through the editor. With `$EDITOR`, the edited text is read, the temp file is deleted in `finally`, and only then `add_correction` takes the lock. If `backup` or `import` holds it, the command prints "another process holds the archive write lock" (exit 2) and the owner's text is gone with no copy. Demo `d1_correct_lock.py`: exit 2, `corrections: []`, `temp files left: []`. F2 (b) loses an edit the same way. Fix proposal: wait for the lock like `transcribe` (short wait, then fail); on any failure after the editor, write the text to a new mode-600 file and print its path.
- **`correct` cannot correct to empty text — confirmed.** An empty file adds nothing (`test_empty_and_unchanged_add_nothing`). Owner decision still open.
- **`--again` failing on a `done` Record writes nothing — confirmed.** Stdout shows `failed` and exit 1; neither the Record nor `changes.jsonl` records the attempt (`transcribe.py:190`). Owner decision still open.
- **The 30-minute lock wait drops the result — confirmed.** After `LOCK_WAIT_SECONDS` the Record stays as it was and the line says "result dropped". A first `backup` of many new clips to pCloud can take longer than 30 minutes; CPU ASR of a 30-minute clip takes about an hour.
- **MP3 through faster-whisper — propose to close for the code, keep open for tests.** LOG records owner benchmarks on real Kodak clips (2026-11-04, 2026-11-16, 2026-11-17; MP3 per the M0 entry of 2026-11-03, the LOG does not name the format later) through `FasterWhisperBackend.transcribe`, the same decode path as `transcribe`. The automated tests still use WAV only.
- **The entry records the faster-whisper version, not ctranslate2 — confirmed.** `ctranslate2` (4.8.5 here), `tokenizers` and `huggingface_hub` are not pinned in `pyproject.toml` (faster-whisper allows `ctranslate2>=4,<5`). A new PC can decode with another ctranslate2, and the entry cannot show it. AGENTS.md asks to pin dependencies.
- **Entry `language` (already decided) — checked.** `d8_language_field.py`: one Record with an old entry (no `language`) and a new one (with it). `validate_record` passes; `show` and `show --all` exit 0 (`show` does not print `language`); `migrate --dry-run` and `migrate` move 0 Records; the Record is byte-identical afterwards.
- **LOG 2026-11-16 note "after `backup ok` the status line always says 0 Records imported since" — correct by construction.** The log time is taken before restic starts, inside the lock, so no import can fall between. The line is true but tells little; "Snapshot covers N Records" would say more.

## Checked, no finding

- Question 1: `--pending` never touches a `done` Record (selection and a second check under the lock). `--again` appends; older Transcriptions and all Corrections stay (mutants tr-again-replaces, tr-replaces-correction). `--retry-failed` only adds `failed` Records. A failure on a Record with a Transcription keeps it `done`. ASR runs without the lock; the write takes it, reads the Record again and writes atomically (temp file, fsync, rename, folder fsync). `migrate` 2→3: the dry run writes nothing, every Record is planned and validated before the first write, and a schema-2 Record with transcription data stops the run.
- Question 2: the hash and size check runs before ASR, and the entry stores the hash it checked. `failed` needs `transcription_error`; `pending` with a Transcription is invalid. `show` notes newer Transcriptions after a Correction (except F5). Without a good backup `transcribe` prints NOT REMOTELY PROTECTED; after a run the status line adds "Records changed since … run backup" (changes.jsonl is newer than the backup).
- Question 3: stdout, stderr and notices carry ids, counts, timings and exception text only. `changes.jsonl` holds ids, model, segment count and a character count. `benchmark` writes the report with O_EXCL and mode 600 in a folder it chmods to 700, never overwrites it, and its stdout has no text. `path` prints the path only. Exceptions from the engine and from Record checks carry no transcript text.
- Question 4: the model loads from a local folder with `local_files_only=True`; `HF_HUB_OFFLINE=1` is set before the import; no code in `src/` passes a hub name, calls `snapshot_download` or `from_pretrained` (F3 is inside faster-whisper). `scripts/asr_spike.py` takes the model folder from argv with `local_files_only=True`; it does not set `HF_HUB_OFFLINE` and prints the text (spike tool, not part of the CLI). The proxy only forwards attributes and filters a list.
- Question 5: test data disagree with the code (hand-written SHA-256 vectors, `sha256sum` for `model.bin`, a marker word that must not reach output). No test is skipped with the tools present. Fakes are discussed in F7.
- docs/02 M2 rules: no API calls; CPU fallback with one warning; no path writes to an Original; unknown `avg_logprob` stays `null`.

## Could not check

- Real CUDA failure modes (the CPU fallback is tested with a fake only) and Windows (`msvcrt` lock, paths).
- Detection accuracy on real fi/cs clips, and MP3 decode in an automated test (espeak gives WAV only).
- The owner's real `$EDITOR` and terminal behaviour (F2 used stand-in editors).
- A real `backup` that holds the lock past 30 minutes.
- Other versions of the unpinned `ctranslate2`, `tokenizers` and `huggingface_hub`.
- docs/04 "M2 transcribe test corpus": only the silence row applies to M2 (real test: `done`, empty text). The other rows are about extraction (M3 and later).

## Owner actions

- Remove the empty folder `/tmp/.git` (`rmdir /tmp/.git`; it fails if the folder is not empty), or set `TMPDIR` outside `/tmp`. Until then the test command fails, and `restore-test` fails closed too: `restore_test.py:110` runs `check_location` on the temp folder.
- Before `transcribe --pending`: fix or accept F1 first, because `asr.toml` gets `languages` next and every entry is permanent.
