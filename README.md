# Voice Archive

## Open the Windows app

With the existing WSL installation, open this checkout's `scripts` folder in Windows File Explorer and double-click **Voice Archive.cmd**. The title shows the active Archive. The default is `~/voice-archive-data`. For an Archive or restic repository configured in your Bash startup file, use the WSL CLI with that configuration.

- Use **Import folder** to copy Kodak recordings. Use **Transcribe pending** to make local Transcriptions.
- The library shows **Suggested topics** from each current machine-written gist. Search by topic, recorded date or Record ID. A recording stays in the list when it has no saved topics.
- Click **Suggested topics**, **Recorded time**, **Todo**, **Memo** or **Memory** to sort. Click again to reverse the order. Recordings with missing topics or times sort last in those columns. Dismissed Items do not count.
- **Items source** shows which model route produced the saved result. Click its heading to group local and cloud results, or search for `retry cloud` to find recordings queued for another cloud attempt.
- To replace an unreviewed local result, select the recording and click **Rerun in cloud…**. This requires `cloud = true`. The app keeps the existing result if the request fails.
- Select a recording for its Transcription and Items. Use **Play audio** for the Original or **Open reading page** to jump to audio from a Transcription segment.
- The **Summary lines** tab lists every saved Item, newest Recorded time first. Use the Todo, Memo and Memory boxes to filter, and **Show dismissed** to include dismissed Items. Search matches the line, the Span, the type and the topics. **Flags** shows `unsure`, `scene`, `no line` (the Span is shown in quotes) and `stale` (an open Item from an older text version). Select a line to see its Span and time in the clip. **Play audio** opens the whole clip. **Show recording** opens the source recording in the Recordings tab. The tab is read-only.
- **Suggest Items** runs the eligible queue in one batch and shows progress. It preserves the sampled test recordings and the unread pool from before the M5 pilot. With `cloud = true`, eligible machine Transcriptions go to Privatemode after you confirm the action. The launcher can use an installed NVM default when system Node is older than 22.
- **Back up** writes a Snapshot to the configured encrypted restic repository. **Test restore** verifies a temporary restore.

To find the launcher from WSL once, open the repository's `scripts` folder. You can reuse the launcher directly in Explorer.

```bash
explorer.exe "$(wslpath -w "$PWD/scripts")"
```

## The one-sentence product

**Record naturally; later be able to hear it, find it, and act on what matters, without having to file every thought manually.**

The user's Kodak VRC550 is the primary recorder. Short Finnish voice recordings (sometimes English, sometimes mixed) eventually become a durable, searchable, private **life log + memory archive + action inbox**. Later, optional visual connections and reflection/voice letters can reuse the same data. Galaxy S24 and UpCloud are **deferred, optional capture/transport components**, not prerequisites.

## Development setup

1. Read `AGENTS.md` and `docs/01_PRODUCT_SCOPE.md`.
2. Read `docs/02_IMPLEMENTATION_PLAN.md`, `docs/03_ARCHITECTURE_AND_DATA.md`, and `docs/04_TESTS_AND_ACCEPTANCE.md`.
3. Check [HANDOFF.md](HANDOFF.md) for current work. The original M0 prompt is historical. The M5 pilot runs from 6 December 2026 through 4 January 2027, with the owner review on 5 January.
4. Start with **fictional test recordings**. Real family data should not enter the project, issue tracker, telemetry, coding-agent chat, or public test fixtures.
5. Use [Tests](#tests) for a clean development checkout. The installed owner workflow also needs [local speech setup](docs/ASR.md) and [backup setup](docs/BACKUP.md). Keep the existing pilot settings.

## Contents

- `AGENTS.md` — strict standing instructions to code agents.
- `docs/01_PRODUCT_SCOPE.md` — approved user goals, boundaries, deferred ideas, unknowns.
- `docs/02_IMPLEMENTATION_PLAN.md` — milestones, dependencies, go/no-go gates.
- `docs/03_ARCHITECTURE_AND_DATA.md` — portable files and data flow, failure states.
- `docs/04_TESTS_AND_ACCEPTANCE.md` — realistic synthetic Finnish cases and test plan.
- `docs/05_DECISIONS_AND_RISKS.md` — working decisions and unresolved spikes.
- `docs/06_OPTIONAL_S24_UPCLOUD.md` — deferred mobile source, encrypted relay and wake strategies.
- [Privacy audit](docs/research/privacy-data-flows-2026-12-23.md) — where audio and text go, what local mode covers and which gaps were reproduced.
- [Family privacy review](docs/research/family-privacy-2026-12-23.md) — seven fictional situations and decisions about consent, access and removal.
- `prompts/START_IMPLEMENTATION.md` — first agent prompt; intentionally narrow.
- `examples/record_example.json` — example sidecar format, **illustrative and not frozen**.

## Explicit priority

**Preserve original audio > reliable restoration > discoverable playback/search > useful task extraction > pleasant exploration > advanced AI.**

Success is not lines of code or number of features. It's a working habit and an archive that can outlive any particular app.

## Test fixture

`examples/synthetic_tone.wav` is a short generated tone, not personal speech. `examples/record_example.json` refers to its exact SHA-256 and demonstrates the planned record format.

## Core CLI setup and synthetic check

The base CLI uses Python 3.12 and the standard library. The Windows app expects a WSL checkout with its own Linux `.venv`. A native Windows installation is separate.

```bash
# Linux / macOS / WSL2
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
```

```powershell
# Windows (PowerShell)
py -3.12 -m venv .venv; .venv\Scripts\Activate.ps1
pip install -e .
```

In WSL, commands written as `va` use the launcher at `./scripts/va`. To use the short form in this shell, run `export PATH="$PWD/scripts:$PATH"` from the checkout. The launcher defaults to `~/voice-archive-data` when `VOICE_ARCHIVE_ROOT` is unset. The plain CLI requires that variable or `--archive`.

For a first smoke test in Bash, activate the environment above and run this block from the checkout. The subshell keeps the temporary paths separate from any existing setup. The temporary folder contains only the generated test tone and its derived files.

```bash
(
  set -e
  base=$(mktemp -d)
  export VOICE_ARCHIVE_ROOT="$base/archive" VOICE_ARCHIVE_STATE="$base/state"
  export VOICE_ARCHIVE_TIMELINE="$base/timeline"
  mkdir "$base/input"
  cp examples/synthetic_tone.wav "$base/input/"
  voice-archive init
  voice-archive import "$base/input" --dry-run
  voice-archive import "$base/input"
  voice-archive list --json
  voice-archive verify
)
```

Expect one Record and zero problems. For normal use, select an Archive root outside Git and sync folders. Confirm the active root before importing or backing up. Imports copy files and leave the source unchanged. Options include `--device NAME` (default `unknown`) and `--recursive` (skip symbolic links).

### Pilot observations

On the owner PC, use the same WSL environment, Archive root, State root and restic repository as the app.
While the Archive is idle, run this from the checkout.

```bash
PYTHONPATH=src .venv/bin/python -B scripts/pilot_counts.py
```

Keep the output outside Git and sync folders. Add `--private` only to view logged Snapshot references locally.
The helper reads Sidecars, both sample lists, history and local logs. It does not open audio or contact storage.
Blank Todo cells mean incomplete evidence. A measured zero is printed as 0. Keep manual observations
alongside the counts as described in the [M5 plan](docs/02_IMPLEMENTATION_PLAN.md#m5--3060-day-real-pilot-and-decision-gate).

### Timeline and recorder time (M0.6)

```bash
voice-archive migrate --dry-run     # older Records: show the move to schema 4
voice-archive migrate               # explicit, logged in history/changes.jsonl
voice-archive timeline              # copies ordered by Recorded time
voice-archive timeline --rebuild    # recopy everything
voice-archive clock-check --device kodak-vrc550 --offset +02:00 --checked-on 2026-11-02
```

The Timeline is at `~/voice-archive-timeline` (or `--timeline PATH`, `VOICE_ARCHIVE_TIMELINE`). From Windows: `\\wsl$\<distro>\home\<user>\voice-archive-timeline`. It holds copies named `YYYY-MM-DD/HH-MM-SS.mp3` and an `undated/` folder. `import`, `migrate` and `clock-check` update it; use `--no-timeline` to skip. It is never backed up and can be rebuilt at any time. Do not keep your own files in it: `--rebuild` refuses to run while they exist.

Recorded time is the start time in the Kodak file name (`DDMMYYYYHHMMSS`). The file mtime is only End time. Times stay `unverified` until a `clock-check`; see `docs/adr/0001-device-clock-offset-not-zone-rules.md`.
Supported extensions: `.wav .mp3 .m4a`. Other files are reported and skipped. `.wma` stays out until a real Kodak sample shows it is needed.

### Backup and restore-test (M1)

Setup, `backup` and `restore-test` are in `docs/BACKUP.md`. The Recovery kit and recovery steps are in `docs/RECOVERY.md`. Needs `restic` and `rclone` (from apt) and a restic password file with mode 600.

```bash
voice-archive backup          # restic Snapshot of the Archive root to rclone:pcloud:voice-archive-restic
voice-archive restore-test    # restic check, full restore to a temporary folder, hash check, folder deleted
```

The options `--repo` and `--password-file` override `RESTIC_REPOSITORY` and `RESTIC_PASSWORD_FILE`. The default password file is `~/.config/voice-archive/restic-password`. Check the exit status and warnings. A successful backup and a verified restore have separate logs in the State root. A failure to write either log returns a nonzero status even when the underlying operation succeeded. See [Backup](docs/BACKUP.md) for the owner procedure.

### Reading pages (M2)

```bash
voice-archive reading <id>...            # or: --all, or --sample N [--seed S]
voice-archive reading --clean            # delete the pages and the audio copies
```

Writes local HTML pages to `<State root>/reading/` (folder mode 700, files mode 600): `index.html`, one page per Record and a copy of each Original. A click on a segment plays the audio from its start time. The pages show the newest Transcription with its timings, not Correction text. The pages hold transcript text and audio: open them locally; never paste the audio anywhere, and the text into a coding assistant only for a task the owner approves (AGENTS.md). The command prints counts, ids and paths only. A Record without a Transcription, or an Original that fails its hash, is skipped and reported, and the exit code is 1. Each run replaces the pages of the earlier run. It changes no Record.

### Historical labelled-test sample (M3)

The sampling, labelling and scoring sections document evaluation tools. Both pilot research samples have already been used. Keep the frozen files and stored Items unchanged during M5.

```bash
voice-archive sample --dry-run           # show the choice and the counts, write nothing
voice-archive sample [--seed N]          # write <Archive root>/labels/sample.jsonl once
```

Picks the 30 clips of the labelled test (ADR 0005 (u)) from Record metadata and freezes them in `<Archive root>/labels/sample.jsonl` (folder mode 700, file mode 600): 7 short (up to 15 s), 5 medium (over 15 s up to 60 s), 18 long, split into 10 development (2/2/6) and 20 test clips (5/3/12), with no cap on the hours. The pool is the Records with a done Transcription and a known length (Record duration, else the audio header, else the end of the last segment) that the agent has not read: a Record with an Items run is left out, and so is each id in `labels/excluded.txt` (one id per line; the file must exist, an empty file means none). The command prints counts and ids only, never text. It refuses to replace an existing sample without `--force`, and refuses `--force` while files other than `excluded.txt` are in `labels/`. A group that cannot be filled stops the run and writes nothing. Run `--dry-run` first: the rules are in `src/voice_archive/sampling.py` and in `docs/LOG.md`.

### Text Labels (ADR 0005 (u))

```bash
voice-archive labels                     # check labels/development.jsonl and labels/test.jsonl
```

The agent writes the Labels by hand, one line per clip, by the rules in `docs/labelling-guide.md`. `labels` checks them against `sample.jsonl` and the newest Transcription of each Record: the keys and values, each Span found exactly once, `due` and `explicit` on todos only, and file mode 600. It prints counts and ids only, never text, and exits 1 on a problem. A file that is complete and has no problem gets its SHA-256 printed: that value goes into `docs/LOG.md` to freeze the test Labels. The command only reads.

### Frozen test scoring (M3)

```bash
va score --test-sha256 "$FROZEN_TEST_SHA256"
va score --test-sha256 "$FROZEN_TEST_SHA256" --engine local
```

Set `FROZEN_TEST_SHA256` to the approved digest from `docs/LOG.md`. The command checks the test Labels and the stored `items_run` for each test Record. It reads only by default. The cloud mode expects `notes2` with `glm-5.3-flash` and reasoning `none`. The local mode expects `notes2` with `qwen3:14b` and shows counts only.

The report uses whitespace-normalized character positions and the first case-insensitive occurrence of a repeated Item Span. An Item contributes to precision if it covers at least half the Span of any Label. Recall credits one Label per Item of the same type, with explicit Todos matched first. A 20-clip cloud holdout uses the 70% recall mark for explicit Todos when there are at least 10. It uses all Todos when there are fewer than 10 explicit Todos and at least 10 Todos in all. Precision needs 50% in either case. Other sets show the counts with a null extraction mark.

The report counts unsupported recognized date or time expressions in Summary lines and optional string due fields. The check covers common English, Finnish and Czech forms, with limits for free-form expressions, ranges and context. A zero count means zero flags from this check. The lag report uses the first import occurrence, clock-checked Recorded time without conflicts, and the Items run time.

Use `--exports FILE` for Q9 if you have evidence of which Todos reached `tasks.md`. The input is a JSON object with `weeks` (a positive whole number or `null` if unknown) and an `items` list. Each entry has `record_id`, `item_id`, and `items_run_created_at` from the measured run. List each exported Todo once. The report gives the false-positive share and the average per week when the observation period is known.

For an unreviewed cloud gate run, add `--write-tasks` to the score command. The score writes `tasks.md` and `exports.json` in the private State root subfolder named by `tasks_export`. Both use the same test Todos. Each line shows the model and the Span, with an audio time link when available. The list marks unsure Todos and uses the Span if the Summary line is missing or the date check flags the Item. `--tasks-weeks N` reports a sampled rate when the observation period is known. The quota sample alone leaves the actual weekly inbox volume pending.

The original comparison used the same frozen Record IDs and Name list digest for local and approved cloud runs. Repeating `items --again` would replace stored Items. Keep those comparisons and exports outside the current pilot workflow.

Read `extraction_mark.pass` as well as the exit code.

| Example | JSON value | Exit |
|---|---|---|
| 19-clip Holdout with no date flags | `null` (counts only) | 0 |
| Eligible 20-clip cloud run meets the mark, no date flags | `true` | 0 |
| Eligible cloud run falls below the mark | `false` | 1 |
| Unusable input, such as a missing Items run | Error on stderr | 2 |

A cloud date or time flag also gives exit 1, independently of the mark. The 19-clip
Holdout cannot receive a verdict from this command. Under [ADR 0008](docs/adr/0008-separate-todo-pass-in-items.md)
the owner reviews the saved trial evidence, weekly Todos from both stages and review effort
on 5 January 2027. M4 closure does not require an export.

### Items (ADR 0006)

`va show` displays Event time for new Todos with one recognized fixed window at the end of the Span. Examples include `perjantaina` and `before Friday`. The display keeps the words as said beside any computed day. Relative days need a Clock check and a Recorded time without conflicts. A Todo whose Span has a soft word (for example might, would, probably; pitäisi, voisi, taidan; bych, snad) gets no Event time; docs/02 (M4) has the list. Weekdays without a deadline phrase, ambiguous numeric dates, and compound windows have limited support. The late flag uses the first Import occurrence and the recorder's checked offset within its time-change window. The Items guard drops a Summary line with a recognized time expression that the Span cannot support.

```bash
voice-archive items --pending --keep-unread-before 2026-12-06  # pilot queue, same cutoff as the app
voice-archive items --again <ids>|--all        # replace stored Items (stops on a decided Item)
voice-archive items --again --cloud-only <id>   # replace one eligible local result after a cloud success
voice-archive local <ids>  [--off]             # keep a Record on the local model; never sent to the cloud
```

`items` reads the newest Transcription (never a Correction) and writes Items, Summary lines and a gist into the Record. The default model is local (`qwen3:14b` through Ollama on 127.0.0.1). Privatemode is used only when `<State root>/items.toml` has `cloud = true`; it is `false` by default and no flag turns it on. The cloud needs `cd node/privatemode && npm ci` once, and a key file `<State root>/privatemode.key` with mode 600. On a cloud failure, the normal batch keeps a current local result or uses the local model if it needs one. A cloud-only rerun keeps the existing result until a usable cloud result arrives. The command prints ids, counts and model names only, never text. `show` lists the Items. Exit 1 when a Record stayed pending or reported an error, 2 when a preflight check stops the run.

The Todo pass (ADR 0008) is a second cloud chat after a cloud `notes2` answer that looks for Todos only. It runs only when `items.toml` has both `cloud = true` and `todo_pass = true` (off by default). It uses Privatemode `glm-5.3`, reasoning `low`, with the frozen prompt `m4-todo-span-child`; a prompt whose SHA-256 differs stops the run before any send (exit 2). It covers a Record from its first `va items` run with both switches on. Older Records get it once from the re-run below, and the labelled clips (`labels/sample.jsonl`, `labels/excluded.txt`) stay out. The pass never runs on an `items_local` Record or after a local answer. An added Todo is kept only when its Span is in the Transcription exactly as written and its Span is not already the Span of a Todo. A failed pass keeps the `notes2` Items and sets a retry mark (exit 1); `--pending` with both switches on then sends the pass alone. `show` marks each added Todo with "Todo pass glm-5.3", and `va list --lines` gives it the flag `todo pass`.

**Historical re-run.** The owner-approved `--todo-rerun` batch finished on 13 December 2026. Do not repeat it for pilot measurement. The command classified eligible Records into two groups (ADR 0008 Q12–Q17).
- **add-only**: a cloud `notes2` run on the newest Transcription. Only the pass chat is sent; every stored Item stays as it is. An empty text sends nothing and gets an empty pass result.
- **full re-run**: a `notes` run. Cloud `notes2`, then the pass. There is no local fallback: a failed `notes2` chat leaves the Record as it was, and an `unclear` answer keeps good old Items.

Every other Record is skipped with its group name: `no Items run`, `labelled`, `items_local`, `decided` (ADR 0007 Q5), `in the pass` (a pass result or the retry mark), `newer Transcription` (run `va items --again <id>` first), `local notes2`, `other prompt`, `unreadable`. A failed pass sets the retry mark; `va items --pending` retries it. After a run-wide cloud failure the rest is `not sent` and unchanged. A second `--todo-rerun` sends only to Records that are still in the two groups. Exit 0 when all is done, 1 for a pending, failed, unsent or unreadable Record, 2 for a set-up error.

```bash
voice-archive decide <id> <item> accept|dismiss --by owner|agent --run <items run time>
voice-archive decide <id> <item> edit --type memory|todo|memo --summary '<line>' --by owner|agent --run <time>
voice-archive decide <id> <item> reopen --by owner|agent --run <time>
```

`decide` (ADR 0007 and its amendment) records one decision on one open Item. `show` prints the Item ids and the Items run time for `--run`. The command takes the writer lock and reads the Record again. It refuses, writes nothing and exits 1 when a newer `items` run replaced the Items or the Item already has a decision. An edit changes the type and the Summary line; the Span never changes, and the model's own values stay beside the new ones. `reopen` makes the Item open again with the model's values; `--by agent` reopens only an agent decision. Each decision stores `decided_by` and adds a change-log line with ids and types, never text. `show` marks each decided Item, for example `EDITED by the agent`. A Record with a decided Item is skipped by later `items` runs. The command prints ids only, never text.

### Tests

The [GitHub Actions workflow](.github/workflows/tests.yml) checks pull requests and pushes to
`main` in a fresh checkout. This catches missing test dependencies and launcher setup that an
existing development environment can hide. It uses Python 3.12, Node 24 for the fake provider
and restic 0.16.4 on Linux. No cloud accounts, GPU or model downloads are needed.

To reproduce the job locally, start in a clean checkout with those tools on PATH. The first
three commands set up the test environment. NumPy supplies the dummy model's warm-up input.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install setuptools==80.9.0 wheel==0.45.1 numpy==2.2.6
.venv/bin/python -m pip install --no-build-isolation --no-deps -e .
VOICE_ARCHIVE_SKIP_REAL_ASR=1 PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -t . -v
```

Omit `VOICE_ARCHIVE_SKIP_REAL_ASR` to include optional local speech tests when their
prerequisites are installed. Run the separate mutation check once per milestone.

```bash
.venv/bin/python scripts/mutation_check.py
```

Tests use only synthetic data, run offline, and keep the archive in a temporary folder.

For a recovery drill, install restic on the test machine (0.16.4 tested). From the checkout run
`PYTHONPATH=src .venv/bin/python -m unittest -v tests.test_restic_real`. The suite skips these tests
if restic is missing or `VOICE_ARCHIVE_SKIP_REAL_RESTIC` is set. Check the output for skips.
The tests use disposable local repositories. They restore a fictional Archive, verify three Records,
run pilot counts before the first write and check that removing an Original from the copy makes
`verify` fail. Other cases check selection across two Archive roots. Only the owner’s
[restore-test](docs/BACKUP.md#check-the-backup) can check the actual backup.

### Known limits (M0)

- The Windows launcher starts the Linux CLI in WSL. Run `powershell.exe -NoProfile -File .\scripts\voice-archive-gui.ps1 -SelfTest` to check WSL share paths and quoting without opening the app. The Windows CI job also runs the native Python writer lock test (`msvcrt`). Linux tests exercise `fcntl` and simulate the WSL distribution name. These checks do not exercise Explorer, a real `wslpath` conversion, or locking across Windows and WSL. Use one environment for writes.
- A repeat import counts as the same occurrence when relative path, size, mtime and hash match. Two different folders with the same relative path and mtime look the same.
- File names are stored as the OS reports them. macOS may return different Unicode forms (NFC/NFD) for the same name.
- Duration is read for WAV only. File mtime is End time only; its `+00:00` comes from the copying OS, not from the recorder.
- The Finnish time-change rule is written in code (EU rule). The hour around a change is ambiguous.
- Kodak names before 2020-01-01 count as a reset clock.
- `fsync` calls cannot be checked by tests.
- `backup` and `restore-test` show no progress while restic runs. Ctrl-C can leave a stale restic lock: see `docs/BACKUP.md` and `docs/RECOVERY.md`.
