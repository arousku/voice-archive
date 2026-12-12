# Task and child-note extraction, labelled test, sync chain (M3-M4 design)

Design only. No code is built by this ADR. The owner approved it on 2026-11-19 after a grilling (Q1-Q45, all recommendations accepted except the changes named below). AGENTS.md rules stand: no remote LLM, no cloud text without the owner seeing the exact text, no auto-created deadlines, all AI output is a suggestion with provenance.

## Goals

1. An extracted to-do list (exact need). 2. A growth timeline of the child from everyday notes (shape not yet known). 3. As automatic as possible from the Kodak to a place the owner can read on the phone.

## Decisions

- **One derived store.** Extraction writes items (task, thought, child note) to one rebuildable store. Each item has a type, a span, the time, a certainty, the owner's decision and a link to the Record. Views (list, timeline, later maps) are generated from it and are never the source. A dismissed item stays dismissed after a rerun. Duplicates across clips are shown separately with a "similar to" note.
- **Tasks and thoughts.** A task is an explicit commitment or request. A vague idea is a thought. In review the owner can promote a thought to a task and back; the tool never promotes alone. A due date is kept only when said; a computed date ("on Friday") shows the phrase, is flagged "computed from recording time", and is dropped when the recorded time is not trusted.
- **Candidate parts.** A short passive summary line in the clip's language, the quoted span, the audio link at that time, a "machine text" flag, and accept/dismiss/edit.
- **Summary line.** Made by a local model, marked machine-written. Guard: a name, date or number in the line must appear in the quoted span (names compared on the first 5 letters), else the line is dropped and the span is shown. Models to try on the labelled test, in order: Gemma 3 12B QAT, Qwen3-14B, a hybrid (the model only picks the span and the type, a template writes the line), then spans only. Evidence and gaps: docs/research/local-llm-task-lines.md (no source shows fi or cs quality for these models). Poro is not tried.
- **Child notes.** One type for daily notes and firsts; "milestone" is a flag. Tags start from: food, sleep, mood, kindergarten, health, words and skills, funny, other. The tool proposes actively; suggested notes show on the timeline as "suggested, not checked" and the owner confirms or dismisses them in bulk per day. A quote is "machine text" until corrected; nothing is called verified. The age axis needs `child.toml` in the Archive root (label, birth date; never in the repo). One child, with a `person` field on each note. An entry shows text, date and age, clip link, tag. No photos. A timeline layout is chosen by a throwaway prototype on synthetic data in the M3 vault pilot (3 layouts).
- **Labelled test.** One set for M3 and M4: 30 clips (10 development, 20 frozen test), 5 without items, up to 2 hours of audio, picked by a seeded script from metadata only (ids printed, no text). If fewer than 10 clips hold a child note, the owner names more. The owner labels from the audio, not the transcript: items with type, time span, due date as said, explicit or vague, 1-2 key words, and child notes with a tag. Labels live in `<Archive root>/labels/` (JSONL, mode 600, backed up; verify and import ignore the folder, checked 2026-11-18). The scoring tool prints counts and ids only. Scored first: tasks (key word hit by first 5 letters, recall, precision, wrong or silent due dates, review time) and child notes (find rate, false finds); a hit is a time overlap of at least 50%, type reported separately. Proposed pass marks (owner may change): key word hit 85%, explicit task recall 70%, precision 50%, zero silent wrong dates, summary lines 90% faithful with zero changed dates or names. Child-note pass marks wait for the first labels. Rules run first; a local model is compared only if the rules fail.
- **Chain.** `voice-archive sync` runs import, backup, transcribe and extract in order and continues where it stopped; a failed step is shown at the top of the output file. Later the same command starts by itself when the Kodak drive (D:) appears (Windows task calling WSL). It runs on the home PC only. The phone bridge (Kodak to phone to cloud) is a separate experiment: the Kodak-phone connection and background upload are unverified. Audio that passes through a cloud is encrypted first (rclone crypt); the crypt password goes into the recovery kit.
- **Output.** The tool writes `tasks.md` with a "Suggested" section; the owner pastes it into Google Keep by hand (a pipe to `clip.exe` is untested). The Keep API does not support personal accounts, so nothing is automated. The PC proposes types and tags and the owner corrects them there.

## Parked, not decided

Mind map, flowchart and graph views; Obsidian vs a local page; links between items; per-clip summaries; phone delivery and Syncthing; what a suggestion does on the phone.

## Order

1. Sampling script. 2. Labels format and validator. 3. Counts-only scoring tool. A one-page labelling guide is written with the owner first. Extraction slices wait for the labels and the owner's transcription run. M3 and M4 stay separate milestones with their own owner approval.

### Amendment 2026-11-21: labelled test and labelling tools (owner grilling Q1-Q16)

Evidence (counts only, no text): the owner read 16 different clips on `reading` pages. By length: up to 10 s, 6 of 6 clips have only the owner speaking (`solo`); 23 to 31 s, 1 of 4; over 50 s, 0 of 6. In all, 7 of 16 are `solo`. On the 7 `solo` clips the owner estimated about 85% of the words correct (range 60 to 100%); all are Finnish. Every clip with Czech was a `family` clip. Child speech and muffled speech failed. The sample is small. The `scene` label below checks it.

In this amendment "Event time" is the "due date as said" of the first part. It stays a phrase, never a computed date.

- **ASR misses and extraction misses are split by the scoring tool.** An item whose key word (first 5 letters) is missing from the transcript in the item's span is an ASR miss. An item whose key word is present but was not extracted is an extraction miss. The extraction pass marks count only items whose key word is in the transcript. The key word hit rate is reported on its own. There is no manual "usable" flag.
- **Fields.** Per item: `type` (task, thought, child note), `who` (`me`, `other`, `unclear`), start and end (not for clips up to 15 s), Event time as said, explicit or vague, 1 or 2 key words, and a tag (child notes). A request that someone else makes to the owner is a task with `who=other`. Per clip: `scene` (`solo`, `family`), `language` (`fi`, `cs`, `mixed`; the language really spoken), "no items", and "cannot judge" with a reason. A "cannot judge" clip stays out of the scores and is counted. Scoring is also reported per `who`, `scene` and `language`, and it counts the clips where the language the engine reported differs from `language`. The `who` counts show later whether speaker separation is worth building.
- **Child notes.** An adult says it about the child, or repeats the child's words. Raw child speech with no adult comment gets no label. The question is open again if the first labels show many child words that nobody repeats.
- **Sample.** 30 clips by length: up to 15 s (15), 15 to 60 s (10), over 60 s (5). Development and test (10 and 20) are split in the same proportions. The 5 no-item clips come from these groups; 2 of them from the noisiest group, with the mean `avg_logprob` of the segments as the proxy (a choice rule, not a quality claim). The sampling script writes `<Archive root>/labels/sample.jsonl` once (id, group, length group, seed), prints ids and counts only, and refuses to overwrite it without `--force`. If fewer than 10 `solo` clips are in the test set, the owner names more.
- **Spans.** On a clip up to 15 s the span is the whole clip, and a hit means the clip's item was found. On longer clips the 50% overlap rule stays.
- **Key words.** 1 or 2 content words as spoken, 5 letters or more. No names and no numbers (the guard checks those). A word under 5 letters must match exactly, so avoid it.
- **Pass marks.** The proposed marks stay proposals. The owner labels the 10 development clips first. The final marks are set from those results and written down before anyone scores the 20 test clips.
- **Labelling tool.** `voice-archive label` (no arguments) opens a local page in the owner's browser. The page has the audio player and the form in one window, a "mark time" button, and no transcript text. The tool opens the next unlabelled clip of the frozen sample. The start page lists the 30 clips with their status and counts per group, without text. Each Save appends to `<Archive root>/labels/` (JSONL, mode 600); the newest state counts, so a change or a deleted item loses nothing. The server binds to `127.0.0.1`, uses a random port and a secret token in the URL, and runs only while the command runs; it serves the Originals read-only after a hash check, for the sampled clips only. Why a server (AGENTS.md asks): a terminal menu cannot play the audio in the same window and makes the owner copy paths, and the owner finds sporadic terminal sessions hard. The risk to test first: a Windows browser must reach `localhost` of WSL2.
- **Launcher.** `scripts/va` (installed with a symbolic link in `~/.local/bin`) activates the venv, sets the Archive root and runs the command given. `va help` lists the few commands the owner uses.
- **M3 approval and order.** The owner approved M3 on 2026-11-21 for the labelled-test tools only, on branch `m3-labels`: 1 `va`, 2 sampling script and frozen file, 3 label format and validator, 4 label page, 5 scoring tool. No extraction code is built. Extraction slices need the labels and a new approval. `m2-7-reading` merges into `main` after the owner's first successful `reading` run.
- **Not changed.** D-03 and AGENTS.md stand: no cloud transcription. A fictional test recording (fi and cs mixed, no private content) for a local-versus-hosted comparison is parked as an idea; the owner has not decided it.
- **Order, first part.** The one-page guide is `docs/labelling-guide.md`.

### Amendment 2026-11-29: Name list in the LLM prompt (names part 2; owner grilling Q1-Q9)

Question: with the Name list in the local LLM prompt, do the gist and the items name people right, without new false names? The proper-noun grilling (LOG 2026-11-28) already decided: the LLM gets `word: note`, only the local Ollama gets it, the prompt keeps list words as written, tuning clips only, items only from a Correction.

- **Change of an earlier decision.** Proper-noun grilling Q5 said "the Summary-line guard and the reading pages do not change". Q6 below changes the guard part, for a run with `--name-list` only. The reading pages do not change.
- **Tuning clips (Q1).** rec-10056c146610932a, rec-2395563207abf5cb, rec-7b49524ee1f75b8b, rec-c5690ef004b062f9, plus rec-295756ad1464bf1e, rec-a87a637765a84f79 and rec-a6921f8b5eb07d72 after the owner corrects them. Target: at least 3 tuning clips with names, 10 spoken mentions and 3 different list words. The holdout clips stay out.
- **Entries sent (Q2).** Only the entries whose word occurs in the clip's text. A clip with no match gets the same prompt as with the list off.
- **Model (Q3).** It writes the name as the list spells it, uses the note only to understand who or what it is, copies no fact from the note, adds no name that is not in the Span (gist: in the text), and never replaces another word with a list name. A name that the ASR got wrong stays wrong in a machine-text gist.
- **Base prompt (Q4).** `grouped`, qwen3:14b, thinking off; list off against list on.
- **Match rule (Q5).** A text word is a form of a list word when it starts with it, or with the list word after its last `kk`, `pp` or `tt` became one letter (Pekka, Pekan). The longest match wins. Other stem changes (Czech endings) get no code rule: the owner adds the form as one more list line. The `benchmark` name count does not use this rule.
- **Guard (Q6, and the plan approval).** A list word anywhere in a summary or gist line, in any case, needs a form of it in the Span (gist: in the text). In the English line only the whole word counts as a list word, so a short list word does not match inside common words. Other names keep the 5-letter rule. The guard uses the list with the list off and on.
- **Name error (Q7), counted by the owner** in the gist and each summary line, dropped lines included: a name translated or turned into a common word; the wrong person or a person who is not there; "a child" or "someone" where the text says the name; a wrong spelling. A line that rightly needs no name counts nothing.
- **Gain and stop rule (Q8, fixed before the run).** The list stays in the prompt only if, over all tuning clips, all three are true: (1) list on has at least 3 fewer name errors than list off; (2) list on writes no name that is not in its source, also not in a dropped line; (3) the number of items that the owner would keep falls by no more than 1. If one fails, the list in the prompt is closed. If list off has fewer than 3 errors, it cannot pass. No prompt wording change and second run to pass. A pass makes `grouped` plus the list the holdout candidate.
- **Run and output (Q9).** `--name-list on,off`, each clip once per prompt. Terminal: ids and counts only; an Ollama error body is not printed. Gist and summary lines (dropped ones marked), Spans and guard messages go to a new mode-600 file in `<State root>/summary-trials/` (mode 700), never over an older one; no prompt, note or list in it. Without `--name-list` the trial writes nothing, as before. The Archive root is never written.
- **Known gaps.** An inflected or lower-case form of a list word that is not the whole word passes in an English line. With an extra list line for a stem change, a summary that uses the base form instead is dropped. The guard does not check the summary of an item whose Span is not in the text; the report shows that line as dropped, and the terminal counts it only under span not in text. It cannot see a wrong person when both names are in the Span, or a translation such as "grandma".
- **Result (2026-11-29, owner run).** Name errors: list off 2, list on 0. Names not in their source: 0 and 0. Rule (1) needs at least 3 fewer, so it fails: **the Name list in the prompt is closed**; it is not part of the holdout candidate. `--name-list` stays as a test option, off by default.

### Amendment 2026-11-29: voice of gist and summary lines, untrue statements (owner grilling Q1-Q14)

Status: design approved in the grilling; plan approved 2026-11-30 and built the same day (prompt `notes`, family-word guard on every prompt, `--prompt grouped,notes`). Tuning run and count done 2026-11-30: `notes` passes (Result below). Holdout failed 2026-11-30; the summary line and the gist are no longer part of an Item (amendment 2026-11-30, slice C, below).

Evidence (owner, kinds only): (1) a summary line linked a real event to the wrong place; (2) the gist gave one person's reaction to a different family member, with the Name list off and on. Some tuning clips have two or more speakers. The model gets no speaker information. The `a2b` and `grouped` prompts never asked for a passive voice; the model chose it.

- **Replaces "a short passive summary line in the clip's language"** (Candidate parts). A summary line is a short English line. English only was decided on 2026-11-22, so slice C has nothing more to change here. Passive is no longer asked for.
- **Voice (Q5).** No subject, like a diary note. The speaker is left out. When the text says that another person did something, the line names that person. First person was rejected: the model cannot tell speakers apart, so it can turn another person's words into the owner's.
- **He and she (Q6).** Finnish *hän* has no gender. The prompt asks for the text's own word for a person, not a guessed *he* or *she*. No code check.
- **Gist form (Q10).** A short list of topics, not a sentence. It is a pointer to choose which clip to hear. It states no actions.
- **Family words in code (Q7).** A family word (wife, husband, child, mother, grandmother and so on) in a summary or gist line needs a Finnish or Czech form in the Span (gist: the text). If not, the line is dropped and the Span is shown.
- **Prompt rules (Q8).** Who did something is said only when the text says who. A place or a reason is joined to an event only when the text joins them.
- **No second model call (Q9)** that checks lines against the text.
- **Base and run (Q4, Q14).** The new variant is built on `grouped` (qwen3:14b, thinking off), without the Name list. One command runs both prompts over the 7 tuning clips; the terminal shows counts and ids only, the lines go to one private report. The holdout clips stay out.
- **Count (Q11).** Per prompt the owner counts (a) gists and summary lines with at least one untrue statement, dropped lines included, and (b) the items the owner would keep. The code counts lines with "I", "we" or "the speaker".
- **Baseline first.** Before any new run, the owner counts (a) in the list-off parts of the 2026-11-29 report and the number goes into docs/LOG.md. The `grouped` part of the new run is a repeat check (last run: 10 items, rec-a6921f8b5eb07d72 unclear). A difference is reported before anyone judges. Rule (1) still uses the counted baseline; a repeat that differs by more than 1 item on a clip stops the judging until the owner decides.
- **Gain and stop rule (Q12, fixed before the run).** The variant becomes the holdout candidate only if all are true over the 7 clips: (1) at least 2 fewer untrue lines than the baseline; (2) at most 1 line with "I", "we" or "the speaker"; (3) the items the owner would keep fall by at most 1 against the `grouped` part of the same run; (4) the owner prefers its voice. One wording, one run: a failure gets no edit and second run. With a baseline below 2, rule (1) cannot pass. With a baseline of 2, it asks for no untrue line.
- **Does the gist stay (Q13).** Only if at most 1 gist of the new variant is untrue. Otherwise slice C removes the gist, and machine text gets the listen line only. Corrections are the best case; machine text will be worse.
- **Known gaps.** The family check cannot see a swap between two members who are both in the text. It drops a right line when the text uses only a person's name. No code checks tense, links between events or common nouns. The first word of a line is still not checked as a name, and note-style lines may start with a name more often. A topic list can name a wrong topic.
- **Count standard (owner, 2026-11-30, before the verdict).** A line that gives an action to the wrong person, or merges two speakers into one actor, is untrue (as in the baseline). A line that only leaves out who did what, or fits two readings, is not. A misspelled name alone is not untrue. "Keep" means the owner would accept the item exactly as it is.
- **Result (2026-11-30, owner count).** Repeat check: all 7 clips equal. (1) untrue lines 4 (1 gist, 3 summaries) against 13: pass. (2) voice lines 0: pass. (3) keep `notes` 9, `grouped` 3: pass. (4) owner prefers `notes`: pass. Gist: 1 untrue, so it **stays** (Q13). **`notes` is the holdout candidate.** Also seen: 1 guessed *she* in a `notes` line (true by luck; the Q6 prompt rule was not followed); speaker merges in both prompts (no speaker information).
- **Holdout result (2026-11-30, owner count; rule fixed after the run, before the count, see LOG).** Clips passed 0 of 5 (item count right on 2; no clip without an untrue line): **the holdout fails**. Untrue gists 2 of 5, so under Q13 **the gist is removed in slice C**; machine text gets the listen line only. Untrue summary lines 8 of 9; kept items 1 of 10. Most errors are translations of colloquial Finnish into English (wrong noun, word-for-word verb, idiom, case ending, hope as fact). This count was agent-assisted (translation and nuance note per line), the tuning count was not, so the untrue counts are not directly comparable. `notes` gets no more tuning on these clips; the counts are input to the remote ceiling test decision. Guard gap: the span check is case-sensitive, so a span whose first word the model capitalised is flagged "not in the text" (fix in slice C).
- **After the holdout (owner grilling 2026-11-30, LOG).** Remote ceiling test deferred. An item shows its type and its span as main text. One Finnish summary trial (`notes_fi`, 7 tuning clips, the owner counts alone): at most 1 untrue Finnish line and the owner prefers them, else items show type and span only. Rule fixed before the run; one wording, one run.
- **Finnish trial result (2026-11-30, owner count in chat).** Untrue Finnish lines 2 of 12; the owner does not prefer them (poor Finnish, wrong case endings, copies of the span). Both rules fail: **an item shows its type and span only**; slice C writes no machine summary line and no gist.

### Amendment 2026-11-30: slice C, items show type and span only (owner grilling Q1-Q12)

Source: the slice C grilling on 2026-11-30 (docs/LOG.md, "Slice C grilling"; the owner said yes to all of Q1-Q12). It follows the holdout result, the grilling after the holdout and the Finnish trial result above. The base text and the older amendments stay as written. This amendment names each part that it replaces.

Settled decisions:

- **Type and span only.** An Item shows its type, its Span and an unsure flag. It has no summary line and no gist (Finnish trial result).
- **Machine text.** A Transcription gets the Listen line only, with the audio link. No model runs on it (Q7).
- **Items only from a Correction** (2026-11-22 decision below, Q7).
- **Proposals.** Every Item is a proposal until the owner accepts it. Extra Items stay proposals. Slice C changes no prompt for them (grilling after the holdout, point 3).
- **A question is never a Todo.** The code check that flags a Todo whose Span has a question mark stays (slice A4, 2026-11-22; Q3).
- **Span check.** The check that a Span is in the text becomes case-insensitive (holdout guard gap; Q3, Q9).
- **Remote ceiling test deferred**, not rejected. Reopen it after slice C if the owner misses English lines (grilling after the holdout, point 1). AGENTS.md privacy defaults stand.
- **Name spelling parked** (HANDOFF open gaps; grilling after the holdout, point 4).

Grilling answers (LOG 2026-11-30):

- **Q1.** The slice C build changes `scripts/summary_trial.py` and docs only. Accept and Stale go into this ADR as design only. Their code waits for the labels and a new approval.
- **Q2.** The schema keeps `gist` and `summary`: the prompt shape changes which items the model picks (`notes` gave 12 items, `grouped` 10). The default run ignores them: not shown, not counted, not written.
- **Q3.** `notes` becomes the default prompt. Guards, variants (`a2b`, `grouped`, `notes_fi`), `--name-list`, `--prompt a,b`, `count_voice.py` and `count_finnish.py` stay unchanged as test options. The question-todo check and the span check (now case-insensitive) still run.
- **Q4.** Three Item types: Memory, Todo, Memo (GLOSSARY). An `other` answer shows as "other: <label>" and counts as a type error in the labelled test. GLOSSARY has no Other.
- **Q5.** "Certainty" becomes "an unsure flag (set by the model)", shown next to the type.
- **Q6.** Label types change to memory, todo, memo. A child note is a `child` tag on a Memory (existing tags). `who` and the other label fields stay.
- **Q7.** The default run on a Transcription calls no model. It prints the Listen line and the audio link. Items come only from a Correction.
- **Q8. Accept (design).** The owner can accept, change the type, or dismiss. "Edited" means that the owner changed the type. The tool never changes a type. A name fix and an owner note are parked. A dismissed Item stays dismissed.
- **Q9. Stale (design).** A rerun on a newer Correction gives new open Items. Stale Items show as a separate group with a count. The owner dismisses them in bulk or one by one. An old decision moves to a new Item only on an exact type and span match (case-insensitive, whitespace squashed) in the new text. An accepted Item whose span is not in the newest text shows "span not in the newest text".
- **Q10.** The base text and the older amendments stay unchanged. This amendment names each replaced part and copies the 2026-11-22 decision word for word, with the gist clause marked as replaced.
- **Q11-Q12.** GLOSSARY changed in the grilling session: Item has no Summary line; Summary line and Gist are marked "trial test option only"; new term Listen line.

Owner answers in the plan session (2026-11-30, three gaps found while writing this amendment):

- **Default run.** Only a run without `--prompt` gets the new output. Any explicit `--prompt`, also `--prompt notes`, keeps the output of today: gist, lines, guard messages, and a model call on a Transcription.
- **Label words.** Slice C changes the GLOSSARY "Label" entry to the new types. `docs/labelling-guide.md` and the wording of the proposed pass marks wait for M3 slice 3 (label format, parked). Open gap below.
- **Gap 3.** "One derived store" and the base "Child notes" part are also named as replaced parts below.

The 2026-11-22 decision (HANDOFF, owner-confirmed), copied word for word:

> 2026-11-22 (goes into ADR 0005 in slice C): machine text gets the gist (a pointer, labelled machine-written) and the listen line; items only from a Correction; one account is one Memory (GLOSSARY); every Item is a proposal until accepted, no auto todo list yet (reopen after todo precision on machine text is measured; a future auto list shows the span, not the English summary); no remote LLM and no cloud ASR (AGENTS.md privacy defaults) until a written decision.

**Replaced on 2026-11-30:** the clause "machine text gets the gist (a pointer, labelled machine-written) and the listen line". Machine text now gets the Listen line only (holdout result, Q13 of the voice amendment; Q7). The other clauses stand.

Replaced parts:

- **"Tasks and thoughts"** (base text): the type names task and thought. The types are Memory, Todo and Memo (Q4). "The owner can promote a thought to a task and back" becomes "the owner can change the type"; the tool never changes a type (Q8). The due-date rules in that part are not changed by this amendment.
- **"Candidate parts"** (base text, changed 2026-11-29): the summary line. An Item has none. Accept/dismiss/edit becomes accept, change type, dismiss (Q8).
- **"Summary line"** (base text): the model list for the summary line (Gemma 3 12B QAT, Qwen3-14B, hybrid, spans only). No summary line is made for an Item, so the list does not apply. The line guard stays only as a trial test option.
- **Pass mark "summary lines 90% faithful with zero changed dates or names"** (base text, "Labelled test"): removed. The other proposed pass marks stay proposals.
- **2026-11-21 label types** ("Fields", `type`: task, thought, child note): memory, todo, memo. A child note is a `child` tag on a Memory (Q6). The other fields stay.
- **"One derived store"** (base text; follows from Q4 and Q5, not in the Q10 list; owner answer, gap 3): the types "(task, thought, child note)" become Memory, Todo and Memo, and "a certainty" becomes the unsure flag.
- **"Child notes"** (base text; follows from Q4 and Q6, not in the Q10 list; owner answer, gap 3): only the sentence "One type for daily notes and firsts". A child note is a `child` tag on a Memory. The rest of that part (milestone flag, tags, timeline, `child.toml`) stays.

Build (slice C): `scripts/summary_trial.py` and its tests only. Plan: `docs/plans/2026-11-30-slice-c.md`. No Item store, accept or Stale code.

Open gaps:

- `docs/labelling-guide.md`, the 2026-11-21 "Child notes" part and the proposed pass marks still use task, thought and child note ("explicit task recall", "child-note pass marks", "a task with `who=other`"). M3 slice 3 (label format, parked) updates them.
- No auto todo list until todo precision on machine text is measured (2026-11-22 decision).
- Remote ceiling test and name spelling: see above.

### Amendment 2026-12-01: items, summary lines and gist from machine text (owner grilling Q1-Q8)

Status: decided in the grilling (owner said yes to Q1-Q8; Q5 corrected by the owner). Design only: no product code yet. Evidence: LOG 2026-12-01. On the 9 corrected clips, `notes` summary lines from Whisper's standard-Finnish text were 16 of 21 true, against 1 of 9 on the colloquial Corrections (holdout). The 80% rule failed by one line. The owner accepts the result as enough to go on: the Span and the audio link stay as the check.

Replaced parts (the base text and older amendments stay unchanged):
- **Q7 of the 2026-11-30 amendment** ("the default run on a Transcription calls no model … Items come only from a Correction") and the 2026-11-22 clause "items only from a Correction": replaced. Items come from the newest text, machine text or a Correction. A Correction is optional.
- **2026-11-30 "the summary line and the gist are no longer part of an Item"**: replaced. An Item has a Summary line again (its main point, English, machine-written). A Record has a Gist again.
- **The 2026-11-22 clause "no auto todo list yet"**: the goal is now an automatic Todo list in the finished tool (no accept step). Trial runs do not write to it.

Decisions:
- **Q1.** An Item holds a Summary line as its main point, next to the Span and the audio time. The Gist comes back for a Record.
- **Q2.** Items, Summary lines and the Gist come from machine text too. The Listen line shows only for an Unclear Record. Every line stays marked machine-written.
- **Q3-Q4.** New term Growth log: every Memory with the `child` tag, in Event time order when the text gives a time (checked by code, for example yesterday = Recorded day minus 1), else in Recorded time order, and then the entry says so. "Timeline" stays the folder of playable files.
- **Q5.** Todo list: the goal is automatic (no accept). Trials do not write to it.
- **Q6-Q7.** First trial: Gemma 4 12B on the same Whisper text of the 9 clips with `notes`. Pass rule, fixed before the run: more than 76% of its summary lines true (qwen3:14b: 16 of 21) and no line changes a name or a date. The agent marks all lines; the owner confirms or changes only the non-true marks (as for qwen3:14b). One run, no prompt edit. A pass makes Gemma 4 the default model.
- **Q8 and shortlist.** Local models come before cloud, in this order. LLM: Gemma 4 12B; Gemma 4 26B-A4B; Qwen3.5-35B-A3B; Ministral 3 14B (low hope). The two MoE models need part of the model in RAM (WSL memory raised to about 12 of 16 GB; not tested). ASR: Aalto wav2vec2 X-Large Transformer 48L fi-471k; Aalto Conformer or E-Branchformer; Nemotron 3.5 Transcribe (RTX 3060 not in its GPU list; unsure). Each ASR trial uses the best LLM so far and the same rules (80% true, no name or date change). Cloud (for example Bedrock EU on text) only if the local list fails, and only after a written privacy decision (the 2026-11-22 rule stands). Sources: `docs/research/model-candidates-2026-12.md`, `docs/research/cloud-llm-and-asr-eu.md`.

### Amendment 2026-12-01 (b): one-off cloud ASR test with Azure AI Speech (APPROVED by the owner 2026-12-01)

Status: **approved by the owner on 2026-12-01 ("approved, go"), after reading the DPA facts below, including the gap.** Only this one-off test; the 2026-11-22 rule stands for everything else. Resource: free tier (F0), Sweden Central.

Proposal: send the audio of the 9 corrected clips (about 4 min) once to Azure AI Speech fast transcription, to learn whether a cloud ASR fixes the name and word errors that limit the summary lines (LOG 2026-12-01: with Sonnet, all errors left came from Whisper).
- Service: Azure AI Speech, fast transcription API 2025-10-15, locale fi-FI, resource in `swedencentral` (an EU region with fast transcription). Script: `scripts/azure_asr_trial.py` (needs `--send-audio`; key in `<State root>/azure-speech.key`, mode 600).
- Storage (Microsoft Learn, data-privacy page, read 2026-12-01): fast transcription "doesn't store audio input or transcription output after it returns the response"; "Processing stays in the Speech resource's region or data zone."
- Use (Microsoft Products and Services DPA, November 2026, read 2026-12-01): Microsoft processes Customer Data only "to provide" the service, and "will not use or otherwise process Customer Data ... for: (a) user profiling, (b) advertising or similar commercial purposes, or (c) market research ... or any other purpose". Business operations use only aggregated statistics, "without accessing or analyzing the content". **Gap:** "to provide" includes "enhancing ... efficacy, quality"; no page read says in plain words that Speech audio never trains a model. With no storage for fast transcription, the agent judges the risk low. The owner accepts or rejects this gap.
- Screening: the Speech data-privacy page names no abuse monitoring, content filter or human review (unlike Azure OpenAI). The DPA's only content clause: if Microsoft "becomes aware of apparent child sexual exploitation and abuse material", it may report it. Audio and transcription logging is off by default; the script does not turn it on.
- What leaves the machine: the owner's voice and any voice in the background of the 9 clips, and with `--phrase-list` the capitalised Name list words. The text answer comes back to a mode-600 file in the State root; nothing goes into a Record.
- One run, then the owner deletes the Speech resource and the key.

### Amendment 2026-12-01 (c): one-off cloud ASR test with Speechmatics (APPROVED by the owner 2026-12-01)

Status: **approved by the owner on 2026-12-01 ("approved adr 0005c"), after reading the facts and gaps below.** Only this one-off test; the 2026-11-22 rule stands for everything else.

Proposal: send the audio of the 9 corrected clips (about 4 min) once to Speechmatics batch transcription, as the Azure test (amendment (b)). Reason: Azure gave no WER gain; Speechmatics is the other EU cloud ASR in `docs/research/cloud-llm-and-asr-eu.md`.
- Service: Speechmatics Batch API v2, host `eu1.asr.api.speechmatics.com`, language `fi`, operating point `enhanced`, `additional_vocab` = capitalised Name list words (with `sounds_like` only where the owner gives forms). Script: `scripts/speechmatics_asr_trial.py` (needs `--send-audio`; key in `<State root>/speechmatics.key`, mode 600). Free plan: one-time $100 credit, no card (docs plans page).
- Region (docs authentication page, read 2026-12-01): EU1 "eu1.asr.api.speechmatics.com" is open to "All" customers; "Jobs are created in the region corresponding to the endpoint used." Regions page: "A region is the location where your audio is processed." **Gap:** no page says that batch storage stays in the EU. The privacy policy (section 6) says data "may be stored and processed in a location outside of the European Economic Area or United Kingdom".
- Retention (docs security-and-compliance page): "Batch. Audio files, transcripts, and job configuration are stored for 7 days, then deleted automatically. You can delete them sooner with the API." Delete-a-job page: "Delete a job and remove all associated resources." The script deletes each job (`DELETE /v2/jobs/{id}?force=true`) right after it reads the text, also after an error, and warns if the answer is not `deleted`. **Gap:** no page says whether backups or logs keep a copy after a delete.
- Training (Terms of Service 10.4): "Speechmatics will not use Your inputs, outputs or any other data for machine learning or model training purposes unless You opt in", "by enabling model training within Your portal workspace" (Model Training Addendum: a toggle in the Portal). Default: off. The owner leaves the toggle off.
- Screening and human review: no page names content screening, abuse monitoring or staff listening to audio. Privacy policy section 6: Personal Data "may be accessed and processed by authorised support personnel" in "the United Kingdom, the United States, Serbia and Mexico". **Gap:** no plain statement on human access to job audio.
- DPA for an individual: no standalone DPA page found (`/dpa` gives 404). The Terms of Service, accepted at sign-up, hold processor terms (section 7.1: "Speechmatics is a Processor acting on Your behalf"; 7.2 obligations; 9.2 deletion 7 days after the end of the subscription). The Trust Center (speechmatics.safebase.us) was not read. **Gap:** no signed DPA; the ToS section 7 is the only processor text.
- What leaves the machine: the owner's voice and any voice in the background of the 9 clips, the account e-mail, and the capitalised Name list words. The text answer comes back to a mode-600 file in the State root; nothing goes into a Record.
- Compared with Azure (b): weaker region promise (support access outside the EU, possible storage outside the EEA), up to 7 days of storage (shortened by the delete), clearer training default (off).
- One run, then the owner deletes the API key in the Portal and the agent deletes the local key file.

### Amendment 2026-12-01 (d): one-off cloud LLM test with Privatemode (APPROVED by the owner 2026-12-01)

Status: **approved by the owner on 2026-12-01 ("approved, but do another check run on whisper texts"), after reading the facts and gaps below.** The owner added the Whisper Transcriptions of the same 9 clips as a cross-check. Route: the Privatemode JS SDK (`privatemode-ai`, client-side attestation and end-to-end encryption) instead of the Docker proxy (Docker is not enabled in WSL). Only this one-off test; the 2026-11-22 rule stands for everything else. Facts: `docs/research/private-cloud-llm-eu.md` (notes C1-C5, read 2026-12-01).

Proposal: send the `notes` prompt with the Speechmatics text of the 9 corrected clips (the same messages that qwen3:14b got; a few thousand tokens) to Privatemode (Edgeless Systems, Germany), through the local Privatemode proxy (Docker, `127.0.0.1:8080`). Models: `glm-5.3-flash` (EuroEval Finnish rank score 1.31), `glm-5.3` and `gpt-oss-120b`. Answers go to a mode-600 file in the State root and through the same span check and guard (replayed with a fake client), never into a Record. API key in `<State root>/privatemode.key` (mode 600).
- Processing (Trust page): prompts and responses "are processed exclusively within the EU" (Scaleway, France; Lyceum, Germany).
- Retention and training (Trust page): prompts and responses "aren't stored after a request completes" and "aren't used for training". Metadata is kept up to 90 days: IP address, timestamp, API key, token usage, request path, status code, response time.
- Confidential computing: the workers run in confidential VMs with NVIDIA confidential-computing GPUs. The local proxy checks the attestation evidence before it sends data, and encrypts the prompt end to end, so Edgeless cannot read it. Limits: attestation runs when trust is first set up, not per request; by default the proxy reads the reference values from a service that Edgeless runs; message size and timing can show prompt length. The proxyless API gives no attestation: the test does not use it.
- DPA: "This DPA applies uniformly to all users of the Service"; "no separate signature is required (Art. 28(9) GDPR)". Terms: "These Terms apply to all users and entities using the Service, including businesses and individuals." **Gap:** the DPA does not mention training (the Trust page does).
- Screening and human review: the pages read name none; with end-to-end encryption Edgeless cannot read the content. **Gap:** not stated in plain words in the DPA.
- What leaves the machine: the Speechmatics text of the 9 clips (the owner's speech, family names, a young child mentioned), the `notes` prompt, the API key, and the PC's IP address.
- One run per model, then the owner may delete the API key in the Portal.

### Amendment 2026-12-01 (e): the Privatemode test on 8 new clips and with the Name list (APPROVED by the owner 2026-12-01)

Status: **approved by the owner on 2026-12-01 ("ok", then "nah go", away from the PC; the run before the 8 Corrections, which are needed only for the judging).** Only this one-off test; the 2026-11-22 rule stands for everything else. Facts as in (d) (`docs/research/private-cloud-llm-eu.md`, C1-C5); nothing new was read.

Proposal (grilling 2026-12-01 Q4-Q7, LOG): send the `notes` messages with the Whisper Transcriptions of 17 clips to Privatemode `glm-5.3-flash` through the JS SDK (client-side attestation, end-to-end encryption), as in (d). The 17 clips are the 9 of (d) and 8 new ones that no model has seen; the owner corrects the 8 with `va correct` before the run. Two arms, one run each: without and with `--name-list on`. Reasoning `max`, temperature 0. Pass rule: LOG 2026-12-01, fixed before the run. Answers go to a mode-600 file in the State root and through the span check and the guard (replayed), never into a Record.
- New against (d): the Whisper text of the 8 new clips (the owner's speech; it can name family, places and plans), and, in the Name-list arm, the Name list entries whose word occurs in a clip's text (names of family and places, with the owner's notes).
- The Corrections never leave the machine: the agent judges against them locally.
- Same gaps as (d): the DPA does not mention training; screening is not stated in the DPA; metadata (IP address, token counts) is kept up to 90 days.
- Two runs (17 requests each), then the owner may delete the API key in the Portal.

### Amendment 2026-12-01 (f): Privatemode reasoning `none` check (APPROVED by the owner 2026-12-01)

Status: **approved by the owner on 2026-12-01 ("(f) approved").** Only this one-off test; the 2026-11-22 rule stands for everything else. Source: product grilling 2026-12-01 Q6 (ADR 0006). Facts as in (d); nothing new was read.

Proposal: send the same `notes` messages with the Name list (`--name-list on`) on the Whisper Transcriptions of the same 17 clips as (e) to Privatemode `glm-5.3-flash` through the JS SDK, with reasoning `none` and temperature 0. One run (17 requests). Answers go to a mode-600 file in `<State root>/summary-trials/pm-f/` and through the span check and the guard (replayed), never into a Record. Judging waits for the owner's Corrections of the 8 new clips (ADR 0006 Q7). Pass rule as for (e) (LOG 2026-12-01): at least 75% of shown summary lines true, at least 8 shown, no name or date change. A pass makes `none` the default in ADR 0006; a fail keeps `max`.
- What leaves the machine: the same as the Name-list arm of (e). Nothing new.
- Same gaps as (d) and (e).

### Amendment 2026-12-01 (g): one-off cloud ASR test with Google Cloud Speech-to-Text, Chirp 3 (APPROVED by the owner 2026-12-01)

Status: **approved by the owner on 2026-12-01 ("(g) approved"), who accepts the privacy gaps below to see how big the difference is.** Only this one-off test; the 2026-11-22 rule stands for everything else. Facts: `docs/research/asr-alternatives.md` (Google section) and web search 2026-12-01; each fact has its source. Chirp 3 runs only in Google Cloud: there is no local or own-server version.

Proposal: send the audio of the 17 clips of (e) and (f) once to Speech-to-Text V2, model `chirp_3`, language `fi-FI`, region `eu` (multi-region), to learn whether a cloud ASR gives better text than Whisper. Script: `scripts/chirp_asr_trial.py` (needs `--send-audio`; credentials in `<State root>`, mode 600). The text goes through the same chain as run (f): `summary_trial.py --text-file --machine-text --name-list on`, GLM-5.3-Flash with reasoning `none`. Pass rule, fixed before the run: strict WER and WER without case and punctuation lower than Whisper (LOG slice B, 27.8% / norm), and at least 75% of shown summary lines true against the Corrections, at least 8 shown, no name or date change. The owner confirms the non-true marks.
- Account: a Google Cloud project with billing. The Google AI Pro subscription is not known to include the Cloud API (not found in any source; unverified). Cost: a search snippet says about $0.016 per minute (V2 standard); the pricing page was not read.
- Language and region (docs read 2026-12-01): Finnish `fi-FI` is listed as a generally available Chirp 3 language. The Chirp 3 page: the model "requires a regional or multi-regional API endpoint" and is "not available on the `global` endpoint"; it does not list regions. The endpoints page lists the EU endpoint `https://eu-speech.googleapis.com` and says: "If you use a regional endpoint, your data at-rest and in-use will stay within the continental boundaries of Europe or the USA." The test uses that endpoint and location `eu`. **Gap:** the promise is "continental Europe", not "EU only"; it does not name Chirp 3; the GA status of `eu` for `chirp_3` comes from search snippets only (the pages disagree between snapshots; the Locations API gives the current list).
- Storage: "By default, Cloud Speech-to-Text does not log customer audio data or transcripts" (data-logging page).
- Training: only if the project opts in to data logging. The trial does not opt in. If someone opts in, Google may keep the data indefinitely, and deleting the project does not delete it (opt-in terms). **Gap:** no page says in plain words that Chirp 3 has the same terms; no Chirp 3 page was found on this.
- Subprocessors and DPA: Cloud Data Processing Addendum section 11 (authorization, 30 days notice, right to object). The list was not read. **Gap:** human review or abuse monitoring of non-logged audio is not stated for Speech (the data-logging page names staff access only for opted-in data).
- Name hints: Chirp 3 supports speech adaptation (PhraseSet, GA, up to 1 000 phrases); it ignores numeric `boost` values. The Name list words go in as phrases.
- What leaves the machine: the owner's voice, the voice of a young child and others in the background of the 17 clips, the Google account details, and the PC's IP address. The text answer comes back to a mode-600 file in the State root; nothing goes into a Record.
- One run, then the owner deletes the project and the key, and the agent deletes the local key file.

### Amendment 2026-12-01 (h): one-off cloud ASR test with OpenAI `gpt-4o-transcribe` (APPROVED by the owner 2026-12-01, NOT RUN: the owner skipped it)

Status: **approved by the owner on 2026-12-01 ("(h) approved"), who accepts the privacy gaps below to see how big the difference is.** Only this one-off test; the 2026-11-22 rule stands for everything else. Facts: `docs/research/asr-alternatives.md` (OpenAI section) and web search 2026-12-01. `gpt-4o-transcribe` runs only through the OpenAI API (the open Whisper weights are what the project already runs).

Proposal: send the audio of the same 17 clips once to `/v1/audio/transcriptions`, model `gpt-4o-transcribe`, language `fi`, with the Name list words in the `prompt` field if the model accepts it. Script: `scripts/openai_asr_trial.py` (needs `--send-audio`; key in `<State root>/openai.key`, mode 600). Same chain and pass rule as (g).
- Region: the default API is in the US. `eu.api.openai.com` needs approval, Zero Data Retention or modified abuse monitoring, and an amendment (your-data page). The trial uses the default endpoint unless the owner has EU access. **Gap:** the audio is processed in the US.
- Storage: abuse monitoring logs "up to 30 days" unless law requires more. Zero Data Retention only by OpenAI's approval (your-data page).
- Training: "data sent to the OpenAI API is not used to train or improve OpenAI models" unless the owner opts in (your-data page; vendor statement, not verified).
- Finnish: the speech-to-text guide does not name Finnish; `gpt-4o-transcribe` language support is **not verified**. The test itself shows it.
- Price: the pages disagree: $0.006 per minute (third-party pages) and $2.50 / $10 per 1M audio tokens (OpenAI model page). The owner pays for a few minutes of audio.
- Prompt field: shown in a reseller's examples; OpenAI's API reference was not read. **Gap:** not verified.
- Human review: not stated in the pages read.
- What leaves the machine: the owner's voice, the voice of a young child and others in the background of the 17 clips, the account details, the Name list words in the prompt, and the PC's IP address. The text answer comes back to a mode-600 file in the State root; nothing goes into a Record.
- One run, then the owner deletes the API key in the dashboard and the agent deletes the local key file.

### Amendment 2026-12-01 (i): one-off cloud ASR test with Soniox (PROPOSED, waits for the owner's "approved")

Status: **PROPOSED.** Only this one-off test; the 2026-11-22 rule stands for everything else. Facts: Soniox docs and pricing pages, read 2026-12-01 (sources named per fact). The owner dropped (g) Google and (h) OpenAI for now (fear of data hoarding); both stay PROPOSED and unused.

Proposal: send the audio of the 17 clips of (e) and (f) once to Soniox async transcription, model `stt-async-v6`, language `fi`, EU region, with the Name list words as context. Script: `scripts/soniox_asr_trial.py` (needs `--send-audio`; key in `<State root>/soniox.key`, mode 600). Same chain and pass rule as (g): `summary_trial.py --text-file --machine-text --name-list on` with GLM-5.3-Flash, reasoning `none`; strict WER and WER without case and punctuation lower than Whisper (LOG slice B), at least 75% of shown summary lines true against the Corrections, at least 8 shown, no name or date change. The owner confirms the non-true marks.
- Language (docs, supported languages): Finnish `fi` is listed; all languages work in async and real-time. Async model `stt-async-v6`.
- Region (docs, data residency): "Audio and transcripts remain in the EU for both processing and storage." The region is chosen per project in the Console; access is by request ("Request access") and stays pending until Soniox approves. **Gap:** the pages do not say whether a free or pay-as-you-go account can get it. Step 0 of the test (docs console/projects, read 2026-12-01): the owner opens Console > Organization > Security & compliance > Region access, selects Request access and explains why; the region shows Pending until Soniox approves (approval time, plan and card rules not stated; "funds in your organization" are needed). Then the owner creates a project in the EU region (fixed, cannot change later) and an API key there. The script calls `api.eu.soniox.com`, never `api.soniox.com`. No audio is sent until the region is approved. Without EU access, the test does not run.
- Storage (docs, security and privacy): audio and transcripts stored by the async API "are automatically deleted after 30 days"; the owner "can delete all stored audio and transcripts at any time via the Soniox Console or API". The script deletes each file and transcript right after it reads the text, also after an error, and warns if the delete fails. **Gap:** no page says whether backups or logs keep a copy.
- Training (docs, security and privacy): "No model training – your audio and transcripts are never used to improve Soniox models or services." No opt-in is shown. Vendor statement, not verified. **Gap:** no signed DPA read; the pages were not checked for the terms of an individual account.
- Logs (privacy policy, search result): Soniox logs "do not contain Customer Content" (raw audio, transcripts, prompts). Operational metadata, usage data and security logs are kept.
- Human access: **Gap:** not stated on any page read.
- Name hints: Soniox has a context feature ("custom vocabulary" in the v5/v6 changelog). **Gap:** its page was not read. If the context field takes terms, the Name list words go in; otherwise the test runs without hints.
- Price: $0.10 per hour (pricing page). A free credit and a card requirement are not stated. The 17 clips cost a few cents.
- What leaves the machine: the owner's voice, the voice of a young child and others in the background of the 17 clips, the account e-mail, the Name list words in the context, and the PC's IP address. The text answer comes back to a mode-600 file in the State root; nothing goes into a Record.
- One run, then the owner deletes the API key and the project in the Console, and the agent deletes the local key file.

### Amendment 2026-12-01 (j): one-off cloud ASR test with Mistral Voxtral Transcribe 3 (APPROVED by the owner 2026-12-01, NOT RUN: Mistral billing and training opt-out, the owner dropped it)

Status: **approved by the owner on 2026-12-01 ("(j) approved"), after reading the gaps below.** Only this one-off test; the 2026-11-22 rule stands for everything else. Facts: Mistral docs and legal pages, read 2026-12-01. The owner asked for this test ("just for fun"). Earlier Voxtral (Mini 2507) did not list Finnish and scored badly for the owner; these are the newer file models.

Proposal: send the audio of the 17 clips of (e) and (f) once per model to the Mistral API `/v1/audio/transcriptions`, models `voxtral-mini-transcribe-3` and `voxtral-small-transcribe-3` (the docs also write `-3-0`), language `fi`, with the Name list words in `context_bias`. Two runs, 17 requests each. Script: `scripts/voxtral_asr_trial.py` (needs `--send-audio`; key in `<State root>/mistral.key`, mode 600). Same chain and pass rule as (i): `summary_trial.py --text-file --machine-text --name-list on` with GLM-5.3-Flash, reasoning `none`; strict WER and WER without case and punctuation lower than Whisper (LOG slice B), at least 75% of shown summary lines true against the Corrections, at least 8 shown, no name or date change; the owner confirms the non-true marks.
- Language (docs, languages page): both models "support the following 53 languages for file transcription"; the table has "Finnish | fi". No Finnish WER is published on the pages read.
- Name hints (docs, bias page): `context_bias`, one form field per entry, keyphrases or free text; it shares the 65 536-token window with the audio. Both models are listed.
- Output: segment timestamps only (word level returns 400).
- Training (Commercial ToS 4.2): "Mistral AI will not use Customer Data or Outputs to train its artificial intelligence models except" listed cases (opt-in, Feedback, Order Form, Labs models). **Gap:** DPA 2.3 words it as "unless Customer is or has opted-out of training", which reads differently; no opt-out for the API is described.
- Privacy Policy (effective 2026-09-03, pasted by the owner 2026-12-01; it applies to a private person, not to business use): **training: "Your Input and Output, subject to your opt-out"** (legitimate interest). The opt-out is a user control in the Mistral account settings. This is the default **on**, unlike Commercial ToS 4.2. The owner must set the opt-out before any audio is sent, and the agent cannot check it. API retention: Input and Output "for the period necessary to generate the Output and then for thirty (30) rolling days to monitor abuse (unless zero data retention is activated)". Abuse monitoring is stated; human access: "authorized members of our teams who need to access your personal data". Transfers: providers "within the European Union" are preferred, "in exceptional cases" non-EU providers with SCCs; providers are listed on the Trust Center (not read). Technical Data (IP address) is kept 1 rolling year. No sale, sharing or targeted advertising.
- Retention (older, from the API terms): **Gap:** no retention period for API audio or transcripts is stated there. DPA Exhibit 1: "the duration of the Agreement". DPA 2.3 mentions abuse monitoring on the APIs "except ... when zero data retention has been activated"; ZDR is named but its steps and scope are not described (not read). Human review: not stated.
- Region: Mistral AI is a French company. **Gap:** no page says that the API is hosted in the EU or lets the owner pick a region; the DPA covers transfers outside the EEA and refers to a subprocessor list (trust.mistral.ai/subprocessors, not read).
- Local option: **Gap:** no page says whether these file models have open weights; the test is cloud only.
- Price and account: **Gap:** no per-minute price on the pages read (another source: about $0.0035 per minute for Mini, not verified); API free credits and card requirement are not stated. The 17 clips are a few minutes of audio, so a few cents.
- What leaves the machine: the owner's voice, the voice of a young child and others in the background of the 17 clips, the account e-mail, the Name list words in `context_bias`, and the PC's IP address. The text answer comes back to a mode-600 file in the State root; nothing goes into a Record.
- Two runs, then the owner deletes the API key in the Mistral console, and the agent deletes the local key file.

### Amendment 2026-12-01 (k): second Speechmatics test on 17 clips with the new chain (APPROVED by the owner 2026-12-01)

Status: **approved by the owner on 2026-12-01 ("(k) approved").** Only this one-off test; the 2026-11-22 rule stands for everything else. Facts and gaps as in (c) (read 2026-12-01); nothing new was read. Reason: (c) was judged with qwen3:14b on 9 clips (WER 26.2% against Whisper 27.8%, best names, 9 of 18 lines true). Since then GLM-5.3-Flash with the Name list and `none` reached 85% on Whisper text (runs (e), (f)). The old test did not use this chain, and 8 of the 17 clips were never sent to Speechmatics.

Proposal: send the audio of the 17 clips of (e) and (f) once to Speechmatics batch transcription, as in (c): `eu1.asr.api.speechmatics.com`, language `fi`, operating point `enhanced`, `--vocab` (capitalised Name list words as `additional_vocab`, no `sounds_like`). Script: `scripts/speechmatics_asr_trial.py` (exists; needs `--send-audio`; new key in `<State root>/speechmatics.key`, mode 600, because the owner revoked the old one). The text goes through the chain of run (f): `summary_trial.py --machine-text --text-file F --name-list on` with GLM-5.3-Flash (Privatemode), reasoning `none`. Pass rule, fixed before the run: strict WER and WER without case and punctuation lower than Whisper (LOG slice B), and at least 75% of shown summary lines true against the Corrections, at least 8 shown, no name or date change. The agent marks, the owner confirms the non-true marks. A pass means Speechmatics beats Whisper on this chain; it then needs its own product ADR (cost, the audio leaves the machine), never an automatic switch.
- What leaves the machine: the owner's voice, the voice of a young child and others in the background of the 17 clips, the account e-mail, the capitalised Name list words, and the PC's IP address. The text answer comes back to a mode-600 file in the State root; nothing goes into a Record. The text then goes to Privatemode as in (f).
- Gaps as in (c): batch storage in the EU is not promised (privacy policy section 6: data "may be stored and processed in a location outside of the European Economic Area or United Kingdom"); backups after a delete are not stated; human access is not stated; no signed DPA (Terms of Service section 7 only).
- Training: off by default (Terms of Service 10.4); the owner leaves the toggle off.
- Cost: free plan, one-time $100 credit, no card (docs plans page, read in (c)).
- One run, then the owner deletes the API key in the Portal and the agent deletes the local key file.

### Amendment 2026-12-02 (l): one-off cloud ASR test with Voxtral Mini 3B on Privatemode (APPROVED 2026-12-02, FAILED after 3 clips: the owner stopped it)

Status: **approved by the owner on 2026-12-02 ("(l) approved"); run stopped and marked FAILED by the owner after the 3-clip check.** Result: texts were Finnish, normalised WER over 3 clips (156 words) Voxtral Mini 3B 77/156 = 49.4% against Whisper 45/156 = 28.8%; the other 14 clips were not sent (1.5 audio minutes sent, about EUR 0.006). Only this one-off test; the 2026-11-22 rule stands for everything else. It does not change ADR 0006, which stays PROPOSED. Facts: Privatemode docs (models overview, pricing, speech-to-text reference), read 2026-12-02. Reason: Privatemode offers `voxtral-mini-3b` on `/v1/audio/transcriptions`, on the same attested EU path as GLM (Trust page and DPA re-read 2026-12-02: no storage of prompts and responses, "aren't used for training", EU only). It avoids the Mistral gaps of (j): no training default to switch off, no new vendor account, no new key.

Proposal: send the audio of the 17 clips of (e) and (f) once to Privatemode `voxtral-mini-3b`, `language=fi`, `response_format=json`, through the JS SDK (client-side attestation), one request per clip. New script `scripts/privatemode/asr.mjs` (needs a `--send-audio` flag; key `<State root>/privatemode.key`, mode 600, as `send.mjs`; text to a mode-600 JSON in `<State root>/summary-trials/pm-l/`). The text goes through the chain of run (f): `summary_trial.py --machine-text --text-file F --name-list on` with GLM-5.3-Flash, reasoning `none`. Pass rule, fixed before the run, same as (k): strict WER and WER without case and punctuation lower than Whisper (LOG slice B), and at least 75% of shown summary lines true against the Corrections, at least 8 shown, no name or date change. The agent marks, the owner confirms the non-true marks. A pass means Voxtral Mini 3B beats Whisper on this chain; it then needs its own product ADR (the audio leaves the machine), never an automatic switch.
- What leaves the machine: the owner's voice, the voice of a young child and others in the background of the 17 clips, and the PC's IP address and API key as transport metadata. The text answer comes back to a mode-600 file; nothing goes into a Record. The text then goes to Privatemode as in (f).
- Name list: not sent as a hint. Voxtral Mini 3B ignores `prompt` (docs). The Name list still helps in the GLM step.
- Gaps: no page names Finnish for this model; the model is probably the Mini 2507 that scored badly for the owner earlier (unverified, no version on the page). The docs warn that silence or noise can produce invented text. The speech-to-text page states no audio-specific retention rule; the Trust page rules for prompts and responses are assumed to cover audio (unverified). Metadata gaps as in ADR 0006 Q10.
- Stop rule: after the first 3 clips the agent shows the 3 texts. If they are not Finnish, the run stops there and (l) counts as failed.
- Cost: EUR 0.004 per audio minute (pricing page, excl. VAT). The agent sums the clip minutes before the run and reports the price; at most a few cents.
- One run. Nothing to revoke: the Privatemode key stays, as for the Privatemode runs in (e) and (f).

### Amendment 2026-12-02 (m): one-off cloud LLM test, clean-up of the Whisper text on Privatemode (APPROVED by the owner 2026-12-02, RUN, FAILED the pass rule)

Status: **approved by the owner on 2026-12-02 ("(m) approved").** Only this one-off test; the 2026-11-22 rule stands for everything else. It does not change ADR 0006, which stays PROPOSED. The privacy facts are those of ADR 0006 and the re-read of 2026-12-02 (Trust page, DPA, Terms, Privacy Policy, pricing); the three gaps and the staff-access note on metadata are accepted by the owner. Reason: run (f) shows that the model works from Whisper text. Whisper's own word errors stay in that text. A clean-up step might fix some of them before the items step. Audio preprocessing did not help (LOG 2026-12-02); other ASR engines did not pass.

Proposal: send the Whisper text of the 17 clips of (e) and (f), the clean-up prompt below and the Name list entries whose word occurs in the text to Privatemode `glm-5.3-flash`, reasoning `none`, through the JS SDK (`scripts/privatemode/send.mjs`, attestation, key `<State root>/privatemode.key`). Two arms, 17 requests each, 34 in all: **A** the plain Whisper text; **B** the same text with low-confidence words marked `[word]` (Whisper word probability below 0.5, from a local `word_timestamps` run). The answer is `{"text": "..."}` (JSON schema). Answers go to a mode-600 file in `<State root>/summary-trials/cl-m/`, never into a Record. New script `scripts/cleanup_trial.py` (builds the payloads, applies the guard, scores; tests with a fake client, no network).

Prompt (fixed before the run): "The text below is a machine transcript of a Finnish voice note. It may contain wrong words. Fix only words that are very likely speech-recognition errors. Keep the wording as said: do not change colloquial Finnish to standard Finnish, do not add, remove or reorder content, do not touch numbers or dates, keep the punctuation style. Names may be changed only to entries of the Name list. Words in [brackets] are low-confidence; remove the brackets in the answer. Answer with the full corrected text as JSON." (Arm A has no brackets and no bracket sentence.)

Guard (after the answer, per clip; a clip that fails uses the Whisper text unchanged): the answer differs from the input in at most 15% of the words (word edit distance, `wer.py`); every number and date token is identical; a changed or new capitalised word must be a Name list entry; no brackets left; valid JSON. The terminal shows how many clips the guard rejected.

Pass rule, fixed before the run, per arm: normalised WER against the newest Corrections, after the guard, at least 10 edits below the Whisper text (150 of 498 words, 30.1%), and strict WER not higher than the Whisper text (162). A passing arm then goes through the (f) chain on the cleaned text (`summary_trial.py --machine-text --text-file`, GLM-5.3-Flash, `none`, Name list on): at least 75% of shown summary lines true against the Corrections, at least 8 shown, no name or date change; the agent marks, the owner confirms the non-true marks. A pass is not adopted by itself; it needs its own product ADR (an extra cloud step per Record).
- What leaves the machine: the Whisper text of the 17 clips (the owner's speech, family names, a young child mentioned), the prompt, the matching Name list entries, the API key and the PC's IP address as transport metadata. Never audio, a Record id, a file name, a time or a Correction (a test checks the payloads).
- Settings note: the docs raise a temperature below 0.2 to 0.2 and mark chat output with a watermark; the run sends temperature 0.2 and the agent states the value used.
- Cost: about 34 requests of about 1 000 tokens in and about 500 out: well under EUR 0.01 (EUR 0.20 / 0.65 per 1M tokens, re-read 2026-12-02).
- One run per arm, key stays (as for (e) and (f)).

- Result (2026-12-02): 17 requests per arm, reasoning 0 tokens, temperature 0.2 sent. Normalised edits over 498 words after the guard: arm A 149 -> 147 (strict 162 -> 159; guard rejected 3 of 16), arm B 149 -> 148 (strict 162 -> 160; guard rejected 1 of 16). The rule needs at least 10 fewer edits: **both arms fail**. The (f) chain was not run. The clean-up changes almost nothing; the errors left are not simple word fixes. Cost well under EUR 0.01.

### Amendment 2026-12-02 (n): one-off cloud LLM test, few-shot examples in the items prompt on Privatemode (APPROVED by the owner 2026-12-02, RUN, FAILED the pass rule)

Status: **approved by the owner on 2026-12-02 ("(n) approved").** Only this one-off test; the 2026-11-22 rule stands for everything else. It does not change ADR 0006, which stays PROPOSED. Privacy facts as in (m). Reason: run (f) scores 17 of 20 shown lines true (85%). Few-shot examples might teach the model the owner's style of items. Clean-up of the text (m) and audio preprocessing did not help.

Proposal: the (f) chain with one change. A new prompt `fewshot` in `scripts/summary_trial.py` is the `notes` prompt plus the block "Examples" below, placed before "Answer with JSON only". Whisper text of the 17 clips (as in (e) and (f)), `glm-5.3-flash`, reasoning `none`, temperature 0.2 (the docs raise lower values), Name list on, text only, through `scripts/privatemode/send.mjs`, then replay through the span check and the guard (`scripts/replay_trial.py`). One run, 17 requests. Only fictional text is added; no real text of another clip is sent (ADR 0006 Q2 stays). The 17 clips are a clean test, so no leave-one-out.

Pass rule, fixed before the run: at least 90% of the shown summary lines true against the Corrections, at least 17 shown (the run must not win by showing fewer lines), no name or date change. The agent marks, the owner confirms the non-true marks. Reference: (f) 17 of 20 (85%). A pass is not adopted by itself; it then needs the prompt in the product ADR.

Examples block (fictional; the names Olli and Tiina are not on the Name list; owner reviews before "approved"):

Example 1 text: "No niin, pitää muistaa soittaa huomenna hammaslääkärille ja varata aika Ollille. Ja sitten se pesukone, se vuotaa taas, pitäis kutsua huoltomies ennen perjantaita."
```
{"text_quality": "good", "gist": "dentist, washing machine, Olli", "items": [
 {"type": "todo", "other_name": "", "span": "pitää muistaa soittaa huomenna hammaslääkärille ja varata aika Ollille", "summary": "Call the dentist tomorrow and book an appointment for Olli", "unsure": false},
 {"type": "todo", "other_name": "", "span": "se pesukone, se vuotaa taas, pitäis kutsua huoltomies ennen perjantaita", "summary": "Call a repairman before Friday because the washing machine leaks again", "unsure": false}]}
```
Example 2 text: "Tänään käytiin Tiinan kanssa uimahallissa. Se oli ensimmäinen kerta kun Tiina uskalsi hypätä syvään päähän, ja se oli tosi ylpeä itsestään. Sitten syötiin makkaraa ja mentiin kotiin."
```
{"text_quality": "good", "gist": "swimming hall, Tiina", "items": [
 {"type": "memory", "other_name": "", "span": "Se oli ensimmäinen kerta kun Tiina uskalsi hypätä syvään päähän, ja se oli tosi ylpeä itsestään", "summary": "Tiina dared to jump into the deep end for the first time and was proud", "unsure": false}]}
```
Example 3 text: "Joo no ihan hyvin. Mitäs sulle kuuluu. Joo kyllä, kyllä se sieltä. Okei moi moi."
```
{"text_quality": "good", "gist": "small talk", "items": []}
```
The block starts with: "Examples. They show the format and what to keep and skip. Do not copy their content."
- What leaves the machine: as in (f) (the Whisper text of the 17 clips, the matching Name list entries, the API key and IP address as transport metadata) plus the three fictional examples. Never audio, a Record id, a time or a Correction.
- Cost: about 17 requests, 1 000 more tokens each: well under EUR 0.01.
- One run; the key stays.

- Result (2026-12-02): 17 requests, reasoning 0, temperature 0.2 sent; 22 items, 20 summary lines shown after the span check and guard (guard dropped 2 summaries and 1 gist; span not in text 0; unclear 3). Agent marks against the Corrections (rec-a6ed50e5dbc87e21 left out as before; unsure = not true), 19 judged: **14 true (74%)**, against (f) 17 of 20 (85%). Non-true: rec-2395563207abf5cb x2 ("Zade" copied from the text; the Correction says Sade; one line also unsure), rec-8a780d2302882629 ("berry gummies" for Marianne candies), rec-b0fd2a619d6ed8e8 (unsure), rec-332c9d6402682b5a (cottage for a gift, unsure). The rule needs at least 90% (at most 1 non-true line): **fails, even if the owner overturns the unsure marks (15 of 19, 79%)**. The examples did not help; the run is worse than (f). Cost well under EUR 0.01.

### Amendment 2026-12-02 (o): scene Items for speech to a child, prompt `scenes` (APPROVED by the owner 2026-12-03 with "Go"; BUILT; tuning trial FAILED on rule 1, 2026-12-03)

Status: **approved by the owner on 2026-12-03 with the word "Go"**, given in reply to the agent's question "write '(o) approved' to start the build, or 'push'". The owner confirmed the exact prompt lines below on 2026-12-03 ("Yes"); the prompt is now fixed for the trial. Built 2026-12-03 (`scenes` prompt, `resolve_scenes`, trial arm); the default stays `notes` and the trial has not run. Design from owner grilling 2026-12-02 (Q1-Q10) and 2026-12-03 (Q11-Q12, after a side-agent note on the pass rule); owner said yes to all. Local only: qwen3:14b, `cloud` stays false. Reason: the first real `va items` run (LOG 2026-12-02) split rec-0581817fcf934098 (an adult speaking to the child) into 6 noise Items, and typed rec-0329d5af68023b80 as `memo`, not `memory`.

Design:
- Q1. The model detects speech to a child. No owner mark, no code heuristic.
- Q2. A new answer field plus a code rule, not a prompt rule only: the code enforces one Item per scene.
- Q3. The unit is a scene (a passage of speech to a child), not the whole recording: a 30-minute clip can hold several separate memories. A scene Item has `"scene": true`, `type` `memory`, and two short exact quotes `span_start` and `span_end`. The code builds the span from the start quote to the end quote, and the times from the segments. A short clip can be one scene over the whole text.
- Q4. The scene summary is one `notes`-style line that names the activity. The guard checks it against the full scene span.
- Q5. Type definitions in the prompt: `memory` is something that happened, or a family moment recorded as it happens (for example what a child says or does); `memo` is the speaker's own thought, idea or note to self. Prompt only, no code rule.
- Q6. New prompt name `scenes`. Stored Items stay. After a pass, the owner reruns the 3 Records of the first run with `va items --again`. A Record with a decided Item is never replaced (existing rule).
- Q7. Every new Item gets `"scene": true|false`; a missing key reads as false. The span is stored, the anchors are not. No schema 5, no `va migrate` (`records.py` checks only a list of objects). `va show` prints `[memory, scene]`.
- Q8. Failures: an anchor not in the text, an end before the start, or no match drops the scene Item, counted as `scene_anchor` in `items_run.dropped`; the other Items stay. A repeated anchor: the first start match and the first end match after it. Overlapping scenes: the longer one stays. An Item whose span is fully inside a valid scene is dropped, counted as `in_scene`.
- Q9. Test: unit tests with fictional text and fake answers first (valid scene, missing anchor, reversed anchors, overlap, Item inside a scene, `va show`). Then a local trial through `scripts/summary_trial.py --prompt scenes` (qwen3:14b), not through `va items`, so stored Items do not change. Clips: rec-0581817fcf934098, rec-0329d5af68023b80, rec-04f9fd292ae8b6db, the 17 trial clips, and one long clip with a child scene if the owner names one. The owner runs it, or the agent on the owner's explicit "run it"; only the owner judges the text. The trial output lists every Item dropped as `in_scene` (type, span, summary) (Q12).

Pass rule, fixed before the run (Q10). Two arms on the same clips and model: `notes` (baseline) and `scenes`. `scenes` passes only if all hold:
1. rec-0581817fcf934098 gives exactly 1 Item: a scene `memory` with a true summary.
2. rec-0329d5af68023b80 gives a `memory`, not a `memo`.
3. rec-04f9fd292ae8b6db still gives its 1 useful `memory`.
4. On the 17 clips, 0 scenes where the owner sees no child scene.
5. On the clips where the owner sees no child scene, `scenes` has at most 1 fewer true line than `notes` (Q11: on a clip with a real scene, merging lines into one scene is the intended result, so it is not counted here).
6. On the clips with a child scene, 0 Items dropped as `in_scene` that the owner marks as a separate memory worth keeping (Q12).

A pass is not adopted by itself: `DEFAULT_PROMPT = "scenes"` needs the owner's written approval. On a fail, `notes` stays the default.

Prompt `scenes`, word for word: the `notes` prompt with these changes (in `src/voice_archive/items.py`; `notes`, its schema and the other prompts are pinned by a hash test and do not change).
- The `memory` type line becomes: "- memory: something that happened, or a family moment recorded as it happens (for example what a child says or does)."
- The `memo` type line becomes: "- memo: the speaker's own thought, idea or note to self."
- After rule 6, two new rules:
  "7. A scene is a passage where an adult mostly speaks to a child. Make one item for each scene: "scene" true, type "memory", "span" "", "span_start" the first words of the scene and "span_end" its last words, each copied exactly from the transcript (three to eight words). The summary says what happens in the scene. A whole recording can be one scene. A scene is always worth keeping."
  "8. For every other item, "scene" is false and "span_start" and "span_end" are ""."
- The schema (in the prompt and as the Ollama `format`) adds three required item keys: `scene` (boolean), `span_start`, `span_end` (strings).
- Agent choice: the prompt does not tell the model to skip items inside a scene. The code drops them, so the trial report can list them for rule 6.

Holdout (owner, 2026-12-03, AGENTS.md "tuning clips only, holdout once"): the 19 trial clips are tuning clips (the 2026-11-30 holdout clips have been in later prompt runs, and rec-0581817fcf934098 shaped the design). A new holdout of 6 Records that no model has seen: about 3 with a child scene (one long) and 3 without. The owner picks them and writes the expected outcome per clip ("1 scene memory", "0 scenes", ...) before any run. Only if the tuning trial passes does `scenes` run once on the holdout; it passes only if every expected outcome holds. On a fail `notes` stays the default, and a new try needs new holdout clips. No `va items` run may touch a holdout clip before that run. Holdout ids: not yet chosen.

### Amendment 2026-12-03 (p): one cloud summary check of the ROVER arm C text (PROPOSED)

Status: **APPROVED** (owner wrote "Approved", 2026-12-03) and **RUN** the same day (LOG).

- One-off. ADR 0006 and the `va items` rule (Whisper text only) do not change.
- Sent: transcript text only (no audio, no Record id, no date) of the 11 clips that arm C changed, in two arms: Whisper `base` and the voted text. 22 requests.
- To Privatemode (Edgeless), `glm-5.3-flash`, reasoning `none`, temperature 0.2, attestation checked, Name list on in both arms, prompt `notes`: the setup of the earlier run (f). The Privatemode gaps that the owner accepted (ADR 0006) apply.
- The agent runs it and reads both outputs and the Corrections for this task only. Outputs stay in mode-600 files in the State root.
- Judged per clip as better, worse or same for the voted text, as in the local check. One run per arm. No result adopts anything.

### Amendment 2026-12-03 (q): holdout test of the ROVER arm C text for Items (PROPOSED)

Status: **APPROVED** 2026-12-03 (owner: "You do that now and give me the prompt", in reply to the request for "approved"; recorded as given). Clips picked (LOG). **RUN and judged 2026-12-03: FAIL** (voted better 4, worse 3, same 5); ROVER closed (LOG). Agreed in owner grilling on 2026-12-03 (Q1-Q9, all "yes").

Goal: decide whether `va items` should make Items from the voted text (arm C, docs/plans/2026-12-03-rover-arm-c.md) instead of the Whisper text. The Transcription and `va correct` stay Whisper.

- Holdout: 12 Records picked at random from those with no Correction and no mention in docs/LOG.md, 5 to 60 seconds long. The seed and ids go to the LOG. No `va items` run touches them before this test. Long family clips are not covered.
- A clip with no speech, or whose words the owner cannot make out, is replaced by the next random one before any list exists. No other replacement.
- The owner corrects all 12 with `va correct` **before** any list exists.
- Texts: Whisper large-v3 as `va transcribe` makes it, against the arm C vote (same order, models, settings and script). One run each.
- Items: the trial path of run (p): Privatemode `glm-5.3-flash`, reasoning `none`, temperature 0.2, attestation, Name list, prompt `notes`. One run per text. 24 requests, text only (no audio, Record id or date). The Privatemode gaps accepted under ADR 0006 apply.
- Judging: the owner only, blind. A private mode-600 file shows per clip the Correction and two lists, A and B in random order; the key is a separate file, opened after judging. Per clip: A better, B better or same.
- Pass rule: the voted text is better on at least 3 more clips than it is worse. WER is reported and does not decide.
- Fail: ROVER is closed; no second test. Pass: only a new ADR for the owner's approval, before any code in `va`.
- Who runs: the agent runs everything and reads no text (transcripts, Corrections, lists). The owner corrects and judges.

### Amendment 2026-12-03 (r): two prompt rules for Items (prompt `notes2`)

Status: **APPROVED** 2026-12-03 (owner grilling Q1-Q10, "yes" to the confirmation). **RUN and judged: PASS** (7 better, 3 worse); `notes2` is the default. Faults seen in (q): a short command to yourself got "unclear" and no todo; memory and memo got swapped.

- `notes2` is `notes` plus: a short command or reminder to yourself is a todo; never "unclear" only for being short; memory includes what a child says or does; memo is only your own thought, idea or note.
- Clips: the 12 of (q) and the earlier corrected 17, no new clips. One has no Correction and is left out: 28 clips. Rules come from the 12, so this is weaker evidence than a holdout.
- Runs: `notes` and `notes2` on the stored Transcription, Privatemode `glm-5.3-flash`, `none`, 0.2, attestation, Name list, trial quality gate off. 56 requests, text only. One run, no retuning.
- Changed clip (agent choice, fixed before the run): the list of shown item types differs. A different wording only is "same". "unclear" and "no items" count as the same.
- Judging: the owner only, blind, changed clips one by one: A, B or same.
- Pass: rec-15dc5a9f6237244f gives a todo with `notes2`, and `notes2` is better on at least 3 more clips than worse.
- Pass: `notes2` replaces `notes` as the default for cloud and local, with no separate local test. Fail: nothing changes.

### Amendment 2026-12-04 (s): memory and memo lines (prompt `notes3`)

Status: **APPROVED** 2026-12-04 (owner grilling Q1-Q3, "ok" to the confirmation; this is also the "run"). **RUN 2026-12-04: FAIL** (LOG). `notes2` stays the default; the memo/memory fault is closed.

- Fault: memory and memo get swapped, in both directions ((r), LOG).
- `notes3` is `notes2` with two type lines replaced. memory: "something that happened, including what a child says or does, even with the speaker's comment on it." memo: "an idea, opinion, plan idea or fact to keep that is not an account of something that happened." A thing to do stays a todo.
- Clips: the same 28 as (r), no new clips. They are all seen clips, so this is weak evidence.
- Run: `notes2` and `notes3` both fresh, one run each, 56 requests, same settings as (r). They are judged against each other.
- Changed clip and judging: as in (r) (owner only, blind, A, B or same).
- Pass, all of: rec-fa468ad6349e3454 gives a memo; rec-991751a2fd91d9e1 gives a memory; rec-15dc5a9f6237244f gives a todo; blind `notes3` better minus worse is +2 or more.
- Pass: `notes3` replaces `notes2` as the default. Fail: `notes2` stays, the memo/memory fault is closed, no third prompt; the owner changes a wrong type when accepting the Item.

### Amendment 2026-12-04 (t): remote ceiling test closed; no owner labelling

Status: **APPROVED** by the owner on 2026-12-04 ("approved"). Docs only: no code, no run. Source: owner choice of the next work on 2026-12-04 (LOG): "not going to do 4 hours of labelling".

- **Remote ceiling test: CLOSED.** It was deferred on 2026-11-30 ("deferred, not rejected"). The later one-off tests answer its question. The Sonnet checks on Whisper and Speechmatics text (LOG 2026-12-01) and the Privatemode GLM-5.3-Flash runs (d), (e) and (f) show this: a strong LLM makes almost none of qwen3:14b's translation errors, and the ASR text (names, misheard words) is the limit. GLM-5.3-Flash on Privatemode is now the cloud path (ADR 0006).
- A new remote LLM or ASR test still needs its own lettered amendment with the owner's approval. This amendment approves no run. AGENTS.md privacy defaults stand.
- **Larger local models.** On this PC (16 GB RAM, 13 GB for WSL, RTX 3060 12 GB), Qwen3.5-35B-A3B and Gemma 4 26B-A4B did not run (LOG 2026-12-01). A MoE model with more than about 20 GB of weights at 4 bits does not fit. No such trial without more RAM.
- **Labelled test.** The owner will not label the 30 clips (about 3-4 hours by ear). M3 slices 3-5 (label format, `label` page, scoring tool) stay parked. The 2026-11-21 amendment stays as written, but nothing in it can run.
- Open gap: the M4 gate ("the same labels serve the M4 gate") has no labels. M4 needs a new gate design before it starts, for example one built from `va decide` decisions. This amendment does not choose one.

### Amendment 2026-12-04 (u): M4 gate without owner labels (owner grilling Q1-Q14)

Status: **APPROVED** by the owner on 2026-12-04 ("approved"). Docs only: no code, no run, no text read. Source: owner grilling on 2026-12-04, all 14 recommendations accepted. Closes the open gap of (t).

- **Gate parts (Q1).** The M4 gate keeps the five parts of docs/02 (recall, false positives, import lag, no silent wrong due dates, review friction) and the note on urgent reminders. Only the evidence changes: agent labels replace the owner labels.
- **Recall (Q2).** The agent labels the clips from the Whisper text, blind: before any Item of a clip exists or is seen. The score is extraction recall from machine text. Items that Whisper missed or garbled are not in it, so it is not recall from the audio. Each reading run needs the owner's approval in chat (AGENTS.md). No other LLM gets the text. The owner's missed-item reports wait for M5.
- **Clip set (Q3).** 30 clips: 10 development and 20 test, picked by a seeded script from metadata only (ids printed, no text). The pool leaves out each Record that the agent has already read: the reading samples, the item test clips, the A2 Records and each Record with an `items_run`. The rule "5 clips without items" is dropped: it needs the content.
- **Labels (Q4).** One label: type (Memory, Todo or Memo), Span (exact Transcription text), due phrase as said (Todo only), explicit or vague. An Item is a hit when its Span covers at least 50% of the characters of the label Span. A type match is counted separately. No key words. Labels live in `<Archive root>/labels/` (JSONL, mode 600, backed up).
- **False positives (Q5).** On the 20 test clips, an Item that hits no label is a false positive. `va decide` decisions are not part of the gate: most are agent decisions, made after the Items were seen.
- **Pass marks (Q6).** Explicit Todo recall at least 70%. Precision over all types at least 50%. Memory and Memo recall: counts only. If the test set holds fewer than 10 explicit Todos, the gate shows counts without pass or fail, and the owner decides.
- **Dates (Q7).** Two checks, mark zero for each. Real text: on the 20 test clips, no Summary line or due field holds a date or time that is in neither the Span nor the label's due phrase (counted by the scoring tool). Synthetic text: each M4 due-date rule has fixtures with planted faults (a computed date such as "on Friday" when the recorder time is not trusted, a changed date, a deadline from vague words); tests prove that each fault is flagged or dropped.
- **Import lag (Q8).** Two lags from stored times: recorder time after the clock offset to `imported_at`, and `imported_at` to `items_run.created_at`. Median and maximum over the Records of the gate run. No mark. A Record without a trusted recorder time is left out of the first lag and counted.
- **Review friction (Q9).** The owner does not review Items. The gate shows the Todos per week that reach `tasks.md` and their false-positive share (from Q5). At the gate the owner answers one question: is this amount tolerable, yes or no.
- **Tools (Q10).** M3 slices 3 and 5 come back, changed for text labels: slice 3 is the Q4 label format and a validator (each label Span must be in the Transcription); slice 5 is the counts-only scoring tool for Q2-Q9 (counts and ids, no text). Slice 4 (`label` page) is dropped: the agent writes JSONL. M3 closes when slice 5 is done.
- **Order and freeze (Q11).** The agent labels all 30 clips right after slice 3, before any M4 code and before any `va items` run on these clips. After the validator passes, the SHA-256 of the test-label file goes into LOG. A later change to a test label needs the owner's approval and a LOG line.
- **Extractor (Q12).** The gate judges the default: `va items` with `notes2` on Privatemode GLM-5.3-Flash and the Name list (ADR 0006); the owner switches `cloud` on for the run. qwen3:14b runs on the same clips and shows counts only, with no pass mark. M4 builds no rule baseline for Items; the docs/02 line "deterministic baseline ... local model compared if the rules fail" is replaced. M4 rules apply to due dates only.
- **After a fail (Q13).** The agent may tune on the 10 development clips and the old 20 test clips (now tuning clips). The seeded script then picks 20 new test clips from the unread pool; they are labelled and frozen as in Q11, and the gate runs once more. A second fail goes to the owner: change the marks, change the scope, or stop M4.
- **Label rules (Q14).** Before slice 3, a text-label section goes into `docs/labelling-guide.md`: the GLOSSARY definitions of Memory, Todo and Memo, the Q4 fields, explicit and vague, and garbled text (no label when the agent cannot tell what was said; the skipped places are counted). It is written from the GLOSSARY and the guide only, never from real text. The owner approves it before the first reading run.
- **Replaced.** In the 2026-11-21 amendment and the Decisions above, the owner labels from the audio, the `label` page and the key-word mark no longer apply. The rest stands.

### Amendment 2026-12-04 (v): rules fixed before the test labels (owner grilling Q16-Q23)

Status: **APPROVED** by the owner on 2026-12-05 ("y"). Docs only: no code, no run, no test text read. Source: owner grilling on 2026-12-04 after the development labels, all eight recommendations accepted.

- **Lists (Q16).** In the test set, each thing on a list gets its own label, as the guide says ("two different things are two labels"). The development labels keep one Todo for one spoken list; they are tuning data and stay as written (LOG).
- **Few explicit Todos (Q17).** Replaces the fallback of (u) Q6. If the test set holds fewer than 10 explicit Todos, the 70% recall mark applies to all Todos (explicit and vague together), when they number 10 or more. With fewer than 10 Todos in all, the gate shows counts without pass or fail, and the owner decides. Precision at least 50% stands. Fixed before the test labels exist, so it cannot follow the result.
- **Second holdout (Q18).** The plan for (u) Q13, built only after a fail: move the label files and `sample.jsonl` of round 1 to `labels/round-1/`; add the 30 round-1 ids to `excluded.txt`; `sample` picks 20 test clips only, quotas short 5, medium 3, long 12, with a new seed. The pool after round 1 holds 28 clips (short 5, medium 5, long 18): the short group has no spare, so no other reading of an unread short clip is allowed.
- **Talk not to keep (Q19).** Talk the speaker marks as not to keep gets no label (GLOSSARY: a Memo is a note the speaker wants to keep). Added to the text-label section of docs/labelling-guide.md with a made-up example.
- **Order (Q20).** This amendment and the guide change are approved and committed before the test reading run. The test run is a fresh Opus 5.5 session and starts only after the owner's approval in that session; it ends with `va labels` and the SHA-256 of `test.jsonl` in LOG.
- **Explicit or vague (Q21).** Set by the verb, as in the guide table: must, remember to, will, I want to, and a request are explicit; should, would like, could, maybe, and a list of nouns with no verb are vague; "maybe" next to a must-verb is vague.
- **Due phrase (Q22).** Any words that fix a time window (a day, a date, a clock time, a week, a month, a season, a year) are a due phrase; words with no fixed window ("joskus", "jossain vaiheessa", "pian", "myöhemmin") are not.
- **One labeller (Q23).** One agent session writes all the test labels; there is no agreement check. The scores are read with this limit. The development labels were written before Q16, Q21 and Q22 and stay as written (LOG).

### Amendment 2026-12-07 (w): label rules and redo of the test labels after the review (owner grilling Q1-Q16)

Status: **APPROVED** by the owner on 2026-12-07 ("approved, A"). Docs only: no code, no run. Written by a fresh session that read no Transcription and no label file, from the LOG entry "Owner grilling Q1-Q16 after the review" (2026-12-07, bcba970) only. Source: the review of 7 test clips on 2026-12-07 (4 of 7 FAIL); the owner accepted all 16 recommendations ("y"). The guide's text-label section gets the rule changes, marked "(w)", with made-up examples only.

Label rules (into docs/labelling-guide.md):

- **Explicit or vague (Q1).** A Todo is explicit only with a listed explicit signal and no softener; else it is vague. In a Todo, a first-person present verb is "will" (explicit). A plain imperative is a request (explicit). This rule sets the value only: a present action is still not a Todo.
- **Must row (Q9).** "joutua" joins the must row. Other unlisted verbs stay vague.
- **Softeners (Q13).** A closed list: vaikka, ehkä, varmaan/varmaankin, jos haluat/jos ehdit, ajattelin että/mietin että, and a question form. A softener makes the Todo vague. Degree or time words (vähän, ainakin, nopeasti) are not softeners. This replaces the (v) Q21 line "maybe next to a must-verb is vague".
- **Garbled places (Q2).** A place is readable when the item holds with a garbled word treated as unknown. Else it is skipped, with no label.
- **Repair (Q14).** A misspelt but clearly same word is not a repair. A different word is a repair.
- **Plans (Q10).** A plan for the family or the child that the speaker will carry out is a Todo.
- **Appointments (Q11).** An appointment of the speaker is a Todo. Its time words are the due phrase.
- **Due phrase outside the Span (Q12).** The due phrase may stand outside the Span: the nearest time words that fix this Todo's window.
- **Request in question form (owner choice A, 2026-12-07).** Not in the grilling entry: the (v) Q21 table lists a request ("voitko ...") as explicit, and Q13 lists a question form as a softener. A request in question form stays explicit. The question-form softener covers the other questions ("pitäiskö ...?"), which are vague. Reading B (each question form vague) was not chosen.

Process:

- **Stop rule (Q3).** Unchanged: the stop rule of the 2026-12-07 review entry in LOG stands.
- **Order (Q4, Q16).** A fresh session that has read no real text writes (w) and the guide change from the LOG entry, with made-up examples only. The owner approves them. No label changes before that.
- **Old test labels (Q5).** Then `labels/test.jsonl` moves to `labels/drafts/test-2026-12-07.jsonl` (mode 600, SHA-256 to LOG). The redo never opens it.
- **Redo (Q6).** A fresh Opus 5.5 session at high effort labels all 20 test clips, after a new owner approval of that reading run.
- **Second review (Q7, Q15).** A second fresh session reviews the same 7 ids by (a) a readable item with no label, (b) the (v) and (w) rules, (c) one account is one Memory and one thing said twice is one label. It relabels each failed clip, with a LOG line each. With 4 or more fails, the result goes to the owner; there is no second redo.
- **Development labels (Q8).** They stay as written.
- **Freeze.** After the second review: the freeze (SHA-256 of `test.jsonl` in LOG), then the owner runs `va backup`. No M4 gate scoring before that.

### Amendment 2026-12-07 (x): one account is one episode (owner grilling Q1-Q9)

Status: **APPROVED** by the owner on 2026-12-07 ("approved"). Docs only: no code, no run, no label change. Written by the session that did the (w) Q6 redo, from this grilling only, with made-up examples; it quotes no real text. Source: a side-agent note that the redo split some long recaps into several Memories, which point (c) of the second review could fail; the owner accepted all 9 recommendations ("y") before the second review started. The guide's text-label section gets the rules, marked "(x)".

Label rules (into docs/labelling-guide.md):

- **Reading (Q1).** "One account is one Memory" means one episode is one Memory. A recap of several episodes gives one Memory per episode. Reading B (a whole recap is one Memory) was not chosen. Reason: the gate counts an Item as a hit only when its Span covers at least 50% of the label Span ((u) Q4), so a label over a whole recap is close to unreachable.
- **Episode (Q5).** A new episode starts when the text moves to another time or place and that part could stand alone as a short account. One continuous time and place is one episode, however many sentences; a comment or reaction inside it stays in it.
- **Broken episode (Q6).** An episode that other talk breaks and the speaker picks up again is one Memory (one thing said twice is one label). The Span is its clearest unbroken piece.
- **When unsure (Q7).** When it is not clear if two parts are one episode or two, write one Memory.

Process:

- **Record (Q2, Q3).** This amendment, the guide lines and a LOG entry, written by the redo session and approved by the owner, are committed before the second review. The second review reads (x) as part of its point (c).
- **No label change now (Q4).** The redo session changes no test label for (x). Only the second review relabels, with a LOG line for each failed clip ((w) Q7).
- **Scope (Q8).** The second review still checks the same 7 ids only. The other 13 test clips keep their labels, written to reading A.
- **Development labels (Q9).** They stay as written ((w) Q8).

### Amendment 2026-12-10 (y): extra ASR trial round

Status: **APPROVED** by the owner on 2026-12-10 ("yes"), with the 3-line margin and the holdout step added after a side-agent note. **RUN 2026-12-10: all arms FAIL** (agent marks, owner confirmed; LOG). Stage 1: G1 passed its name gate, E failed its WER gate. Stage 2: A +2 true lines over W, G1 +1 with a name change. Nothing adopted. Letter (y): (w) and (x) are on the unmerged branch `m4-gate-design` (their text was brought to main on 2026-12-11, LOG). Source: two read-only research runs (docs/research/asr-search-2026-12-10-agy.md, -codex.md) and the owner's choice of all three trials, with stage 2 on Privatemode. Plan: owner-approved plan of 2026-12-10 (LOG).

Goal: test three ASR ideas not tried before. A pass adopts nothing; it only opens a new ADR. Whisper large-v3 stays the ASR of `va transcribe`; ADR 0006 does not change.

- **Clips.** The 9 corrected clips of the 2026-12-01 ASR trials (the keys of that day's Aalto text file). These are tuning clips. The M4 holdout and the frozen test clips stay untouched. The Whisper arm is the stored Transcription.
- **Stage 1, local only; the terminal shows ids and numbers, never text.**
  - A: the stored Aalto 48L text + `Horizon-Labs/punctuation-restoration-small` (Apache-2.0; punctuation only, no change to words or case; plain transformers, no remote code).
  - E: `GetmanY1/wav2vec2-large-ebranch-36l-fi-471k-finetuned` (Apache-2.0), same setup as the Aalto trial.
  - G1: `GAIK-project/whisper-large-v3-fi-dialects`, revision `glossary` (Apache-2.0), converted to CTranslate2 float16, baseline setup, with `Sanasto: <capitalised Name list words>.` as `hotwords` and `condition_on_previous_text` false, so each window gets the prompt in the form the card names. G0: the same model without the list, reported only.
  - Normalised WER and name hits (Sade, Markéta, Kasper, Maya) with `scripts/text_score.py`.
- **Gates to stage 2, fixed now.** A goes. E goes, with the same punctuation, only if its WER is below the Aalto 48L result (61/363); then it replaces A. G1 goes only if it finds more names than Whisper (Sade 0/4, Markéta 0/1, Kasper 2/2, Maya 0/1) with at most one extra false name hit in total.
- **Stage 2.** Arms W (Whisper), A or E (with Name list capitals), and G1 if it passed. At most 27 requests, text only (no audio, Record id or date; payloads checked before the send). Privatemode `glm-5.3-flash`, reasoning `none`, temperature 0.2, attestation, Name list on, prompt `notes2`. The Privatemode gaps accepted under ADR 0006 apply. Outputs stay in mode-600 files in the State root.
- **Judging.** The agent reads the texts, the Corrections and the answers for this task only. It marks every shown summary line true or not true (unsure = not true); the owner confirms only the non-true marks.
- **Pass rule per arm, fixed now.** At least 75% of the shown summary lines true, at least 8 shown, no name or date change (owner grilling Q1/Q2 of 2026-12-01), and at least 3 more true lines than arm W (a margin, because 1-2 lines on 9 tuning clips is normal noise; ROVER passed on tuning clips and failed on the holdout). One run per arm, no prompt edit.
- **After a pass.** A pass on these tuning clips is a hint, not proof. Before any adoption ADR, the arm gets a holdout test on fresh clips with no Correction and no LOG mention, set up as (q), with its rule fixed before the clips are picked.
- **Downloads.** The agent may download the three models (about 6 GB in all, plus a CT2 conversion of about 3 GB) into the State root or the HF cache.

### Amendment 2026-12-10 (z): GAIK glossary test on the (q) holdout clips

Status: **APPROVED** by the owner on 2026-12-10 ("yes, approved"). **RUN 2026-12-10: FAIL** (agent marks, owner confirmed; LOG): G 7 of 12 true (58%) against W 9 of 14 (64%), with a name change. GAIK is closed. Source: owner, 2026-12-10, after (y): GAIK `glossary` found more names than Whisper but wrote the owner's name for "feature"; the owner asked to leave that name out, and has no new clips or time for new Corrections (LOG).

Goal: check on clips not used for GAIK whether the glossary set-up of (y), without the owner's name, gives better summary lines than Whisper. A pass opens an adoption ADR only; it switches nothing.

- **Clips.** The 12 holdout clips of (q) (LOG 2026-12-03, no spare): rec-f14bba14bf0123d9 rec-1c56ab2af739a7c8 rec-fa468ad6349e3454 rec-991751a2fd91d9e1 rec-fb443b88a066fda2 rec-29417befaefc0494 rec-6dcc2b7789b15b5e rec-44b37792fc614a48 rec-799aa2590bf47704 rec-fd4e01903a8413ae rec-15dc5a9f6237244f rec-3f6e211ca28dfed5. Each has one owner Correction. They were used once, for ROVER (q), and never for GAIK or a glossary. Short clips (5-60 s): long family clips are not covered.
- **Arms.** W: the stored Whisper Transcription. G: `models/fi-gaik-glossary` with `whisper_ft_trial.py --glossary --glossary-skip Arttu` (27 Name list words; set-up as (y) G1). One ASR run.
- **Stage 1, reported only.** Normalised WER, and hits of every capitalised Name list word against the Corrections; each extra hit counts as a false name. No gate: G goes to stage 2 whatever the numbers.
- **Stage 2.** The chain of (y): Privatemode `glm-5.3-flash`, reasoning `none`, temperature 0.2, attestation, Name list on, prompt `notes2`, with `--text-file` for G. 24 requests, text only (no audio, Record id or date; payloads checked before the send). The quality gate of `summary_trial.py` applies as in (y); a clip it stops gives no lines in both arms. The Privatemode gaps accepted under ADR 0006 apply. Outputs in mode-600 files in the State root.
- **Judging.** As (y): the agent reads the texts, Corrections and answers for this task only and marks every shown summary line true or not true (unsure = not true; a name with one wrong letter or a missing accent is fine, a different name is a change); the owner confirms only the non-true marks. Not blind.
- **Pass rule, fixed now.** G passes when all hold: at least 75% of its shown lines true; at least 8 shown; no name or date change; at least 3 more true lines than W. One run per arm, no prompt edit, no change of the skip list after stage 1.
- **After.** Fail: GAIK is closed; the model folders may be deleted. Pass: an adoption ADR for the owner (what `va transcribe` would run, the Name list as glossary, long clips untested), before any code in `va`.

### Amendment 2026-12-10 (aa): Chirp 3 text replay and three hosted ASR arms on the 17 clips

Status: **APPROVED** by the owner on 2026-12-10 (grilling Q1-Q17, all accepted; Q5 changed to add OpenAI and Soniox; Q14 OpenRouter). **RUN 2026-12-11 (agent marks, owner confirmed; LOG): C PASS (21 of 25 true, +5 over W 16 of 20, 4 non-true); S FAIL (16 of 18, +0); O FAIL (15 of 20, a name insertion); M FAIL (14 of 20, name changes).** Changes during the run (owner): S ran in the EU region after approval; O ran without ZDR (OpenRouter offers no ZDR endpoint for `gpt-transcribe`). Source: docs/research/cloud-asr-2026-12-10.md. Privacy bar: (ab). Amendment (h) is replaced by arm O (gpt-4o-transcribe shuts down on 2027-02-26).

Goal: compare four ASR texts against Whisper on the same chain and rule. A pass opens a holdout step only; it switches nothing.

- **Clips.** The 17 clips of runs (e), (f), (g), (k) (`<State root>/summary-trials/pm-g/ids.txt`), all of them, as the original MP3 files (no conversion; largest 2.4 MiB). Tuning clips. rec-a6ed50e5dbc87e21 is left out of the counts.
- **Arms.**
  - W: the stored Whisper Transcription.
  - C: the stored Chirp 3 text of run (g) (`chirp3-20261202-000312.json`). No upload.
  - M: Gemini 3.5 Flash through OpenRouter (Responses API, `input_audio`), provider pinned to `google-vertex`; fixed prompt: transcribe word for word into standard written Finnish, Czech speech in Czech, no summary, no added words. Temperature 0.
  - O: OpenAI `gpt-transcribe` through OpenRouter's `/api/v1/audio/transcriptions`, `provider.zdr = true`, language unset (automatic).
  - S: Soniox `stt-async-v6`, direct, **EU region** (owner 2026-12-11: wait for the EU project request to be approved; no run in the default region), language hints fi and cs; each file and transcription deleted by API right after its clip. The owner pays the $10 minimum. S runs later than M and O; it is judged against the same W marks, because the chain does not change.
  - No Name list, prompt words or terms in any ASR arm (run (z)). The LLM step keeps the Name list.
- **Privacy, under (ab).** OpenRouter (OpenRouter, Inc., New York): input/output logging off (default); audio not kept beyond routing; no training; zero retention required for the OpenAI group; Safety Retention allowed for Google (Vertex keeps classifier-flagged prompts up to 90 days, no training; owner accepted in Q1). Soniox: no training on Customer Content; data deleted by API after each clip. Keys in mode-600 files in the State root.
- **Order.** (1) W and C through the chain now. (2) Build: OpenRouter support for M and O, a Soniox script, tests with fake clients (no network). (3) One probe of M with a synthetic espeak clip of fictional text; no real audio is sent before it shows that Gemini 3.5 Flash accepts audio on OpenRouter. If it does not, M is dropped or moves to a direct Vertex project under a new amendment. (4) M, O, S on the 17 clips, then the same chain.
- **Stage 1, reported only.** Normalised and strict WER against the Corrections; name hits for every capitalised Name list word (extra hits count as false names).
- **Stage 2.** The chain of (y): Privatemode `glm-5.3-flash`, reasoning `none`, temperature 0.2, attestation, Name list on, prompt `notes2`, `--text-file` for C, M, O, S. Text only, payloads checked before the send. W from step (1) is the baseline for all arms; the chain does not change between steps.
- **Judging.** The agent marks every shown summary line against the Corrections; the owner confirms only the non-true marks.
- **Pass rule per arm, fixed now.** At least 75% of the shown lines true; at least 8 shown; no name or date change; at least 3 more true lines than W; no more non-true lines than W. One run per arm, no prompt edit. Four new arms give four chances to win by luck: a pass means "go to holdout" only.
- **After.** No pass: Chirp 3, Gemini, OpenAI and Soniox are closed. A pass: a holdout test on the 12 (q) clips under its own amendment, before any adoption ADR. ElevenLabs is closed under (ab).

### Amendment 2026-12-10 (ab): privacy bar for one-off cloud ASR tests

Status: **APPROVED** by the owner on 2026-12-10 ("eu-only is not necessary as long as no data is held by the company or used for model training"; "logging prompts for a week or two is not an issue as long as it's not held forever and used to train data").

- For one-off cloud ASR tests, processing outside the EU/EEA is allowed. It replaces the EU-only default of the earlier ASR amendments for new tests.
- The bar: (1) the provider's own terms say the audio and transcript are not used for training, by default or by an opt-out the owner sets before the test; (2) the provider keeps them for no time, or only for a stated, limited time (for example abuse monitoring of a week or two); terms that allow keeping them with no stated limit fail; (3) the terms accept a private individual.
- Each test still needs its own lettered amendment with the owner's approval, naming the clause that meets the bar. Privatemode for the LLM step (ADR 0006) and AGENTS.md privacy defaults for the product do not change.
- Seen against the bar (docs/research/cloud-asr-2026-12-10.md): OpenAI `/v1/audio/transcriptions` (retention "None", no training): meets it. Google Speech-to-Text / Chirp 3 (no logging by default): meets it. Vertex AI Gemini: abuse-logging period to be checked. ElevenLabs self-serve: fails (may keep content with no obligation to delete; trains by default unless opted out).

### Amendment 2026-12-11 (ac): Chirp 3 holdout test on the (q) clips

Status: **APPROVED** by the owner on 2026-12-11 ("yes"). **RUN 2026-12-11: FAIL** (agent marks; owner confirmed; LOG): C 9 of 15 true (60%), +0 over W, 6 non-true against W 5; one clip came back as a phrase-set loop. Chirp 3 is closed. Source: (aa) result (LOG 2026-12-11): the stored Chirp 3 text passed on the 17 tuning clips (21 of 25 true, +5 over W); (aa) and (y) require a holdout before any adoption ADR.

Goal: check on clips never sent to Chirp 3 whether its text gives better summary lines than Whisper. A pass opens an adoption ADR only; it switches nothing.

- **Clips.** The 12 (q) holdout clips (list in (z)). Each has one owner Correction. Used for ROVER (q) and GAIK (z); never sent to any cloud ASR. Short clips (5-60 s): long family clips stay untested.
- **Arms.** W: the stored Whisper Transcription; its (z) stage 2 answers and owner-confirmed marks are reused (9 of 14 true, 5 non-true; same chain), so W sends nothing new. C: Chirp 3 with the set-up of run (g), unchanged: `scripts/chirp_asr_trial.py --vocab --send-audio`, Speech-to-Text V2, endpoint `eu-speech.googleapis.com`, location `eu`, `chirp_3`, `fi-FI`, ffmpeg FLAC pieces of 55 s at most, the capitalised Name list words (28, sha256 e5d7332e) as an inline phrase set. The phrase set is kept because the (aa) arm C text was made with it (the (aa) line "no Name list in any ASR arm" did not hold for C). Risk seen: in (z), a word list made GAIK write listed names for similar words; in (aa) stage 1 C had 2 extra "Mami" hits.
- **Privacy, under (ab).** Google Speech-to-Text does not log audio or transcripts by default; the project does not opt in to data logging; no training without that opt-in. The owner makes a new Google Cloud project (Speech-to-Text API on, billing, no data logging) and a token in `<State root>/google.key` (mode 600: access token line 1, project id line 2). After the run the owner deletes the project; the agent deletes the key file. What leaves the machine: the audio of 12 clips (the owner's voice, a young child and others), the account details, the PC's IP address.
- **Stage 1, reported only.** Normalised WER, and hits of every capitalised Name list word against the Corrections; extra hits count as false names.
- **Stage 2.** The (y)/(z)/(aa) chain: Privatemode `glm-5.3-flash`, reasoning `none`, temperature 0.2, attestation, Name list on, prompt `notes2`, `--text-file` for C. At most 12 requests, text only; payloads checked before the send (no Record id, no ISO date). A clip the quality gate stops gives no lines (in (z) W, rec-fb443b88a066fda2 was stopped).
- **Judging.** As (aa): the agent reads texts, Corrections and answers for this task only and marks every shown summary line true or not true (unsure = not true; a name with one wrong letter or a missing accent is fine; a different or inserted name is a change); the owner confirms only the non-true marks. Not blind.
- **Pass rule, fixed now.** C passes when all hold: at least 75% of its shown lines true; at least 8 shown; no name or date change; at least 3 more true lines than W (12 or more); no more non-true lines than W (5 or fewer). One run, no prompt edit, no change of the phrase set after stage 1.
- **After.** Fail: Chirp 3 is closed; Whisper large-v3 stays. Pass: an adoption ADR for the owner (cloud ASR in `va transcribe` against the local-first default and ADR 0006, cost, a token that lasts an hour, long clips untested, Soniox as the privacy-clean second choice), before any code in `va`.

### Amendment 2026-12-11 (ad): plain Chirp 3 (no phrase set) on the (q) clips

Status: **APPROVED** by the owner on 2026-12-11 ("yes"). **RUN 2026-12-11: FAIL** (agent marks; owner confirmed; LOG): 10 of 13 true (77%), +1 over W, 3 non-true. Chirp 3 is closed. Source: owner, 2026-12-11, after the (ac) FAIL: "try without phrase set once more before giving soniox one more chance". In (ac), the phrase set caused a loop clip and a "Maija" line.

- **Set-up.** As (ac), with one change: `scripts/chirp_asr_trial.py --send-audio` without `--vocab` (no phrase set). Same project `va-chirp-20261211` (new access token from the owner), endpoint `eu-speech.googleapis.com`, location `eu`, `chirp_3`, `fi-FI`, the same 12 (q) clips, the same chain, W reused from (z), the same judging.
- **Pass rule, fixed now.** As (ac): at least 75% shown lines true; at least 8 shown; no name or date change; 12 or more true lines (W 9 + 3); 5 or fewer non-true lines. One run.
- **Caveat.** The clips are no longer unseen for Chirp 3 ((ac) used them; the agent has read the (ac) Chirp lines). There are no other fresh clips with Corrections. A pass leads only to an adoption ADR draft that states this; a fail closes Chirp 3 for good.
- **Privacy.** As (ac), under (ab). After the run the owner deletes the project; the agent deletes `google.key`.

### Amendment 2026-12-11 (ae): Soniox holdout test on the (q) clips

Status: **APPROVED** by the owner on 2026-12-11 ("yes"). **RUN 2026-12-11: FAIL** (agent marks, owner confirmed; LOG): 9 of 13 true (69%), +0 over W. Soniox is closed; the ASR search ends; Whisper large-v3 stays. Source: owner, 2026-12-11 ("draft soniox holdout"), after Chirp 3 closed. In (aa), Soniox S had the best normalised WER of the new arms (25.5% against Whisper 30.1%) and the fewest non-true lines (2 against W 4), but failed the +3 margin (16 true, like W).

Goal: one more chance for Soniox on clips never sent to it. A pass opens an adoption ADR draft only; it switches nothing.

- **Clips.** The 12 (q) clips (list in (z)). Never sent to Soniox; sent to Google in (ac) and (ad). The agent has read the Whisper, GAIK and Chirp lines of these clips, not any Soniox text.
- **Arms.** W: reused from (z) (9 of 14 true, 5 non-true; owner-confirmed marks). S: `scripts/soniox_asr_trial.py --send-audio`, the (aa) set-up unchanged: `stt-async-v6`, host `api.eu.soniox.com` (EU project key, mode 600), language hints fi and cs, no context or terms, original MP3, file and transcription deleted after each clip.
- **Stage 1, reported only.** Normalised WER and Name list hits (extra hits = false names).
- **Stage 2.** The (y)/(z)/(aa) chain: Privatemode `glm-5.3-flash`, reasoning `none`, temperature 0.2, attestation, Name list on, prompt `notes2`, `--text-file`. At most 12 requests, text only, payloads checked (no Record id, no ISO date).
- **Judging.** As (ac): agent marks every shown line (unsure = not true; one wrong letter or a missing accent is fine; a different or inserted name is a change); the owner confirms only the non-true marks.
- **Pass rule, fixed now.** At least 75% shown lines true; at least 8 shown; no name or date change; 12 or more true lines (W 9 + 3); 5 or fewer non-true lines. One run, no prompt edit.
- **Privacy, under (ab).** Soniox: no training on Customer Content (terms section 4); EU processing and storage; deleted by API after each clip (30-day automatic deletion otherwise). After the run the owner may delete the EU project and key; the agent then deletes `soniox.key`.
- **After.** Fail: Soniox is closed; Whisper large-v3 stays and the ASR search ends. Pass: an adoption ADR draft for the owner (cloud ASR in `va transcribe` against the local-first default and ADR 0006, cost about $0.10/h, long clips untested, numbers written as digits), before any code in `va`.

### Amendment 2026-12-11 (af): child-talk prompt arm for the M4 separate Todo pass (LLM trial round step 0d)

Status: **APPROVED** by the owner on 2026-12-11 ("approved"). **RUN 2026-12-11: FAIL, no win** (LOG): all Todos 20/31, precision 42/84 (50.0%), 23 of 40 added Todos with no Label, date flags 0, no failed chat. Source: LLM trial round plan (`docs/plans/2026-12-11-llm-trial-round.md`), owner grilling Q1-Q10 and Q1-Q6 of 2026-12-11 (LOG). Step 0 found that 10 of the 16 false additions of the separate pass are model-made, mostly present actions or play said to the child. Step 0c found that 11 of the 13 misses on the redo Labels are vague Todos, outside the explicit-only prompt; its skip rule fired, so no model arm runs after this step.

Goal: test whether one prompt rule for child talk cuts false additions without losing Todo hits. A pass opens the holdout amendment only; it switches nothing.

- **Prompt arm.** Name `m4-todo-only-child`, SHA-256 `c773f71d0c6f550df598cac75a05c661da374b9d2dddf53522bae559090160d3`. It is the committed prompt `m4-todo-only` (SHA-256 `a75c2813c676c6c2ebbd9c6cfede87f00e3671d3d6495333fa01fad2a13b753b`, unchanged) with this rule inserted by one exact replace, after the line "An idea, a conditional wish, an action already happening, or a vague possibility is not an explicit Todo.":

  > An action done now, with or for a child, is not an explicit Todo. This includes play and an instruction to the child for this moment, such as "now we put your shoes on", "let's build a tower" or "give me the red block". This rule does not cover a later plan with or for the child, also when its verb is in the present tense, such as "tomorrow I take the child to the pool".

  The examples are made up; no Transcription text was read to write them. The last sentence keeps the (w) Q10 rule: a plan for the child that the speaker will carry out later stays a Todo.
- **Model.** Privatemode `glm-5.3-flash`, reasoning `none`, temperature 0.2 (fixed in `cloud.py`), attestation. No new model, so ADR 0006 does not change.
- **Pipeline.** As the plan's "Fixed for every arm": notes2 schema, Name list (SHA-256 `e5d7332e…`), literal-Span rule, Items checks, append to the stored notes2 Items, dedup, scorer. `scripts/todo_pass_trial.py`.
- **Clips.** The 20 former test clips of round 1 only (`run --test-only`): 20 chats, text only. The 10 development clips get no chat and no file. Round 2 (holdout) is not touched.
- **What leaves the machine per clip.** The Whisper text, the prompt, the notes2 schema and the Name list entries whose word occurs in the text (ADR 0006 Q2). No Record id, date or time. Attestation is checked before the first chat. The ADR 0006 gaps accepted by the owner apply. Each send gets a line in `cloud-sends.jsonl`; the trial files are mode 600 in a mode-700 folder in the State root.
- **Scoring.** `replay` on the frozen redo Labels `labels/test.jsonl`, SHA-256 `832ac8f58d2c6d84f32af9b0d9a1f756022e9df40b01b69377ebca8c9252fb06` (LOG 2026-12-07), with the scorer's own match code. Counts and ids only in chat. Baseline (step 0 replay of the old prompt): all Todos 18/31, precision 39/76, 18 of 32 added Todos with no Label, date flags 0.
- **Pass rule, fixed now (all four marks).** All-Todo recall 22/31 or more; precision over all types 50% or more; false additions (added Todos with no Label) 17 or fewer; date flags 0. Fewer false additions alone is not a pass.
- **A pass is unlikely (recorded before the run).** The prompt asks for explicit Todos only, and 11 of the 13 misses are vague: the expected recall is at most about 20/31. This step mainly tests whether the rule cuts false additions.
- **Win rule (Q8).** The new prompt wins when it gives fewer than 18 false additions and all-Todo recall 18/31 or more. This matters only if the owner reopens the model arms (the step 0c skip rule closed them): they would then use the winning prompt, and the two prompts are never mixed across model arms.
- **One run.** No prompt edit after the first send. Chat failures, as the script handles them: an offline or timeout error after a good attestation keeps that clip's baseline (0 added Todos), saves the file and is listed in `chat_failed_clips`; an attestation failure triggers an attestation-only check, and the run resumes by itself (at most 4 times); any other chat error stops the run (exit 4), and it resumes by hand on the same folder (`--folder`).
- **Failed chats (added by the agent after the grilling, fixed before the run).** A kept baseline adds no Todos, so it lowers the false-addition count. A verdict (pass or win) needs `chat_failed_clips` empty. A failed clip is re-sent once: its file is removed and the run resumes on the same folder. If it fails again, the counts are reported with no verdict, and the owner decides.
- **After.** A pass: the holdout amendment for the sealed Round 2 clips (plan Q9), before any adoption. No pass: the result goes to the owner, with the scope question (a rule that also returns vague Todos) as its own decision.

### Amendment 2026-12-11 (ag): vague-Todo scope prompt and a control run (LLM trial round, after step 0d)

Status: **APPROVED** by the owner on 2026-12-11 ("approved"). **RUN 2026-12-11: scope arm FAIL, WINS** (LOG): scope 22/31, precision 43/91 (47.3%), 29 of 47 added Todos with no Label, date flags 0; control 13/31, 35/77, 23 of 33. Source: (af) FAIL; owner grilling Q1-Q15 after step 0d and the rule-text grilling Q1-Q5 (2026-12-11, all accepted; plan section "After step 0d"). 11 of the 13 Todos missed on the redo Labels are vague (step 0c), and the explicit-only prompt excludes them, so no model can reach recall 22 with it.

Goal: test whether a prompt that also returns vague Todos raises recall; measure run-to-run noise with a control run. A pass opens the holdout amendment only; it switches nothing.

- **Scope arm.** Prompt `m4-todo-vague`, SHA-256 `4f1d815647c939400a99e819dcb7ab60be4b06513ed5e122adc4dfcca4468964`: the committed `m4-todo-only` (`a75c2813c676c6c2ebbd9c6cfede87f00e3671d3d6495333fa01fad2a13b753b`, unchanged) with two exact replaces. The child-talk rule of (af) is not in it. (1) "return only explicit Todos." becomes "return explicit and vague Todos." (2) After the line "An idea, a conditional wish, an action already happening, or a vague possibility is not an explicit Todo.":

  > An action already happening is not a Todo at all. A vague Todo is a later action said with a soft word, such as should, would like, could or maybe (in Finnish for example "pitäisi", "voisi", "ehkä", "varmaan", "ajattelin että"), or said as a question. A list of things to buy, bring or get, with no verb, is also vague: one Todo per entry. Examples: "we should fix the gate", "maybe I'll call grandma next week", "should we buy new boots?", "milk, bread, batteries". Return vague Todos as well. If no later action is said at all, it is not a Todo. In the summary of a vague Todo, keep the soft word (for example "maybe").

  Made-up examples; the Finnish words come from the labelling guide's vague row and softener list. Schema and the `unsure` rule do not change.
- **Control arm.** The old prompt `m4-todo-only` (`a75c2813…`), once more. Reported only: no pass and no win count on it.
- **Both arms.** Privatemode `glm-5.3-flash`, reasoning `none`, temperature 0.2, attestation, Name list `e5d7332e…`, the pipeline of the plan ("Fixed for every arm"), `scripts/todo_pass_trial.py run --test-only`: the 20 former test clips of round 1, 40 chats, text only (ADR 0006 Q2: no Record id, date or time). The ADR 0006 gaps apply. Round 2 (holdout) is not touched. Control first, then scope.
- **Scoring.** `replay` on `labels/test.jsonl`, SHA-256 `832ac8f58d2c6d84f32af9b0d9a1f756022e9df40b01b69377ebca8c9252fb06`. Counts and ids only.
- **Pass rule (scope arm, all four marks, unchanged).** All-Todo recall 22/31 or more; precision 50% or more; false additions (added Todos with no Label) 17 or fewer; date flags 0.
- **Win rule (Q6).** The scope prompt wins when its all-Todo recall (typed) is at least the control run's + 2. Then the model arms of (ah) use it; else they use `a75c2813…`. False additions do not count for the win.
- **Chat failures.** As (af): an offline or timeout error after a good attestation keeps the baseline and is listed; a verdict needs `chat_failed_clips` empty; a failed clip is re-sent once (file removed, resume on the same folder); a second failure gives counts with no verdict, and the owner decides. Attestation stops resume on the same folder.
- **One run per arm.** No prompt edit after the first send.
- **After.** A pass: the holdout amendment for the sealed Round 2 clips. Either way: ADR 0005 (ah) for at most 4 model arms and the ADR 0006 zero-retention amendment, each with the owner's "approved" (plan).

### Amendment 2026-12-11 (ah): model arms for the M4 separate Todo pass (LLM trial round)

Status: **APPROVED** by the owner on 2026-12-11 ("approved"). **Arm 1 RUN 2026-12-11: FAIL** (LOG): GLM-5.3 `low`, mean all-Todo recall 23.0/31, pooled precision 135/246 (54.9%), mean false additions 18.0 (mark 17 or fewer), date flags 0, no failed chat. **Arm 2 FAIL** (Gemma 4 31B, 2 runs, run 3 skipped by the owner: mean false additions 31.0, pooled precision 47.9%). **Arm 3 FAIL** (Claude Opus 5.5: mean recall 24.0, pooled precision 142/266 = 53.4%, mean false additions 22.3). **Arm 4 FAIL** (GPT-6.1 Sol, 1 run, runs 2-3 skipped by the owner: recall 27/31, precision 50/154 = 32.5%, 85 false additions). **No arm passes: the round ends** (LOG). Needs the ADR 0006 amendment of 2026-12-11 ("Trial models and the zero-retention bar") APPROVED too. Source: owner grilling Q1-Q15 after step 0d (plan "After step 0d"); (ag) result (the scope prompt wins); owner "yes" to 3 runs per arm after a side-agent note on noise (the same set-up gave 18/31 on 2026-12-05 and 13/31 in the (ag) control).

Goal: find a model that, with the scope prompt, meets all four marks on the 20 tuning clips. A pass opens the holdout amendment only; it switches nothing.

- **Prompt.** `m4-todo-vague`, SHA-256 `4f1d815647c939400a99e819dcb7ab60be4b06513ed5e122adc4dfcca4468964` (the (ag) winner). Same pipeline, schema, Name list `e5d7332e…`, literal-Span rule, Items checks, merge and scorer as every arm.
- **Arms, in this order (stop at the first pass).** Reasoning `low` for all.
  1. Privatemode `glm-5.3`, temperature 0.2, attestation (as (ag)).
  2. OpenRouter `google/gemma-4-31b-it`, pinned endpoint `amazon-bedrock/us-east-2` (answer must name "Amazon Bedrock"), temperature 0.2.
  3. OpenRouter `anthropic/claude-opus-5.5`, pinned `google-vertex/global` ("Google"); no temperature sent (the endpoint lists none; model default).
  4. OpenRouter `openai/gpt-6.1-sol`, pinned `azure` ("Azure"); no temperature sent. Sol is the higher GPT-6.1 tier (Terra is the mid tier); both have Azure ZDR endpoints.
- **OpenRouter request (Q13), enforced in `scripts/todo_pass_trial.py`.** `provider`: `order` and `only` = the pinned endpoint, `allow_fallbacks` false, `require_parameters` true, `zdr` true, `data_collection` "deny"; `reasoning: {"effort": "low"}`; the same messages and JSON schema as Privatemode. The script refuses an OpenRouter arm without `--owner-confirmed-zdr-only`: before arm 2 the owner switches on "ZDR only" for both model groups in the OpenRouter privacy settings and says so in chat. An answer from another provider stops the run. Key: `<State root>/openrouter.key`, mode 600. Before arm 2 the agent re-reads the OpenRouter ZDR endpoint list for the three endpoints (`safety_retention` false) the same day; a change stops the round and goes to the owner.
- **Runs.** 3 runs per arm, each in its own trial folder (`run --test-only`, 20 former test clips, 20 chats per run). At most 240 chats in all. Round 2 (holdout) is not touched.
- **Scoring.** `replay` of each run on `labels/test.jsonl`, SHA-256 `832ac8f58d2c6d84f32af9b0d9a1f756022e9df40b01b69377ebca8c9252fb06`. Counts and ids only.
- **Pass rule per arm, fixed now (all four, over its 3 runs).** Mean all-Todo recall (typed) 22/31 or more; precision 50% or more, pooled (hits and Items summed over the 3 runs); mean false additions (added Todos with no Label) 17 or fewer; date flags 0 in every run.
- **Chat failures.** Privatemode: as (af) (a kept baseline is re-sent once; a verdict needs `chat_failed_clips` empty). OpenRouter: there is no attestation, so any failed chat stops the run with no file for that clip; it resumes on the same folder (`--folder`). Attestation stops resume on the same folder.
- **One set-up per arm.** No prompt or setting change after the first send of an arm.
- **Cost (estimate).** One run is about 28 500 input and 3 200 output tokens plus reasoning. Per 1M tokens: GLM-5.3 €1.55 / €5.74; Gemma 4 31B (Bedrock) $0.14 / $0.40; Claude Opus 5.5 $4 / $20; GPT-6.1 Sol $2 / $10. All 12 runs: under about $2.
- **After.** A pass: the holdout amendment for the sealed Round 2 clips, with the same arm and the same rule shape, before any adoption ADR. No pass after arm 4: the round ends and goes to the owner.

### Amendment 2026-12-11 (ai): GLM-5.3 2-of-2 vote for the M4 separate Todo pass (extraction quality round)

Status: **APPROVED** by the owner on 2026-12-11 ("yes" to the approval question). **RUN 2026-12-11: FAIL** (LOG): pairs (`i4y0joq9`, `4p2suy9o`) and (`9b2mr117`, `c52zi7yy`); mean all-Todo recall 21.0/31 (20, 22; mark 22), pooled precision 84/150 (56.0%), mean false additions 14.0 (13, 15), date flags 0; `chat_failed_clips` empty after one re-send of 5 clips. **The round ends**: next is a prompt plan for Span length and child-scene talk. Source: owner grilling Q1-Q10 on 2026-12-11 (plan `docs/plans/2026-12-11-extraction-quality-round.md`, "Grilling answers"; LOG). It follows (ah), where no arm passed. Offline evidence (hypothesis, chosen after the runs): on the 4 saved GLM-5.3 runs, a 2-of-2 vote gives recall 22.2 [21-23], precision 58.2%, false additions 12.4 [8-17], and 9 of 12 ordered run pairs pass. Two disjoint voted pairs (Q10), judged on the mean: recall 21.5-23.0, precision 57.0-59.3%, false additions 11.5-13.5; 10 of 12 combinations pass. Without a vote, 2 of the 4 single runs already meet all four marks (false additions 22, 16, 22, 16): one draw is noisy, so the verdict uses a mean, as in (ah).

Goal: one fixed set-up that meets all four marks on the 20 tuning clips. A pass opens the holdout amendment only; it switches nothing.

- **Set-up.** As (ah) arm 1: Privatemode `glm-5.3`, reasoning `low`, temperature 0.2, attestation, prompt `m4-todo-vague` (SHA-256 `4f1d8156…`), Name list `e5d7332e…`, literal-Span rule, Items checks, merge and scorer unchanged.
- **Runs.** 4 fresh runs, each in its own trial folder (`run --test-only`, 20 former test clips, 20 chats per run), in time order. Pairs: (run 1, run 2) and (run 3, run 4). Each folder goes to the LOG before the next run starts. At most 100 chat requests in all. Round 2 (holdout) is not touched.
- **Vote rule, fixed now.** k = 2, n = 2, within each pair. An added Todo of the first run of a pair is kept when the second run has an added Todo in the same clip whose Span shares at least one character with it (positions as the scorer finds them). Kept Items keep the Span, Summary line and fields of the first run. Baseline Items stay as they are. New code in `scripts/todo_pass_trial.py` (a `vote` step on two folders), with tests on synthetic data, in its own slice before the send.
- **Pass rule, fixed now (all four, over the 2 voted sets).** Mean all-Todo recall (typed) 22/31 or more; precision 50% or more, pooled (hits and Items summed over the 2 voted sets); mean false additions (kept added Todos with no Label) 17 or fewer; date flags 0 in both voted sets. Labels `labels/test.jsonl`, SHA-256 `832ac8f58d2c6d84f32af9b0d9a1f756022e9df40b01b69377ebca8c9252fb06`. Counts and ids only.
- **Secondary lines (no effect on the verdict; grilling Q2, Q4, Q5, Q9).** Computed after the send from the saved folders; not needed before it. Each run alone and each voted set alone; hits under the relaxed rule (50% of the shorter Span) and a duplicate count; false additions per recorded minute; Todos shown and Todos shown with no Todo Label; fragments (added Todos that overlap a Todo Label by less than 50%); Memory and Memo typed hits. The match rule of (u) Q4 stays the gate rule.
- **Chat failures.** As (af) and (ah) arm 1: a kept baseline is re-sent once; a verdict needs `chat_failed_clips` empty in all 4 runs; an attestation stop resumes on the same folder. A run stops when one clip fails twice or after 8 tries (the (ah) `arm.sh` rule).
- **One set-up.** No prompt, setting or vote-rule change after the first send. No fifth run and no third pair to pass.
- **Cost (estimate).** About 114 000 input and 12 800 output tokens plus reasoning: under EUR 0.20.
- **After.** A pass: the holdout amendment for the sealed Round 2 clips, with the same set-up and vote, and the false-addition mark as a rate: 17 / 131.6 tuning minutes = 0.129 per recorded minute (grilling Q4). Minutes are the last Whisper segment end per clip, summed; the holdout counts its minutes the same way. A fail: the round ends; the next round is a prompt plan for Span length and child-scene talk (grilling Q6, Q7), before any new host.
- **Not in this amendment.** No Gist measure (grilling Q8). No Memory work (grilling Q9: 14 of 22 Memory Labels sit in 4 long clips that `notes2` marks `unclear` as a whole). No Label change (grilling Q6: 1 Label question in 16 places read).

### Amendment 2026-12-11 (aj): Span length and child-scene rules for the M4 separate Todo pass (Todo prompt round)

Status: **APPROVED** by the owner on 2026-12-11 ("approved"). **RUN 2026-12-11: PASS on all four marks, WIDTH FLAG SET** (LOG): runs `5w76rqpy`, `b3m0p3xd`, `pj_ysljz`, `5he12r2o`; mean all-Todo recall (typed) 24.0/31 (25, 23, 24, 24), pooled precision 176/293 (60.1%), mean false additions 10.25 (9, 13, 8, 11), date flags 0; `chat_failed_clips` empty in all 4 after one re-send. Gate-minus-strict recall gap 4, 3, 2, 4: mean 3.25 (limit 3; control 2.0). Per this amendment the flagged pass goes to the owner; no holdout amendment is drafted. Source: owner grilling Q1-Q8 on 2026-12-11 (plan `docs/plans/2026-12-11-todo-prompt-round.md`, "Grilling answers"); owner "ok" to the rule text and its SHA-256 on 2026-12-11 (slice 2). It follows (ai), where the 2-of-2 vote failed on recall. Same host and model as (ah) arm 1: the ADR 0006 amendment of 2026-12-11 covers them; no new ADR 0006 amendment.

Goal: one prompt change that meets all four marks of (ah) on the 20 tuning clips, with single runs. A pass opens the holdout amendment only; it switches nothing.

- **Prompt.** `m4-todo-span-child`, SHA-256 `70aaae555e79e62f5091bc84cbb1a2576e2a0e261ea7bbeb0ea8d3ea1542c8eb`: `m4-todo-vague` (`4f1d8156…`) with two exact replaces in `scripts/todo_pass_trial.py`, each with an anchor-count guard. Rule S (Span length) replaces "that identifies the individual action or list entry." with the whole-Todo Span rule and its list exception. Rule C (child-scene talk) follows the vague-Todo rule: an action done now with or for a child is not a Todo, also with a soft word; a later plan for the child stays a Todo. Made-up examples only; no Transcription text was read to write them. Schema, Name list `e5d7332e…`, literal-Span rule, Items checks (the A4 question drop too), merge and scorer unchanged.
- **Set-up.** Privatemode `glm-5.3`, reasoning `low`, temperature 0.2, attestation (as (ah) arm 1 and (ai)).
- **Runs.** 4 fresh runs, each in its own trial folder (`run --test-only --prompt m4-todo-span-child`, 20 former test clips, 20 chats per run), in time order. Each folder goes to the LOG before the next run starts. At most 100 chat requests in all, re-sends included. Round 2 (holdout) is not touched.
- **Pass rule, fixed now (all four, over the 4 runs; no vote).** Mean all-Todo recall (typed) 22/31 or more; precision 50% or more, pooled (hits and Items summed over the 4 runs); mean false additions (added Todos with no Label) 17 or fewer; date flags 0 in every run. Labels `labels/test.jsonl`, SHA-256 `832ac8f58d2c6d84f32af9b0d9a1f756022e9df40b01b69377ebca8c9252fb06`; `replay` per run. Counts and ids only.
- **Width flag, fixed now (not a fifth mark).** Set when the mean gate-minus-strict recall gap over the 4 runs is above 3 (strict rule: overlap at least 50% of the longer Span; control: 2 in each of the 8 saved runs). A flagged pass goes to the owner before any holdout amendment. The limit was chosen after the control data existed.
- **Control.** The 8 saved GLM-5.3 `low` runs on `m4-todo-vague` (3 of (ah) arm 1, `cr9rdc11`, and the 4 (ai) runs). If the first send is after 2026-12-18, this amendment needs an update for 2 fresh control runs first. The control feeds the diagnostic lines only; the verdict uses the fixed marks.
- **Secondary lines (no effect on the verdict).** `scripts/todo_pass_trial.py lines … --pairs` on the 4 runs: all (ai) lines per run and per voted pair (runs 1+2, 3+4), plus the diagnostic lines. Rule S: span miss class (control 4.4), fragments (4.6), relaxed minus gate recall (4.4), gate minus strict recall (2.0), added Span median and p90 (39-47 / 66-78), added Todos that cover 2+ Todo Labels (1), literal-Span drops (0-3). Rule C: false additions at the step 0 child places (2.4), isolated false additions (9.25). Each rule is judged only by its own line. A 4-run mean moves by about 1.5 false additions by chance.
- **Expected result (hypothesis, recorded before the send).** If rule S turns half the span misses and half the fragments into hits and rule C removes half the child places: recall about 24.8, false additions about 16.4. The sentence-widening proxy gives recall about 23.0 and false additions about 18.4 (a fail). A pass is possible, not likely.
- **Chat failures.** As (ai): a kept baseline is re-sent once; a verdict needs `chat_failed_clips` empty in all 4 runs; an attestation stop resumes on the same folder. A run stops when one clip fails twice or after 8 tries.
- **One set-up.** No prompt, setting or rule change after the first send. No fifth run.
- **Cost (estimate).** 80 chats plus at most 20 re-sends: about 114 000 input and 12 800 output tokens plus reasoning (the prompt grows by about 150 tokens per chat): under EUR 0.20.
- **After.** A pass with no width flag: a holdout amendment for the sealed Round 2 clips, with the same set-up (prompt, model, 4 single runs judged on the mean): recall 70% of the Todo Labels, precision 50%, false additions 0.129 per recorded minute, date flags 0, and the width flag. One holdout trial only; it needs the owner's "approved". A fail: the M4 Todo pass work stops until the pilot review on 2027-01-05; an option then is a bounded read of the 4 Todo Labels missed in all runs (owner approval; ids and classes only).

### Amendment 2026-12-11 (ak): holdout trial of `m4-todo-span-child` on Round 2

Status: **APPROVED** by the owner on 2026-12-11 ("yes" to the approval question; H1 and H2 answered "yes" the same day). Nothing is built or sent under it yet; each step of the build chain needs its own approval. Source: (aj) passed on all four marks with the width flag set (LOG 2026-12-11); the owner chose to draft this amendment ("approved" to option (a), 2026-12-11) instead of a stop until 2027-01-05. The flag stays a reported line here. Same host and model as (aj): the ADR 0006 amendment of 2026-12-11 covers them.

Goal: one holdout trial of the (aj) set-up on unseen clips. A pass opens an adoption decision only; it switches nothing. A prompt, setting or rule change after the first holdout send makes Round 2 a tuning set (AGENTS.md); new holdout clips are then needed.

- **Set-up, unchanged from (aj).** Prompt `m4-todo-span-child` (SHA-256 `70aaae555e79e62f5091bc84cbb1a2576e2a0e261ea7bbeb0ea8d3ea1542c8eb`), Privatemode `glm-5.3`, reasoning `low`, temperature 0.2, attestation, Name list `e5d7332e…`, literal-Span rule, Items checks, merge and scorer. 4 single runs, no vote, judged on the mean.
- **Pool today (metadata only, no text, no ids; 2026-12-11).** Unread clips (the `sample` pool rule, round 1 and `excluded.txt` left out): short 4, medium 4, long 15. (v) Q18 counted short 5, medium 5, long 18. 5 of those clips got cloud Items in one batch on 2026-12-06 00:38-00:42, before the GUI hold `--keep-unread-before 2026-12-06` existed; none since. Every pilot clip has Items, so none joins the pool. The short quota 5 of (v) Q18 cannot be filled.
- **H1 (answered: owner "yes", 2026-12-11): the short-group shortfall.** Test-only quotas short 4, medium 3, long 12 (19 clips). Recommendation as asked: test-only quotas short 4, medium 3, long 12 (19 clips), all 4 short clips. Reason: in round 1, short clips held 3 of the 31 Todo Labels (2 of 5 short clips had a Todo); long clips held 26. Other choices: take the missing clip from another group (against (v) Q18, "nothing is taken from another group"), or widen the pool rule to pilot clips with machine Items only (they were not read by the agent, but the owner may have seen their Items).
- **H2 (answered: owner "yes", 2026-12-11): the width flag on the holdout.** It stays a reported line, not a mark. Set when the mean gate-minus-strict recall gap is above 10% of the holdout's Todo Labels (the (aj) limit 3 of 31; control 2 of 31). A flagged holdout pass goes to the owner before any adoption decision.
- **Pass rule (all four, over the 4 runs; fixed before the Labels exist).** Mean all-Todo recall (typed) 70% of the holdout Todo Labels or more; precision 50% or more, pooled; false additions per recorded minute 0.129 or fewer (the mean false additions over the 4 runs divided by the holdout minutes: the last Whisper segment end per clip, summed); date flags 0 in every run; `chat_failed_clips` empty in all 4. The (v) Q17 floor holds: with fewer than 10 Todo Labels in all, the result is counts with no pass or fail, and the owner decides.
- **Build chain (each step needs the owner's approval; in this order).**
  1. Answers to H1-H2, then this amendment APPROVED (done 2026-12-11).
  2. Code slices, tests on synthetic data: `sample` test-only quotas (H1) and a new seed; `labels.read_sample` and the trial cohort check accept a test-only sample (today they need 10 + 20); `replay` and `lines` take the Round 2 Labels file and SHA-256; `lines` shows the child-place proxy as absent (not 0) on holdout folders, because its place file is tuning-only.
  3. Archive write (owner approval): move the round-1 label files and `sample.jsonl` to `labels/round-1/`; add the 30 round-1 ids to `excluded.txt`; `sample --dry-run`, then `sample`.
  4. Labels: a reading run in a fresh Opus 5.5 session (owner approval in that session), the rules of (u) to (x) and `docs/labelling-guide.md`; a review of 7 clips by another session; a redo if the review fails (as round 1); then the freeze (`va labels`, SHA-256 in LOG). The Labels are written before any holdout send.
  5. Baseline: `va items --again` on the holdout clips with the default cloud route (`notes2`, GLM-5.3-Flash `none`), as the trial needs (`_baseline_ok`). About 19 to 20 chats.
  6. The 4 trial runs (`run --test-only --prompt m4-todo-span-child`, each folder to the LOG before the next), `replay` per run, `lines --pairs` on the 4 folders.
- **Chat failures.** As (aj): a kept baseline is re-sent once; an attestation stop resumes on the same folder; a run stops when one clip fails twice or after 8 tries. At most 100 chat requests for the 4 runs, re-sends included.
- **One trial.** No fifth run. No change after the first send.
- **Cost (estimate).** Sends: about 20 baseline chats and 80 trial chats plus re-sends, under EUR 0.30. Agent work: 1-2 code slices, a reading run, a review, the run and the report. Owner time: H1-H2, this approval, the Archive-write approval, the reading-run approval, the freeze.
- **After.** A pass with no width flag: an adoption decision (its own ADR). A flagged pass: to the owner first. A fail: the M4 Todo pass work stops until the pilot review on 2027-01-05.

### Amendment 2026-12-12 (al): readable passages in partly unclear text

The owner approved a paired, text-only comparison through Privatemode in chat. Test three corrected clips from the (aa) Tuning clips. Exclude Round 2 and Records marked local. Prefer Records previously marked Unclear, then the lowest median segment log probability.

Use the production `notes2` schema and checks in both arms. Use Privatemode `glm-5.3-flash`, reasoning `none`, temperature 0.2 and attestation. Append one rule to the model instructions in the trial arm: "If some passages have clear meaning, set text_quality to good. Write the Gist and Items from those readable passages only. Leave out unclear details and never fill gaps by guessing."

Send only the newest Transcription, the prompt, the schema and matching Name list entries. The Correction stays local for judging. Make one request per arm per clip, up to six, with no retries. Keep trial text and answers in private files in the State root.

Judge Gist topic coverage, Summary line claims supported by their Spans, and Items caught, missed or added incorrectly. Use the Correction to identify errors inherited from the Transcription. Report this as a small paired trial. No Archive writes, product change, Todo pass, Holdout run or lag measurement.

Result: six replies with successful attestation. The three eligible clips selected by the rule were short. Two Gists and two valid Memos were unchanged. One revised Summary line removed a mistranslation. The only Unclear clip gained one Gist and one unsure Memory with a Summary line. The Gist and Memory carried forward a Transcription error and missed the actual anecdote. All lines passed the code checks. Keep `notes2` as the default. The four long Unclear Records from the Memory diagnosis remain untested.
