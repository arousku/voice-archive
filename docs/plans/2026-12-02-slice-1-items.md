# Plan: product slice 1, `va items` (ADR 0006)

Status: **DRAFT, waits for the owner's go.** Grilling 2026-12-02, Opus 5.5 high; the owner said yes to Q1-Q15.
No product code before the go. No real send by the agent. No audio leaves the machine.

## Owner answers (Q1-Q15, 2026-12-02, all "yes")

- **Q1.** `va items` takes exactly one of `--pending` or `--again <ids>|--all`, as `va transcribe` does. `--limit N` works with `--pending` only.
- **Q2.** `--pending` picks Records with a `done` Transcription and `processing.items = pending`. When the switch is on, it also picks `retry_cloud` Records. `--again` replaces the stored Items (ADR 0006 Q14).
- **Q3.** `<State root>/items.toml` holds `cloud = false` (default), `reasoning = "none"`, `local_model = "qwen3:14b"`. No command flag turns the cloud on.
- **Q4.** `va local <ids>` sets and `va local --off <ids>` clears `processing.items_local`. `va show` and `va list` show the flag. A `local` Record never goes to the cloud.
- **Q5.** After an offline, timeout or attestation failure, that Record and the rest of the run go to qwen3:14b. A bad JSON answer affects only that Record; the next Record tries the cloud again.
- **Q6.** When qwen3:14b also fails (for example Ollama does not run), the Record gets no Items and stays `pending`. The run shows the error, continues, and ends with exit != 0. No `failed` state for Items.
- **Q7.** `<State root>/cloud-sends.jsonl` (mode 600) gets one line per cloud attempt, failed attempts included: Record id, time, model, reasoning, token counts, attestation result, and an error kind (for example `timeout`) but never an error body and never text. Local-only runs write no line. The State root is outside the Archive root, so restic never backs it up.
- **Q8.** A Node helper sends through the Privatemode JS SDK (client-side attestation and encryption): one payload on stdin, one answer on stdout. Python does the rest. Trade-off accepted: the product needs Node and npm.
- **Q9.** The `notes` prompt, the parser, the span check and the guard move from `scripts/summary_trial.py` to `src/voice_archive/items.py`. The script imports them; its output does not change.
- **Q10.** Each Item stores `decision: "open"` and its Start and End times. No decision command in slice 1. A rerun (`--again` or `retry_cloud`) skips a Record that has an Item with another decision, and says so.
- **Q11.** New `processing.items` with `pending`, `done` or `retry_cloud`, and an `items_run` block. Record schema 4; `va migrate` moves schema 3 to 4.
- **Q12.** A Span that is not in the text drops the whole Item. A guard failure drops only the Summary line; the Item keeps its type and Span. The Record stores both drop counts.
- **Q13.** `va items` prints per Record: id, cloud or local, Item count, drop counts, tokens. No text. `va show <id>` shows the Items: type, Summary line, Span, audio time link, and "machine-written, <model>".
- **Q14.** Tests use a fake sender and a fake Ollama; the agent never makes a real send. A payload test checks that the messages hold no Record id, date or time. After the merge, the agent re-reads the Privatemode Trust page, DPA and prices (ADR 0006 Q10). Then the owner sets `cloud = true` and runs `va items --pending --limit 3`.
- **Q15.** AGENTS.md line 58 becomes: "No remote LLM calls, except `va items` to Privatemode under ADR 0006 (Whisper text only, switch off by default). Every other remote LLM use needs its own written decision." Line 57 stays.

## Sub-slices (one commit each)

| Sub-slice | Content | Build model |
|---|---|---|
| 1a | Record schema 4, `va migrate` 3→4, `va local`, flag in `va show` / `va list` | Sonnet 5.5, medium |
| 1b | `items.py` (moved code), local path only (qwen3:14b), `va items`, storage, `va show` Items | Sonnet 5.5, medium |
| 1c | `items.toml`, Node helper, cloud path, fallback rules, `cloud-sends.jsonl`, key check | Opus 5.5, high |
| 1d | Docs (AGENTS.md, GLOSSARY, docs/03, README command list, LOG, HANDOFF), optional mutation run | Sonnet 5.5, low |

## 1a. Record schema 4

- `RECORD_SCHEMA = 4`, `READABLE_SCHEMAS = (1, 2, 3, 4)`. `_validate_v3` stays for schema 3; a new `_validate_v4` calls it and adds the checks below.
- New fields: `processing.items` in (`pending`, `done`, `retry_cloud`); optional `processing.items_local` (bool); `items_run` (object or absent); Items in the existing `derived_items` list (no second place for Items).
- Rules: `items_run` exists exactly when `processing.items` is `done` or `retry_cloud`. `retry_cloud` needs `items_run.where = "local"` and no `items_local`.
- `migrate._plan`: the guard "already has transcription data" stays for 1→2 and 2→3 only. Step 3→4 sets `processing.items = "pending"` and keeps all else. A schema 3 Record with a non-empty `derived_items` stops the migration (nothing written).
- `require_current_schema` then blocks `transcribe`, `correct` and `items` until the owner runs `va migrate`. `va migrate` rewrites the JSON file of every Record in the archive. Owner steps after 1a, before the first `va items`: `va backup` (exit 0), then `va migrate --dry-run`, then `va migrate`, then `va verify`.
- `va local <ids>` / `va local --off <ids>`: takes the writer lock, writes the Record atomically, adds a change-log line. `va local` on a `retry_cloud` Record sets `processing.items = done` (a local Record never keeps the flag).
- `va list` shows `local` in a column; `va show` shows `local: yes`.

## 1b. `items.py` and the local path

- Moved from `scripts/summary_trial.py`: `SCHEMA`, the `notes` prompt (and the variants it is built from), `NAME_BLOCK`, `build_payload` (messages part), `parse_answer`, `check_items`, `guard_problems` and their helpers. The script keeps its test options and imports the rest. `tests/test_summary_trial.py` passes unchanged.
- Model input: the newest Transcription text (never a Correction, ADR 0006 Q8), the `notes` prompt, and the Name list entries whose word is in that text (`name_list.matching_entries`).
- Item in `derived_items`: `id` (`it-1`, ...), `type`, `other_name`, `span`, `summary` (null when the guard dropped it), `unsure`, `start`, `end`, `decision` (`open`). Start and End come from the Transcription segments that hold the Span; when the Span crosses no clear segment border, the nearest segment edges.
- `items_run`: `created_at`, `transcription_id`, `where` (`cloud` / `local`), `model`, `reasoning`, `temperature`, `prompt` (`notes`), `name_list` (bool), `text_quality`, `gist`, `dropped` (`items_span`, `summary_lines`).
- `va items` takes the writer lock per Record write, as `transcribe` does. Output: `rec-…  local qwen3:14b  items 3  dropped span 0 line 1  tokens 812/240`. Exit 0 when every Record got Items (or a `done` with zero Items), 1 when any Record stayed pending.

## 1c. Cloud path

- `items.toml` (tomllib, unknown keys and wrong types are errors, as `asr.toml`): `cloud` (false), `cloud_model` (`glm-5.3-flash`), `reasoning` (`none`), `local_model` (`qwen3:14b`), `ollama_host` (`http://127.0.0.1:11434`), `timeout_seconds` (120). Temperature is fixed at 0.2 in code (ADR 0006 Q10).
- Key: `<State root>/privatemode.key`. With `cloud = true`, a missing key or a key with group or other bits stops the run before any send (exit 2). The key path goes to the helper as an argument; the key is never logged.
- Node helper: `node/privatemode/send_one.mjs` with `package.json` (exact versions, no `^`) and `package-lock.json`; `node_modules/` is git-ignored. Install: `cd node/privatemode && npm ci`. Stdin: `{model, messages, reasoning_effort, temperature, response_format}`. Stdout on success: `{content, usage}`. Exit codes: 0 ok, 3 offline/network, 4 attestation, 5 timeout, 6 other API error. Stderr: one error-kind word only. Python also kills the helper after `timeout_seconds` + 10 s (kind `timeout`).
- Fallback: exit 3, 4, 5 or 6 → this Record and the rest of the run go local; exit 4 also prints a warning. Exit 0 with content that does not parse → this Record goes local, the next Record tries the cloud.
- A cloud answer: `where = cloud`, `processing.items = done`. A local answer while the switch is on and the Record is not `local`: `processing.items = retry_cloud`. A local answer with the switch off: `done`.
- `cloud-sends.jsonl`: fields `at`, `record`, `model`, `reasoning`, `tokens_in`, `tokens_out`, `attestation` (`ok` / `failed` / `unknown`), `error` (kind or null). Created mode 600; a wrong mode stops the run.
- Leak test: the messages sent to the helper (not the payload keys) hold no Record id, no Recorded date or time, no file name, no Correction text.

## 1d. Docs and checks

- AGENTS.md line 58 (Q15). GLOSSARY: Item no longer "Not built yet". docs/03: schema 4 example. README: `items` and `local` commands. HANDOFF (max 4 000 bytes, test_docs_size) and LOG.
- Optional (owner decides): a mutation run with safety mutants: cloud on by default, `local` ignored, text in the send log, Record id in the messages, a rerun over a decided Item.

## Tests (fictional text only)

New `tests/test_items.py`, extended `tests/test_va.py` / migrate tests. Cases: Q1 flag rules; Q2 selection (switch on/off, `local`, decided Item); Q5 fallback per exit code; Q6 Ollama down → pending and exit 1; Q7 log line without text, mode 600; Q11 migrate 3→4 and the non-empty `derived_items` stop; Q12 both drop kinds; Q13 no text in `va items` output; key mode stop; leak test. Run: `mkdir -p /dev/shm/va-test && TMPDIR=/dev/shm/va-test PYTHONPATH=src /home/arttu/code/voice-archive/.venv/bin/python -m unittest discover -s tests -t .`

## Agent choices (owner to check)

Items go into the existing `derived_items`; field names in `items_run` and Items; `va local` turns `retry_cloud` into `done`; exit codes 1 and 2 of `va items`; helper path `node/privatemode/`, exit codes 3-6, timeout 120 s; missing key with `cloud = true` stops the run (no silent local run); Start/End from segment edges; `attestation: unknown` when the SDK gives no explicit result (to verify in the SDK docs in 1c).
