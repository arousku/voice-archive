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
  "schema_version": 1,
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
  "processing": {"preservation": "local-only", "transcription": "pending"}
}
```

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
