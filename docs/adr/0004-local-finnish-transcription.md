# Local Finnish transcription (M2)

M2 adds local ASR with `faster-whisper` only. No cloud call, no model download by code. The owner approved the design on 2026-11-04 after a 26-question grilling. Every result is a machine caption. M2 has no Verified transcript and no child-quote flag; the confirm step belongs to the removal slice (ADR 0002).

## Decisions

- **Engine and install.** `faster-whisper` is the only engine. The benchmark compares `large-v3` and `large-v3-turbo`. A Finnish fine-tune is tried only if the benchmark shows bad Finnish errors. ASR packages are an optional extra (`pip install -e .[asr]`) with pinned versions. The core install stays dependency-free.
- **Model files.** They live in `<State root>/models/` (about 3 GB). They are not irreplaceable and are not in the backup. Code loads them with `local_files_only=True`. The owner downloads the model by hand with the command in `docs/ASR.md`.
- **Defaults.** Language is fixed `fi`. `device=auto` tries CUDA (float16), then CPU (int8) with one warning line. VAD is on. `<State root>/asr.toml` holds the defaults (`model`, `model_dir`, `device`, `compute_type`, `language`, `languages`, `multilingual`, `beam_size`, `vad_filter`, `condition_on_previous_text`), read with `tomllib`. Command flags override the file.
- **Storage.** Each Transcription is an entry in the Record's `transcriptions[]`, in the same Sidecar. Fields: `id`, `created_at`, `engine`, `engine_version`, `model`, `model_sha256`, `device`, `compute_type`, `settings`, `audio_sha256`, `elapsed_seconds`, `text`, `segments[]` (`start`, `end`, `text`, `avg_logprob`, `no_speech_prob`). There is no `confidence` field.
- **Corrections.** `corrections[]` entries hold the full text: `id`, `created_at`, `based_on` (a Transcription or an earlier Correction), `text`, `note`. Segment timings are not corrected. Current text is the newest Correction, else the newest Transcription. A newer Transcription never replaces a Correction; `show` notes it.
- **State.** `processing.transcription` is `pending`, `done` or `failed`. A failure sets `processing.transcription_error: {at, message, model}` and adds no entry. An interrupted run leaves the Record `pending`. Silence gives an entry with `text: ""` and `segments: []`, status `done`.
- **Commands.**
  - `transcribe --pending [--retry-failed] [--limit N]` never touches a `done` Record.
  - `transcribe --again <id>...|--all [--model X]` adds a new entry and never removes an older one.
  - `correct <id>` opens `$EDITOR` on a mode-600 file in `<State root>/tmp/`, deleted afterwards. An empty or unchanged file adds nothing. `--from-file <path>` is for scripts and tests.
  - `show <id> [--all]` prints the current text and a one-line list of versions. It changes nothing.
  - `benchmark <id>... --models ... [--vad on,off]` writes a mode-600 Markdown report in the State root and nothing to Records.
- **Safety.**
  - `transcribe` hashes the Original first. A mismatch skips the Record with an error and leaves it `pending`. The entry stores the hash it checked.
  - It takes the archive lock only for each Record write: transcribe without the lock, take the lock, read the Record again, append, write atomically, release. `import` and `backup` can run between Records.
  - With no good backup, it prints **NOT REMOTELY PROTECTED** and continues. After the run it prints "Records changed since… run backup".
  - It prints counts and timings only, never transcript text. Only `show` prints text. A coding agent never runs `transcribe`, `show` or `benchmark` on the real archive.
- **Schema 3.** New fields and states need schema 3 and an explicit `migrate` step from 2. Schema 3 also drops the unused `processing.preservation`.
- **Timeline.** It gets no transcript files. Text views wait for M3.
- **Tests.** The dummy backend covers the logic. A few real-backend tests use `espeak-ng` speech (apt, owner-approved), generated at test time and skipped when no model is installed. They check the pipeline, not accuracy. The owner's private benchmark checks accuracy.

## Consequences

- Transcripts are permanent and belong to the Record (ADR 0002), so Sidecars grow by hundreds of KB per hour of audio.
- The M2 gate is the owner's private benchmark on real Kodak clips. No transcript text goes into coding-agent logs.
- Eight safety mutants must fail a test: re-run replaces a Transcription; a Transcription replaces a Correction; a failure sets `done`; `transcribe` prints text; a hash mismatch is ignored; an unchanged editor file adds a Correction; a write outside the lock or without a re-read; `local_files_only` dropped.

## Amendment 2026-11-04 (s2j): language

The owner found that with `language = "fi"` forced, `large-v3` writes Czech speech as Finnish-looking text. The decision "Language is fixed `fi`" now reads:
- The default stays `fi`.
- `language` may be another code (`cs`) or `auto`. With `auto`, Whisper detects the language from the first 30 seconds of the clip.
- `multilingual = true` makes the engine detect the language again at the start of every decoding window (up to 30 seconds), for mixed-language clips. One window gets one language. (First wording said "every segment"; the faster-whisper 1.2.1 source shows it is per window.)
- Both settings come from `asr.toml` or the flags `--language` and `--multilingual` on `transcribe` and `benchmark`. New Transcription entries record both in `settings`. Older entries have no `multilingual` key; that means off.
- No schema change. `benchmark` shows the language the engine reports for each run.
- Not decided: whether the engine's detected language is stored in the entry. Wrong detection on short or noisy clips is possible.

### Amendment 2026-11-04 (s2k): limit and trace

- `languages = ["fi", "cs"]` (or `--languages fi,cs`) limits detection to those codes. It acts only when the language is detected (`auto` or `multilingual`). With a fixed `language` it does nothing. Entries record it in `settings` when set.
- The limit works through a small proxy in place of `WhisperModel.model` (the ctranslate2 object is read-only). The proxy passes every call on and changes only `detect_language`. A new faster-whisper version may break it; the real-engine test checks it.
- `benchmark` takes lists: `--language fi,auto` and `--multilingual on,off` give one report for all combinations. Each run shows its language decisions per window (language used, three most likely, start of the window). The trace is in the benchmark report only, not in Records.
- `transcribe --multilingual/--no-multilingual` can now switch the `asr.toml` value off.


### Amendment 2026-11-16: language policy (owner grilling)

The owner ran `benchmark --language auto --languages fi,cs` on newly imported Kodak clips. Pure Czech clips were good; Finnish was mostly good (weak clips had bad audio or mixed languages, not wrong detection); mixed fi/cs clips broke.
- Owner's `asr.toml` target: `model = "large-v3"`, `language = "auto"`, `languages = ["fi", "cs"]`, `multilingual = false`. The code defaults do not change. `vad_filter` is open until a test on 30-minute dog-walk clips (wind, steps, long pauses). A `--vad` flag on `transcribe` comes only if that test needs it.
- Mixed fi/cs clips are a known M2 limit, like multi-speaker clips. Pause-chunking with per-piece detection moves to M3 or later.
- New Transcription entries store the language the engine used (`language`). No schema change: validation checks required fields only. Old entries have no `language`. This closes "Not decided" in the s2j amendment.
- `multilingual` stays as an option, default off. It did not help on the owner's mixed clips.
- With a limit, the report shows Whisper's raw probability of the chosen language (not rescaled). `cs (0.30)` can mean Whisper put `sk` or `pl` first. ASR.md must say so.
- No `transcribe --pending` on the real archive before the M2 review and the merge of this branch.

### Amendment 2026-11-17 (s2m): condition_on_previous_text

- `asr.toml` has one more key, `condition_on_previous_text` (default `true`, the engine default). The engine always gets the value.
- A new Transcription entry stores `condition_on_previous_text: false` in `settings` only when it is false. No key means true. No schema change.
- `benchmark --no-condition-on-previous-text` runs the test. On the owner's 30-minute clip false was worse, so the default stays true.

### Amendment 2026-11-28: Name list and hotwords (names slice, part 1)

The ASR wrote a wife's name and an app name as common Finnish words. The owner grilling on proper nouns (docs/LOG.md 2026-11-28, Q1-Q9) and the names slice grilling decided this. Decisions copied from the LOG:
- (proper-noun grilling Q3) It lives in the Archive root, so Snapshots back it up; check first that import, verify and restore-test accept the extra file.
- (proper-noun grilling Q6) No automatic re-run; the list and its use go into the Transcription settings; a re-run is the owner's choice per Record.
- (proper-noun grilling Q7) Same privacy class as recordings: local model only; never to a remote service, the repo, tests, LOG or memory.
- Result of the Q3 check: `import`, `verify`, `backup` and `restore-test` accept the file without a code change (tests/test_name_list.py, tests/test_restic_real.py).

Names slice decisions (owner-confirmed; names-slice grilling, LOG 2026-11-28 "Names slice part 1"):
- **File.** `<Archive root>/name-list.txt`, UTF-8, one entry per line: `word: note`. Lines that start with `#` and blank lines are skipped. A word is one token (letters and digits, inner hyphens or apostrophes); the note is required. A bad line stops the run with its line number and reason, never its text. A file over 64 KB stops before the read. A file that group or other users can read gives a warning (`chmod 600`), not a stop.
- **Hotwords.** The words only, in file order, each once, joined by `, `. The notes are for the later LLM step. faster-whisper 1.2.1 puts `hotwords` in the prompt slot of every window, where the earlier text goes (`get_prompt`), and cuts it at 223 tokens without a message. The backend counts the tokens with the model's own tokenizer after the load. Each run prints `name list: N words, T of 223 tokens (sha …)`; at 180 tokens or more it also prints a warning; over 223 the run stops before any clip.
- **On or off.** `asr.toml` key `name_list`, code default `false`; `transcribe --name-list/--no-name-list`. With the list on and no file, the run stops before the model load. The owner switches it on only after the benchmark shows a gain.
- **Settings.** A Transcription made with the list on stores `hotwords` (the exact string) and `name_list_sha256` (of the file) in `settings`. No key means the list was off. No schema change.
- **Benchmark.** `--name-list on,off` makes a `+names` setup (like `+multi`); a model loads once. If the file exists, every run with a Correction gets `names k/n`: of the n Name list words in the Correction, the run has k (a normalised word that starts with a list word, case ignored; the longest list word wins; per word, the smaller count). Slice R3 (owner decision R3, LOG 2026-11-28) adds `+x`, so the line reads `names k/n +x`: x counts the list words that the run has more often than the Correction (same match rule; per list word, max(0, run count - Correction count)). The totals line sums all three over the WER clips.
- **Privacy of output.** Stdout, the report header and error messages show counts and a hash prefix, never a word of the list. The report still holds run text, which can hold names; it stays mode 600.
- **restore-test** reports the Name list as unchanged, changed, added or missing since the Snapshot, by bytes. No state fails the restore-test; missing is a warning.
- **Test set.** The 9 corrected clips; 4 hold 10 Name list occurrences, 5 hold none. The 5 clips with no names show names that Whisper adds from the prompt slot. The `off` group must give the slice B baseline again (large-v3, VAD on, auto fi/cs: norm 101/363); if not, compare `on` with the `off` group of the same run. More corrected clips with names (WER only) only if the result is unclear.
- Not in part 1: the Name list in the LLM prompt (ADR 0005, tuning clips only), multi-word entries, a per-entry hotwords marker for a list over the cap, and any bulk `transcribe --again`.
