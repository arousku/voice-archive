# Audio is removed only after a Verified transcript

Most recordings are short reminders, and the owner does not want to keep their audio forever. Records and their transcripts are permanent, and no command deletes a Record. An Original that the owner marks Kept is never removed. Any other Original may be removed only when both conditions are true: the owner confirmed a Verified transcript of it, with a date and a method label (`listened`, `skimmed` or `no-speech`), and a remote snapshot holds both the Original and that Verified transcript. A machine transcript alone never permits removal, because ASR errors would then become the only evidence. A recording that the owner never confirms keeps its audio.

## Consequences

- **Not built yet.** M1 builds no removal and no Kept selection. Removal is a separate slice after M2, with its own grilling: automatic or manual removal, the time the owner gets to select Kept, Timeline copies, and remote retention (`forget`/`prune`) so that removed audio also leaves pCloud.
- The method label states how sure the check was. `no-speech` means the owner played only the parts that speech detection marked; quiet speech may be missed. Long recordings with no speech get a speech map instead of a full listen (M2 or later).
- The Record of a removed Original stays, with its SHA-256, so import skips the same bytes when the recorder still holds the file. A noise-only Record is about 1 KB and hidden in views.
- Raw ASR text and each correction stay as separate history in the Record.
- This reverses "Never move/delete originals" (risk #1 in `docs/05_DECISIONS_AND_RISKS.md`). The AGENTS.md rule "Keep original audio authoritative" must be aligned with this ADR in the removal slice.
