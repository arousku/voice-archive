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

**Name list**:
The words the family uses for one specific person, place or thing (a first name, an app, mummi, vaari), each with a short note on who or what it is. Private, like the recordings.
_Avoid_: Glossary, dictionary, vocabulary, hotwords, contacts

**Record**:
The one portable description of one unique Original, identified by its SHA-256. It holds all provenance, transcripts and corrections for that Original.
_Avoid_: Recording, entry. A Record is never an Item (see Items).

**Sidecar**:
The JSON file that stores a Record on disk.
_Avoid_: Metadata file, manifest

**Label**:
One item written down for a clip of the labelled test: a memory, a todo or a memo, with its fields. It lives in `<Archive root>/labels/` (ADR 0005). Since ADR 0005 (u), the agent writes Labels from the newest Transcription, blind to the Items (docs/labelling-guide.md); they measure extraction from machine text, not what the audio holds. The owner's Labels from the audio are parked.
_Avoid_: Annotation, ground truth

**Round**:
One sample of the labelled test with its Labels. Round 1 (30 clips: 10 development, 20 test) is now the Tuning clips. Round 2 (19 test clips) is the Holdout.

**Tuning clips**:
The clips on which a trial variant (prompt, guard, model) is chosen.
_Avoid_: Cohort, training set

**Holdout**:
The clips on which a chosen variant runs once. A change to the variant after that run makes them Tuning clips, and new Holdout clips are then needed.
_Avoid_: Validation set, test set (alone)

**Import occurrence**:
One event of importing an Original from a source file. A Record lists many occurrences when the same bytes arrive more than once.
_Avoid_: Source, import, copy

**WER**:
The share of the words in the newest Correction of a Record that one ASR run got wrong. Each wrong, missing or extra word counts once, and the count is divided by the number of words in the Correction. Strict WER counts case and punctuation; normalised WER ignores case and punctuation at word ends; neither changes colloquial words to standard Finnish.
_Avoid_: Accuracy, error rate (alone), score (alone)

### Items

**Item**:
One thing a model suggests from the text of a Record: a Memory, a Todo or a Memo, with a Summary line as its main point, a Span, an unsure flag (set by the model) and a decision (open, accepted, edited or dismissed) with who made it: the owner or the agent (ADR 0007). It is a suggestion, never a fact. An agent decision is also a suggestion; it is never the owner's judgement. Made by `va items` (ADR 0006): stored in the Record's `derived_items`, with the run in `items_run`.
_Avoid_: Candidate, annotation, task (alone)

**Memory**:
An Item type: a short account of something that happened. One account is one Memory, however many sentences it has. A child note is a tag on a Memory, not a type.
_Avoid_: Child note (as a type), event

**Todo**:
An Item type: something the speaker intends or must do later. A present action or a wish of the moment is not a Todo.
_Avoid_: Task, reminder

**Todo pass**:
A second model chat on the text of a Record, after the Items, that looks for Todos only. Each new Todo it finds becomes an Item.
_Avoid_: Task pass, second run

**Memo**:
An Item type: a thought, an idea or a note the speaker wants to keep.
_Avoid_: Thought, note

**Span**:
The piece of machine text an Item comes from, shown exactly as it is in the Transcription or Correction. It is never a verified quotation.
_Avoid_: Quote, excerpt

**Scene**:
A passage of a Record where an adult mostly speaks to a child. With the `scenes` prompt (ADR 0005 (o), on trial) it becomes one Memory: the model gives the first and the last words, and the code builds the Span between them. Items inside a Scene are dropped.
_Avoid_: Child note, child clip

**Summary line**:
One machine-written line in English for one Item, with no subject: the speaker is left out. A name, date, number, time or family word in it must also be in its Span; if not, the line is dropped and the Span is shown. Part of an Item again since 2026-12-01 (it was removed on 2026-11-30).
_Avoid_: Description, caption

**Gist**:
A short machine-written list of the topics of a whole Record, checked in the same way against the whole text. It states no actions; it helps to choose which clip to hear. Shown for a Record again since 2026-12-01 (it was removed on 2026-11-30).
_Avoid_: Summary (alone), abstract

**Quality gate**:
A check in code on the numbers of a Transcription that decides **Unclear** before any model runs. It does not apply to a Correction, which is the owner's own text.
_Avoid_: Filter, threshold

**Unclear**:
The state of a Record whose text the quality gate or the model refuses to summarise. The tool shows "text unclear, please listen" and gives the audio link.
_Avoid_: Bad, garbled, low quality

**Listen line**:
The line shown for an Unclear Record: listen to the clip, with the audio link. (Until 2026-12-01 it was shown for every Record without a Correction.)
_Avoid_: Gist

**Growth log**:
Every Memory with the `child` tag, in time order, each with its Summary line and audio link. The order uses the Event time when the text gives it, else the Recorded time, and then the entry says so.
_Avoid_: Timeline (that is the folder of playable files), diary

**Todo list**:
All Todos as one list, each with its Summary line, Span and audio link. The goal is an automatic list: in the finished tool a Todo goes in without the owner's accept. Trial runs do not write to it.
_Avoid_: Task list, reminders

**Stale**:
An open Item that came from a text version a newer Correction has replaced. An accepted or edited Item is never Stale.
_Avoid_: Outdated, expired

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
