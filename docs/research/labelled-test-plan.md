# Labelled test plan (M3 labels, M4 gate)

Decisions: docs/adr/0005-task-extraction-and-labelled-test.md. This file is the working plan.

## Questions
1. Is the transcript good enough to find a known moment (M3)? 2. Do rules find real tasks and child notes with few false ones (M4)? 3. Does a local model add enough to be worth it (M4)?

## Steps
1. **Slice a: sampling script.** Reads Record metadata only (duration, language, device, noise proxy). Seeded random pick per group, shortest first, up to 2 hours of audio. Prints ids. 10 development, 20 test, 5 without items (the owner confirms those while listening).
2. **Labelling guide (one page, with the owner).** Task and thought rules, due date rule, child note tags, how to write key words.
3. **Slice b: labels format and validator.** JSONL in `<Archive root>/labels/`, mode 600. Fields per item: record id, type, start and end time, due date as said, explicit or vague, key words, tag (child notes). Validator prints counts and errors, no text.
4. **Owner labels** the 30 clips from the audio. The 20 test clips are not used to write rules.
5. **Slice c: scoring tool.** Counts and ids only. Retrieval: first-5-letter key word hit, per language. Extraction: recall, precision, wrong or silent due dates, per type. A hit needs a time overlap of at least 50%.
6. **Run** rules, then Gemma 3 12B, Qwen3-14B and the hybrid on the same clips, with the guard. The owner rates every summary line: faithful, changes the meaning, or wrong. The owner times the review.

## Proposed pass marks (the owner decides)
Key word hit 85%. Explicit task recall 70%. Precision 50%. Zero silent wrong due dates. Summary lines 90% faithful and zero changed dates or names. Child notes: after the first labels.

## Decision rule
Rules pass: stop. Rules fail and a model clearly helps: consider it. Nothing passes: keep search plus manual review, and quoted spans without summary lines.

## Privacy
Scoring output and logs hold counts and ids only. No transcript or label text goes into agent sessions. Labels stay in the Archive root.
