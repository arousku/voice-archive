# ASR: local Finnish transcription

Owner tasks for `transcribe`, `correct`, `show` and `benchmark` (ADR 0004). All work runs on the PC. No command calls the network, and the code never downloads a model.
Every result is a machine caption, not a quote. A coding agent never runs these commands on the real archive.

## Install

```bash
pip install -e '.[asr]'
```

The extra pins `faster-whisper`, `av` and the NVIDIA cuBLAS and cuDNN wheels. The core install stays dependency-free.
The code preloads the CUDA wheels itself. WSL2 gives only `libcuda`.

## Download a model (owner runs these)

Models live in `<State root>/models/<name>/`. The State root is `~/.local/state/voice-archive`. The folder is about 1.5 to 3 GB per model. It is not in the backup.
The download is the only step that uses the network.

```bash
pip install huggingface_hub    # if `hf` is missing
hf download mobiuslabsgmbh/faster-whisper-large-v3-turbo --local-dir ~/.local/state/voice-archive/models/large-v3-turbo
hf download Systran/faster-whisper-large-v3 --local-dir ~/.local/state/voice-archive/models/large-v3
```

`large-v3-turbo` is the default. `large-v3` is needed only for `benchmark`. If a model is missing, the command stops with "no model at … (model.bin missing)" and the `hf download` line.

## Settings: `asr.toml`

Optional file `<State root>/asr.toml`. Missing keys use the defaults below. An unknown key or a wrong type is an error.

```toml
model = "large-v3-turbo"   # folder name under model_dir, not a path
# model_dir = "/abs/path"  # default: <State root>/models
device = "auto"            # auto | cuda | cpu
compute_type = "auto"      # auto: float16 on CUDA, int8 on CPU
language = "fi"            # or "cs", or "auto" (Whisper detects it from the first 30 s)
multilingual = false       # true: detect the language again for every 30 s window
# languages = ["fi", "cs"] # detection may only choose among these (only with auto or multilingual)
beam_size = 5
vad_filter = true
condition_on_previous_text = true  # false: less repetition looping, text less consistent across windows
name_list = false          # true: <Archive root>/name-list.txt as hotwords (see "Name list and hotwords")
```

`--model`, `--device`, `--language`, `--multilingual` and `--languages` on the command override the file. `condition_on_previous_text` has a flag on `benchmark` only (below). `name_list` has `--name-list/--no-name-list` on `transcribe` and `--name-list on,off` on `benchmark`. A new entry stores it in `settings` only when it is `false`; a missing key means `true`, the faster-whisper default.
With `device = "auto"` the code tries CUDA first. If CUDA fails, it prints one warning line and uses the CPU with int8. The CPU runs about 2 times real time, so one hour of audio takes about 2 hours.

## Transcribe

```bash
voice-archive transcribe --archive "$VOICE_ARCHIVE_ROOT" --pending            # new Records only
voice-archive transcribe --archive "$VOICE_ARCHIVE_ROOT" --pending --retry-failed --limit 10
voice-archive transcribe --archive "$VOICE_ARCHIVE_ROOT" --again <id>... --model large-v3
```

- `--pending` never touches a `done` Record.
- `--again` adds a new Transcription. It never removes an older one or a Correction.
- The command checks the SHA-256 of the Original first. A mismatch skips the Record with an error.
- It holds the archive lock only while it writes one Record. `import` and `backup` can run between Records.
- It prints counts and timings, never transcript text.
- If a run stops, the Record stays `pending`. Run the command again.
- Afterwards it tells you to run `backup`. Without a good backup it prints **NOT REMOTELY PROTECTED**.

## Read and correct

```bash
voice-archive show --archive "$VOICE_ARCHIVE_ROOT" <id>          # current text and a list of versions
voice-archive show --archive "$VOICE_ARCHIVE_ROOT" <id> --all    # every version
voice-archive correct --archive "$VOICE_ARCHIVE_ROOT" <id> [--note "text"]
```

`correct` opens `$EDITOR` on a temporary mode-600 file with the current text. Save your full text. An empty or unchanged file adds nothing.
The editor must wait until you close the file. Use `EDITOR="code --wait"` for VS Code. If the editor returns within 2 seconds and the text is unchanged, `correct` says so.
If `backup` or `import` holds the archive lock, `correct` waits up to 60 seconds. If the write still fails, your text is saved in `<State root>/tmp/correct-rescue-*.txt` (mode 600) and the path is printed. Add it later with `correct <id> --from-file <path>`.
`correct` warns about old `correct-*.txt` files in `<State root>/tmp/`. They can hold transcript text. Delete them yourself when you no longer need them.
The Transcription (machine caption) stays. The current text is the newest Correction, else the newest Transcription.

## Language

A forced `fi` makes the model write Czech speech as Finnish-looking text. Whisper decodes in windows of up to 30 seconds. With `auto` it detects one language for the clip. With `multilingual` it detects again at the start of each window. One window still gets one language.

`benchmark` takes lists, so one report holds the whole comparison:

```bash
voice-archive benchmark --archive "$VOICE_ARCHIVE_ROOT" <id> <id> --models large-v3 --vad off \
    --language fi,auto --multilingual off,on --languages fi,cs
```

- This runs `fi`, `fi+multi`, `auto` and `auto+multi` (4 runs per clip and model; ASR time grows with each).
- `--languages fi,cs` limits detection to Finnish and Czech. It has no effect on the `fi` runs.
- Each run lists its language decisions: the window start, the language used, and the three most likely. Use them to see which windows went wrong.
- Compare the text by ear. Detection can be wrong on short, quiet or spoken-style audio.
- With a limit, the probability in the trace is the raw Whisper value for that language. It is not rescaled to the allowed languages. `cs (0.30)` can mean that Whisper put `sk` or `pl` first and `cs` third.

A new Transcription entry stores `language`: the code the engine reports for the clip. With `auto` this is the detected language, and `settings.language` still says `auto`. With `multilingual` the entry holds one code for the clip (the first detection), not one per window. With a fixed `language` plus `multilingual`, the code is the fixed one, even for windows decoded as another language. The `auto` plus `multilingual` pair does not have this problem for the first window. An entry has no `language` when the engine reports none, and old entries never have it. The entry does not store a probability.

## Find the audio of a Record

```bash
voice-archive path --archive "$VOICE_ARCHIVE_ROOT" <id>...
```

It prints the absolute path of each Original, one per line, and no text. Play the file to judge a Transcription:

```bash
explorer.exe "$(wslpath -w <path>)"
```

## Benchmark (the M2 gate)

The benchmark compares models and VAD on clips you choose. It shows which setting gives the best Finnish text. Use 3 to 5 real clips with different speakers and noise.

```bash
voice-archive benchmark --archive "$VOICE_ARCHIVE_ROOT" <id> <id> <id>
voice-archive benchmark --archive "$VOICE_ARCHIVE_ROOT" <id> --models large-v3-turbo --vad on --device cpu
```

Defaults: `--models large-v3,large-v3-turbo` and `--vad on,off`. Each model loads once. Every clip runs with each VAD setting.

- Report: `<State root>/benchmarks/benchmark-YYYYMMDD-HHMMSS.md`, mode 600 in a mode-700 folder.
- The report holds transcript text. Read it on the PC. Never paste it into an issue or a log; a coding assistant only for a task the owner approves (AGENTS.md).
- Stdout shows counts, timings and WER numbers only. Neither stdout nor the report holds Correction text.
- The benchmark changes no Record. It takes no lock and writes no `changes.jsonl` entry.
- Ctrl-C writes a partial report marked INTERRUPTED.
- `--no-condition-on-previous-text` runs every clip with the previous-text prompt off. Use it when a transcript repeats the same sentence (a decoding loop). The report header shows the value. Compare two reports by hand: one run with the flag, one without.
- Compare the text with the audio by ear. Note word errors, names and numbers. Then choose the default model and VAD in `asr.toml`.
- If both models make many Finnish errors, a Finnish fine-tune is the next step (ADR 0004). Ask first.

### WER against your Corrections

`benchmark` measures the WER of each run against the newest Correction of each Record. A Record without a Correction gets no WER. Stdout and the report show two numbers per run, and a total per model, setup and VAD:

- `WER 23.5% (8/34)`: 8 wrong, missing or extra words for 34 words in the Correction. Case and punctuation count.
- `norm`: the same without case, and without punctuation at the start and end of a word. `linja-auto` stays one word.
- The total is the sum of word errors over the sum of words, so a long clip weighs more than a short one. It uses only the clips that have a Correction and a good run in every group ("over k of n clips").
- A decoding loop can give more than 100%. A run with no text gives 100%.

Rules for a Correction:

- Write the words as said (colloquial Finnish). WER never changes colloquial words to standard Finnish.
- Put speech to someone else in the middle, such as to a pet, in `( … )`. The words count; the parentheses do not. Any other mark counts as words.

No rule removes these WER sources: digits against number words (`2` / `kaksi`), a compound as one word or as two, and fillers that you kept and Whisper dropped. Do not tune a setting against them.

Bias: each Correction started from one model's text. An error that you did not hear counts as correct for that model. Each clip in the report shows the model that its Correction chain starts from, and the date of the Correction. A Correction from before 2026-11-28 can hold standard Finnish forms. Compare the WER of those clips with the newer clips before you trust a small difference between models.

MP3 input through `faster-whisper` is first tested at this gate. The automated tests use WAV only.

### Name list and hotwords

The Name list holds the words that your family uses for one person, place or thing (GLOSSARY). `transcribe` and `benchmark` can give these words to Whisper as `hotwords`. Decisions: ADR 0004, amendment 2026-11-28.

Write the file by hand: `<Archive root>/name-list.txt`, mode 600.

```text
# word: short note on who or what it is
Aino: the eldest child
Pikku-Myy: the cat
```

- One entry per line. A word is one token: letters and digits, with inner hyphens or apostrophes. Use base forms only.
- The note is required. `hotwords` does not use it; the later LLM step does.
- An error names the line number and the reason, never the text. A file over 64 KB stops the run.
- The file is as private as the recordings. It is in the Snapshot. Never paste it into an issue or a log; a coding assistant only for a task the owner approves (AGENTS.md).

Compare with and without the list on your corrected clips:

```bash
voice-archive benchmark --archive "$VOICE_ARCHIVE_ROOT" <id>... --models large-v3 --vad on --name-list on,off
```

- `+names` in the setup label means the list was on. The model loads once.
- `names k/n +x`: the Correction has n Name list words (an inflected form counts for its base form), and the run has k of them. x counts the names that the run added: per list word, the run count minus the Correction count, when that is more than 0. A clip with no names can show `0/0 +1`. The totals line sums all three.
- Stdout and the report header show the word count, the token count and a hash prefix, never a word.
- Whisper reads `hotwords` as earlier speech, not as a word bonus. It can write a name in a clip where nobody said one, mainly in short or silent clips. Check the WER of the clips with no names in both groups.
- The `off` group must give the same WER as a run without the flag. If it does not, compare `on` with the `off` group of the same report.
- At most 223 tokens fit (about 50 names). Each run prints the count. At 180 tokens it warns; over 223 it stops, because the engine would cut the list without a message.

Only after the benchmark shows a gain, switch it on for `transcribe`: add `name_list = true` to `asr.toml`, or use `transcribe --name-list`. A new Transcription then stores the exact `hotwords` string and `name_list_sha256` in its `settings`. Older Transcriptions do not change. A re-run with `transcribe --again` is your choice per Record.

## Troubleshooting

- "no model at … (model.bin missing)": download the model (see above). The code never downloads.
- CUDA warning: the run uses the CPU. Check `nvidia-smi` in WSL2 and the Windows NVIDIA driver.
- Records stay `pending` after an error: run `transcribe --pending` again, or add `--retry-failed` for `failed` ones.
