# Voice Archive

A private, local-first archive of short voice recordings. It keeps the original audio, finds it again, and surfaces possible actions.

## Language

**Original**:
The audio bytes of one recording, exactly as imported. Never changed or deleted by the archive.
_Avoid_: Source file, raw file, master

**Record**:
The one portable description of one unique Original, identified by its SHA-256. It holds all provenance, transcripts and corrections for that Original.
_Avoid_: Recording, entry, item

**Sidecar**:
The JSON file that stores a Record on disk.
_Avoid_: Metadata file, manifest

**Import occurrence**:
One event of importing an Original from a source file. A Record lists many occurrences when the same bytes arrive more than once.
_Avoid_: Source, import, copy

### Time

**Recorded time** (`recorded_at`):
When the audio was made, with a status and a basis. It stays unknown until the recorder clock is trusted.
_Avoid_: Created date, timestamp

**Imported time** (`imported_at`):
When an Import occurrence was copied into the archive. It is never used as Recorded time.
_Avoid_: Added date

**Event time** (`event_at`):
When the thing described in the audio happened or will happen. It is never inferred from Imported time.
_Avoid_: Date, due date

### Locations

**Archive root**:
The folder outside the repository and outside sync folders that holds Originals and Records.
_Avoid_: Vault, library

**State root**:
The separate folder for logs, indexes and config. It holds nothing irreplaceable.
_Avoid_: Cache, data dir
