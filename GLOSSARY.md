# Voice Archive

A private, local-first archive of short voice recordings. It keeps the original audio, finds it again, and surfaces possible actions.

## Language

**Original**:
The audio bytes of one recording, exactly as imported. Never changed by the archive. Removed only under ADR 0002, after a Verified transcript; removal is not built yet.
_Avoid_: Source file, raw file, master

**Kept**:
An Original that the owner selected to keep. It is never removed. Not built yet (ADR 0002).
_Avoid_: Starred, favourite, saved

**Verified transcript**:
A transcript that the owner confirmed against the audio, with the date and a method label (`listened`, `skimmed` or `no-speech`). The label states how sure the check was. Raw ASR text and each correction stay as separate history.
_Avoid_: Final transcript, correct transcript, quote

**Transcription**:
One ASR run's raw output for one Original, with model and settings. A machine caption, never a quote.
_Avoid_: transcript (alone), result, ASR text

**Correction**:
The owner's full replacement text, based on one Transcription or one earlier Correction. It is not a Verified transcript.
_Avoid_: edit, fix, final

**Record**:
The one portable description of one unique Original, identified by its SHA-256. It holds all provenance, transcripts and corrections for that Original.
_Avoid_: Recording, entry, item

**Sidecar**:
The JSON file that stores a Record on disk.
_Avoid_: Metadata file, manifest

**Label**:
One thing the owner wrote down while listening to a clip of the labelled test: a task, a thought or a child note, with its fields. A Label comes from the audio, never from the transcript, and lives in `<Archive root>/labels/` (ADR 0005).
_Avoid_: Annotation, ground truth

**Import occurrence**:
One event of importing an Original from a source file. A Record lists many occurrences when the same bytes arrive more than once.
_Avoid_: Source, import, copy

### Time

**Recorded time** (`recorded_at`):
When the recording started, with a status and a basis. Before a Clock check it is only a candidate with status `unverified`; a candidate may still be used to order recordings.
_Avoid_: Created date, timestamp, end time

**End time**:
When the recording stopped. It is a cross-check for Recorded time and gives the length; it is never used as Recorded time.
_Avoid_: Modified time

**Clock check**:
A manual confirmation, for one device, that its clock matched real time on a stated date, and which UTC offset the clock was running on. The offset belongs to the device clock, not to a place or a time-zone rule. A clock change (summer/winter time, reset, battery swap) ends the trust it gives.
_Avoid_: Calibration, sync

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

**Timeline**:
A folder of playable files, ordered by Recorded time, usable with only a file manager and a media player. It is a supported, always-available view; it is never an Original and can be rebuilt at any time.
_Avoid_: Export, library, playlist

**State root**:
The separate folder for logs, indexes and config. It holds nothing irreplaceable.
_Avoid_: Cache, data dir

### Backup

**Snapshot**:
One encrypted restic copy of the Archive root at one point in time, without `.staging/` and `.lock` (ADR 0003).
_Avoid_: Sync, mirror, upload

**Recovery kit**:
What a new PC needs to restore: the restic password, the remote name, the restore steps and the pCloud account. Kept in Bitwarden, never in pCloud.
_Avoid_: Keys, credentials
