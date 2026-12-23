# 03 — Architecture, persistence and boundaries

## Core principle

Capture is independent from interpretation, and the archive is independent from the viewer. If every UI and AI library disappears, the user must still be able to inspect/play recordings and read corrections on Windows, Linux and macOS.

```text
Kodak USB folder (now)  /  S24 incoming files (later)
             |
         COPY-ONLY IMPORTER  [file hashes, timestamp provenance]
             |
          ORIGINALS + PORTABLE RECORDS
             |        \
       encrypted restic   optional generated SQLite/Markdown
        backup (pCloud)           |
             |           local ASR -> derived index -> Day/Search/Inbox
     restore tested                       |
                                 user-confirmed handoff
```

**UpCloud is not in the core path.** Optional S24 delivery → encrypted VPS ciphertext relay → home PC importer. The VPS need not possess decryption keys. It is not a primary store, search backend, LLM host or pCloud replacement.

## Candidate on-disk layout (not immutable contract)

```text
<archive-root>/                 # chosen outside repo and all sync folders
  originals/sha256/ab/<64-hex-sha256>.<source-ext>
  records/YYYY/MM/<record-id>.json
  derived/                      # disposable/rebuildable
  exports/                      # disposable Markdown/Canvas exports, later
<state-root>/                   # separate operational logs, index, config
<backup-credentials>/           # restricted permissions, NOT in repo
```

Avoid using device filenames as unique IDs. Content hash identifies identical *bytes*; distinct recording imports sharing a hash may still need separate provenance occurrences. The original audio must never be rewritten or deleted during a normal import, correction or index rebuild. When the recorder clock is untrusted, `YYYY/MM` can reflect import partitioning, while the record explicitly states the partition basis—never silently claim an event date.

## Portable record fields (schema v0, refine in M0)

```json
{
  "schema_version": 4,
  "id": "record-<stable-id>",
  "audio": {"sha256": "<64 hex>", "relative_path": "originals/sha256/...", "size_bytes": 1234},
  "sources": [{"device": "kodak-vrc550", "source_filename": "original.WAV", "imported_at": "2026-11-01T18:00:00+02:00"}],
  "time": {
    "file_mtime_raw": "<original filesystem time if known>",
    "recorded_at_candidate": null,
    "recorded_at_status": "unknown",
    "recorded_at_basis": "unverified-device-clock",
    "event_at": null
  },
  "transcriptions": [],
  "corrections": [],
  "derived_items": [],
  "processing": {"transcription": "pending", "items": "pending"}
}
```

### Transcription runtime versions

New faster-whisper entries store `ctranslate2_version` alongside `engine_version` in
`transcriptions[]`. The latter continues to identify faster-whisper. The former reports
the loaded CTranslate2 runtime version or `"unknown"` if unavailable. An absent field means
the writer did not record it. Never fill it from a later installation.

This optional field follows the precedent of the per-entry `language`. The Sidecar reader
accepts additional fields, so no migration or schema change is needed. A new run appends
its own entry and preserves earlier Transcriptions and Corrections. This information does
not affect inference settings or model selection.

### Items, `items.toml` and `cloud-sends.jsonl` (schema 4, ADR 0006)

After `va items` a Record holds Items in `derived_items`, one object per Item, and one `items_run` object. The values below are fictional.

```json
{
  "derived_items": [
    {"id": "it-1", "type": "todo", "other_name": null, "span": "need to call Sam", "summary": "Call Sam",
     "unsure": false, "start": 12.4, "end": 15.0, "decision": "open", "scene": false}
  ],
  "items_run": {"created_at": "2026-12-02T12:00:00+02:00", "transcription_id": "tr-1", "where": "local",
                "model": "qwen3:14b", "reasoning": null, "temperature": 0.2, "prompt": "notes", "name_list": false,
                "text_quality": "clear", "gist": null,
                "dropped": {"items_span": 0, "summary_lines": 0, "gist": 0, "todo_questions": 0, "duplicates": 0,
                            "scene_anchor": 0, "in_scene": 0}},
  "processing": {"transcription": "done", "items": "done", "items_local": true}
}
```

- `processing.items` is `pending`, `done` or `retry_cloud` (a local answer while the cloud switch was on). `items_run` exists exactly when it is `done` or `retry_cloud`. `items_local` is optional (`va local`): that Record never goes to the cloud. `where` is `cloud` or `local`. `decision` is `open` until the owner or the agent decides; a decided Item blocks `--again` and a cloud retry (`retry_cloud`) of its whole Record. `--pending` does not select a `retry_cloud` Record with a decided Item.
- A decision (ADR 0007, `va decide`) adds `decision` (`accepted`, `edited` or `dismissed`), `decided_at` and `decided_by` (`owner` or `agent`). An edit changes `type`, `other_name` and `summary` and adds `model: {type, other_name, summary}`, the model's own values. `span`, `start`, `end` and `unsure` never change. `reopen` removes these keys and puts the model's values back. Each decision and reopen adds a change-log line (`command` `review` or `review-undo`) with ids, the run time, the decision, who decided and the types, never a Summary line or a Span.
- `scene` (ADR 0005 (o), since 2026-12-03): true for a Scene, a `memory` whose Span the code built from two anchors; an Item stored before has no key and reads as false. `dropped.scene_anchor` counts Scenes whose anchors were not found, `dropped.in_scene` Items inside a Scene. Only the `scenes` prompt makes Scenes; the default prompt is still `notes`.
- Todo pass (ADR 0008, T1): an added Todo has `todo_pass: {prompt, model, reasoning}` (`m4-todo-span-child`, `glm-5.3`, `low`); `notes2` Items have no such key. `items_run.todo_pass` holds the pass result: `created_at`, `prompt`, `prompt_sha256`, `model`, `reasoning`, `temperature`, `name_list`, `text_quality` (the top-level `text_quality` stays the `notes2` value), `added` and `dropped` (the `notes2` counts plus `non_todo_or_inexact` and `already_present`). `processing.todo_pass = "retry"` is the retry mark: the Record is in the Todo pass, but its Items have no pass result (a failed pass, a local answer, or a cloud run with the pass switch off). It is valid only with `items` `done` or `retry_cloud` and without `items_local`; `va local` removes it. No schema bump. The change-log line of an Items write adds `todo_pass` (`added`, `dropped`) or `"retry"`. The re-run (`va items --todo-rerun`, T2) adds `todo_rerun` (`add-only` or `full re-run`) to that line. Add-only keeps `derived_items` and the `items_run` keys as they were, adds `items_run.todo_pass` and the pass Todos after the highest Item id, or sets the mark when the pass fails. A full re-run writes a new `notes2` `items_run` as `va items` does.
- `<State root>/items.toml` (strict keys and types): `cloud = false` (default; no command flag turns it on), `cloud_model`, `reasoning`, `local_model`, `ollama_host`, `timeout_seconds`, `todo_pass = false` (default; sends only with `cloud = true`; model, reasoning and prompt are fixed in code). With `cloud = true` a missing key file `<State root>/privatemode.key` or one with group or other bits stops the run before any send.
- `<State root>/cloud-sends.jsonl` (mode 600): one line per cloud attempt, also a failed one (a Record with the Todo pass has two: `notes2` and `glm-5.3` `low`): `at`, `record`, `model`, `reasoning`, `tokens_in`, `tokens_out`, `attestation`, `error`. Never text.

Examples deliberately contain placeholders and are NOT valid fixture records. Actual `examples/record_example.json` is a valid synthetic example. Ensure timestamps use offset-aware ISO-8601 where known; `recorded_at` cannot automatically equal `imported_at`. Preserve `file_mtime_raw` and original timestamp metadata. Re-transcription must create a new version; correction must not overwrite raw text. Avoid uncontrolled schemas that cannot be migrated.

## Processing pipeline and resilience

1. Select import directory; enumerate supported audio only. Never recurse into arbitrary paths without a bounded, documented policy.
2. Compute SHA-256; copy to staging within archive filesystem; verify; atomic promote; record provenance via atomic JSON write. Protect concurrency with a single-writer lock and recover safely after interruptions.
3. If remote backup configured, send raw originals + record metadata to encrypted restic repository **before** optional heavyweight ASR. If backup fails, show **NOT REMOTELY PROTECTED** and retain originals. Never make unbacked-up status look successful.
4. Transcribe locally; mark exceptions in per-record processing state; keep audio accessible regardless.
5. Rebuild derived index and note projections; user reviews task candidates/quotes/insights.
6. Independently verify backup restores. Snapshots are not a substitute for a tested recovery key and restoration.

**Failure states must be explicit:** imported-unprotected, remote-backed-up, transcription-pending, transcription-failed, ready-for-review. Preserve source despite all errors. Don't retry destructively; make operations idempotent.

## Privacy boundaries

- Archive, audio, transcripts and private indexes stay on user-owned PC; encrypted pCloud restic backup is an explicitly chosen exception.
- No automatic telemetry, network inference, cloud coding-agent data sharing, phone vendor speech recognition or passive microphone capture.
- Cloud LLM, even with 'confidential inference', requires separate explicit review of exactly which text would leave and provider policy/attestation. Do not implement in v0.
- UpCloud relay, if built later, only stores client-encrypted incoming blobs and routing metadata. Encryption must occur on trusted device before upload; normal HTTPS or server-managed disk encryption is not enough. Syncthing untrusted-device encryption is a *beta/test option*, not assumed production-ready. Ensure queue IDs, retry, end-to-end acknowledgements, TTL/retention and privacy of metadata.
- Home machine currently has Windows 11 / WSL2; WSL is not a privacy sandbox. Do not automatically enable SMB shares, public HTTP bind, port forwarding or firewall exceptions.

## Data authority and independence

Original bytes + portable records are canonical. SQLite FTS, HTML UI, Markdown notes and canvases are generated/rebuildable representations unless a later explicit specification assigns a field (like accepted links, correction or user canvas layout) to durable records. SQLite may store transient operational state, but not be the sole authority for irreplaceable user changes. A robust export must preserve the fact that AI proposed a relationship separately from the user accepting it.

**Data model decision for M0:** choose JSON sidecars as machine-oriented canonical metadata (well-supported standard; easy atomic updates), with exported Markdown for Obsidian. This is a working choice, not a dogma; revisit only if a concrete migration/round-trip test demonstrates a simpler durable alternative. Do not build dual writable masters.
