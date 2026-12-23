# Voice Archive research • 23 December 2026

Focused review of the Finnish-first private voice archive.

## 01 / Pilot decision • Voice Archive

> Keep the current Todo pass through the 5 January review. Judge it by how many extra suggestions you live with for each useful action it recovers.

**4.7** extra Todo suggestions per additional matched Todo Label across four runs on the same 19 Records

### What changed since the weekly briefing

The 21 December briefing says the Holdout is still waiting for Labels. The repository records the four runs on 11 December and the switch-on on 13 December. ADR 0008 and the implementation log agree. Reusing Round 2 after tuning would compromise the comparison. The open question is whether the workload is tolerable in ordinary use. [Weekly briefing](https://chatgpt.com/space/page_6b21eb79fe1881919324e4a121695966) · [Decision](https://github.com/arousku/voice-archive/blob/e9248194e186eb15769bfaf6b04d372ff50c0bd0/docs/adr/0008-separate-todo-pass-in-items.md) · [Rollout](https://github.com/arousku/voice-archive/blob/e9248194e186eb15769bfaf6b04d372ff50c0bd0/docs/LOG.md#L406-L407)

### Where the evidence points

|Priority|Observed problem|Decision for this pilot|
|---|---|---|
|01   Todos|The pass found six more of 14 Todo Labels per run on average. It also added 28 suggestions per run.|Count the weekly load. Keep the 100 Todos added in the December backlog separate.|
|02   Memories|Shorter passages recovered useful accounts but also produced unsupported claims.|Keep the audio link visible even when the Record is Unclear. Test evidence review before generating more lines.|
|03   Search|A good Gist can omit the word, name or time that the owner remembers.|Measure time to hear a known moment. If finding it is slow, test direct playback from search first.|
|04   Speech|Better word scores have already failed to yield more true Summary lines.|Keep local Whisper large-v3. Revisit only when the missing information can be traced to speech recognition.|

### Scope and method

Focused review on 23 December 2026 for the private Finnish-first Kodak workflow, including mixed speech. I compared [e924819](https://github.com/arousku/voice-archive/tree/e9248194e186eb15769bfaf6b04d372ff50c0bd0), the [research brief](https://github.com/arousku/ai-context/blob/bb73882b35a697f881a040bc16be86a5d1fddaa6/research/voice-archive.md) and [issue 26](https://github.com/arousku/voice-archive/issues/26) with the scorer. I screened ACL Anthology titles and followed relevant papers, model cards, app documentation and public repositories. This was a targeted review. No family audio, private Transcriptions or Holdout outputs were accessed. No apps were benchmarked or project settings changed.

Reading guide   /   02 numbers   •   03–06 research   •   07–08 products   •   09 worksheet   •   10 papers

## 02 / Measurement • What the Todo pass bought

> The approved test passed. The cost of the gain is easiest to see by counting the extra suggestions that appeared alongside it.

### Four runs on one Holdout

|Measure|Run 1|Run 2|Run 3|Run 4|Combined|
|---|---|---|---|---|---|
|Todo Labels matched, out of 14|10|12|10|12|44 / 56|
|Stricter match, out of 14|9|11|8|11|39 / 56|
|Added Todos|28|29|25|30|112|
|Added Todos hitting no Label|12|14|11|13|50|
|Matched Items / all Items|50/91|49/92|48/88|51/93|198/364|

The notes2 baseline matched 5 of 14 Todo Labels. Across repeated runs, the gain was 44 minus 4 × 5 = 24. Dividing 112 additions by 24 gives 4.67 extra suggestions for each net new match. Repeating the same 19 Records measures run variation. There were only 14 distinct Todo Labels.

The approved marks were at least 70% typed Todo recall, at least 50% pooled precision, no more than 0.129 unmatched additions per recorded minute and zero date flags. All were met on the agreed basis. All four runs finished with no failed clips.

### Three percentages with different meanings

*78.6% recall* requires a distinct Todo to cover at least half the Label Span. ADR 0008 uses all 14 because only eight were explicit. With half the longer Span required, recall is 69.6%. The mean gap of 1.25 Labels stayed below the 1.4 flag boundary. The stricter rule was diagnostic.

*54.4% pooled precision* counts Items of any type that overlap a Label of any type. A Todo overlapping only a Memory can count here. Subtracting the added matches reconstructs the baseline at 34/63, or 54.0%. This measure barely moved. It cannot tell us how often the suggested obligation was genuine.

*44.6% of additions* hit no Label (50/112). The rest can include duplicates and wrong types. The approved rate uses 12.5 unmatched additions per 127.73 recorded minutes, or 0.098/min. Neither number estimates the share of all weekly Todos that the owner would reject.

Primary evidence   /   [Run log](https://github.com/arousku/voice-archive/blob/e9248194e186eb15769bfaf6b04d372ff50c0bd0/docs/LOG.md#L386) · [ADR 0008](https://github.com/arousku/voice-archive/blob/e9248194e186eb15769bfaf6b04d372ff50c0bd0/docs/adr/0008-separate-todo-pass-in-items.md) · [Trial counts](https://github.com/arousku/voice-archive/blob/e9248194e186eb15769bfaf6b04d372ff50c0bd0/scripts/todo_pass_trial.py#L454-L482) · [Matching code](https://github.com/arousku/voice-archive/blob/e9248194e186eb15769bfaf6b04d372ff50c0bd0/src/voice_archive/scoring.py#L201-L241) · [Gate rules](https://github.com/arousku/voice-archive/blob/e9248194e186eb15769bfaf6b04d372ff50c0bd0/docs/adr/0005-task-extraction-and-labelled-test.md#L734-L750)

## 03 / Action extraction • Who still has to do what?

> A wide Span can earn a match even when the model overlooks a cancellation. Preserve enough context to decide who is responsible and whether the work remains open.

### Evidence from conversation and email

[Purver et al., SIGdial 2007](https://aclanthology.org/2007.sigdial-1.4.pdf) split action discussion into description, timeframe, owner and agreement across 18 research meetings. Structured overlap F1 was 0.45 versus 0.35 for a flat model on manual text, falling to 0.36 versus 0.32 on one-best speech recognition (Table 6). Roles are useful diagnostic categories. Household speech has different conventions from meetings.

[Kim & Cho, ICNLSP 2026](https://aclanthology.org/2026.icnlsp-1.4.pdf) kept related emails together so a revision or cancellation stayed with the request. Across 80 synthetic Korean cases and three models, the largest F1 gain was 16.2 points at small input sizes. Fewer chunks also meant fewer opportunities for false positives. Audio lacks reliable thread IDs, so test continuity before adding a new segmentation rule.

### Fictional Finnish checks for a future evaluation

|What is said|What the check distinguishes|
|---|---|
|Laita kengät jalkaan nyt.|An adult directing a child in the moment. No future Todo for the adult.|
|Vien kengät huomenna korjattavaksi.|The speaker will take the shoes for repair. Preserve one Todo and the relative phrase.|
|Piti soittaa. Soitinkin jo.|The call was already made. A window that stops after the first sentence loses the resolution.|
|Pitäisi joskus uusia passi.|A vague intention may still qualify as a Todo. It supplies no reliable Event time.|

### How to test without changing the existing decision

For a future approved comparison, keep a short evidence Span and inspect the surrounding turns separately. Score actor, still-open intent, duplicate suggestions and unsupported time independently. Include both requests to the speaker and instructions to someone else. Preserve vague Todos under the [current guide](https://github.com/arousku/voice-archive/blob/e9248194e186eb15769bfaf6b04d372ff50c0bd0/docs/labelling-guide.md#L32-L58). Settle unresolved past-tense cases before the next Round.

Attribution limit   /   The [combined prompt](https://github.com/arousku/voice-archive/blob/e9248194e186eb15769bfaf6b04d372ff50c0bd0/docs/adr/0005-task-extraction-and-labelled-test.md#L715-L732) changed Span length and child-directed speech together. Its gain cannot be assigned to either rule alone.

## 04 / Long recordings • Recover the moment safely

> Passage retrieval helped on long Unclear Records. The costly step was turning every plausible passage into a new account.

### What the December comparison actually established

Four Tuning Records contained 14 Memory Labels, 12 judged readable from the Transcriptions. Twenty overlapping windows covered all 14 Spans. The local passage run matched 10 of the 12 readable Labels, but produced 49 Memories, including at least 12 unsupported ones. At least 14 of 42 displayed Summary lines were unsupported. These two error counts may overlap. [Project comparison](https://github.com/arousku/voice-archive/blob/e9248194e186eb15769bfaf6b04d372ff50c0bd0/docs/LOG.md#L397-L399)

Two whole-Record replies hit the output limit. On the two usable pairs, whole-Record extraction found 1/7 readable Labels and passages found 6/7. This is a useful recovery signal from a small, selected sample. It cannot establish the net benefit of rolling out passage extraction.

### Three methods worth separating

[Zhong et al., QMSum, NAACL 2021](https://aclanthology.org/2021.naacl-main.472.pdf) linked 1,808 queries and summaries to 232 meetings. At one sixth of the input, the learned locator reached 72.51 ROUGE-L recall against relevant spans versus 58.86 for random selection (Table 2). The comparison supports testing retrieval separately from writing. Text overlap does not establish that a Memory is true.

[Zhu et al., DIASUMFACT, ACL 2023](https://aclanthology.org/2023.acl-long.377.pdf) classified fine-grained errors across 1,340 dialogue-summary sentences. Models struggled with predicates and circumstances even where names looked right. Check the actor, action, negation, time and their relationships independently.

[Nagasawa & Shibayama, SIEVE, 2026](https://aclanthology.org/2026.findings-aacl.184.pdf) used two model judges with human adjudication to separate presence from contradiction in 2,250 summaries of 50 municipal meeting segments. Topic presence was 94.6%, unresolved matters 53.0% (Table 3). A summary can sound accurate while losing the qualification that matters.

### The smallest useful next experiment

The proposed [offline replay](https://github.com/arousku/voice-archive/blob/e9248194e186eb15769bfaf6b04d372ff50c0bd0/docs/LOG.md#L400) requires separate approval. Judge each existing Memory and its Summary line against the Span before revealing matches. Advance only if both unsupported counts fall, all ten matches survive, and distinct supported accounts and fully supported lines on retained Memories survive. If a line fails, the timed passage may still be useful for listening.

A low-risk alternative for a future test is to mark the matching time range and offer playback without a generated account. Measure how often this gets the listener to the right episode and how much extra audio they hear.

Key distinction   /   A passage can be worth hearing even when no safe Summary line can be written.

## 05 / Speech recognition • When the words are wrong

> Before changing speech recognition, isolate the first point where the meaning was lost. A perfect extraction from a mistaken caption can still mislead the listener.

### Finnish speech evidence

[Moisio et al., Lahjoita puhetta, 2022](https://arxiv.org/pdf/2203.12906) collected about 3,600 hours of colloquial Finnish. On a shared one-hour sample, four human providers differed by 13.6–20.5% in pairwise word-level comparisons (Table 2). Transcription choices contribute to this spread, so the numbers cannot set a floor for recognition error.

In the [project’s Soniox comparison](https://github.com/arousku/voice-archive/blob/e9248194e186eb15769bfaf6b04d372ff50c0bd0/docs/adr/0005-task-extraction-and-labelled-test.md#L619-L625), normalized word error rate improved from 30.1% to 25.5%, yet both systems yielded 16 true Summary lines in that comparison. On a separate test Soniox tied Whisper again at 9/13. Keep Whisper large-v3 as the local reference.

[Aalto’s Qwen3-ASR-0.6B Finnish/Icelandic model card](https://huggingface.co/Aalto-Speech-Synthesis/Qwen3-ASR-0.6B-hf-fi_is) reports 20.49% on 690 spontaneous Finnish utterances versus 9.77% on read FLEURS speech. These scores cannot be compared directly to Kodak clips. Mixed speech, overlap and noise remain risks. The weights carry a noncommercial license. A future test would need paired downstream gains.

### Two ways a text-only evaluation can mislead

[Sharma et al., ACL 2024](https://aclanthology.org/2024.acl-long.790.pdf) compared human summaries from speech and text, including a 100-recording comparison with ASR. Recognition errors affected what people retained. Voice Archive’s blind Labels measure what can be recovered from machine captions. Only a separate owner-local listening sample can expose what never reached the text.

[G. Kim et al., EMNLP Industry 2026](https://aclanthology.org/2026.emnlp-industry.180.pdf) recovered 121 of 225 corrupted terms with a meeting-specific list versus 3 without it in 30 Korean meetings. The list was built from annotations. On 45 common terms, recovery fell from 66.7% to 6.7% with the full dictionary. Human review found no clear summary benefit. Keep the Name list narrow and count false insertions too.

### A diagnostic for later use

If the owner hears the decisive word but the Transcription lacks it, classify an ASR loss. If the words survive but the actor or negation changes, classify an extraction error. If both are intact but the line misstates the action, classify a Summary line error. Leave genuinely ambiguous cases unresolved.

Privacy boundary   /   Originals and Corrections stay local. The approved hosted path is limited to the defined text payload. [Project rules](https://github.com/arousku/voice-archive/blob/e9248194e186eb15769bfaf6b04d372ff50c0bd0/AGENTS.md)

## 06 / Finding recordings • Search for a moment you know

> The most useful search result is a playable moment with enough surrounding speech to check it. Test that experience before introducing a new model.

### Why exact text, people and dates still matter

[Dumais et al., Stuff I’ve Seen, SIGIR 2003](https://www.microsoft.com/en-us/research/wp-content/uploads/2003/01/siscore-sigir2003-final.pdf) studied 234 employees over six weeks. A quarter of queries involved people’s names. The workplace differs from a family Archive, but people and dates are plausible ways to find something again when the topic is vague.

[D. Kim et al., Axis-LoRA, EMNLP 2026](https://aclanthology.org/2026.emnlp-main.542.pdf) tested near-identical memories that differed in just one respect. For Qwen3-0.6B, raw top-ten recall on their controlled probe was 3.9% for time and 31.2% for events (Table 3). Similar wording can dominate a date difference. Keep a separate time filter and test same-story, different-day pairs.

[Reunamo et al., Finnish ModernBERTs, 2026](https://nejlt.ep.liu.se/article/download/6770/5533) report Finnish nDCG@10 of 0.268 for large-short, 0.274 for large-short-edu and 0.246 for Qwen3-Embedding-0.6B (Table 16). The queries were generated for long documents. Those rankings say little about colloquial fragments or mixed-language names.

### A local comparison if retrieval proves slow

|Step|Method|What would justify keeping it|
|---|---|---|
|A   Current|Use the existing topics, Summary lines, Spans and reading page as the starting point.|Measure known moments heard, time to playback and failed searches. Separate finding the Record from seeking inside it.|
|B   Text|Search all timed segments, including Unclear Records. Compare original tokens, BM25, Finnish base forms and character n-grams.|More correct first-five hits on inflections and misheard words without losing exact names. Keep original spelling and ä/ö.|
|C   Meaning|Only for unresolved paraphrases, combine lexical results with one small multilingual encoder. Keep dates explicit.|Faster correct playback on the same cases without more wrong-day hits, excessive cold starts or memory pressure.|

Use distinct targets for Finnish, mixed speech, nicknames, paraphrases, repeated plans and cancellations. Keep Recorded time and Event time separate. Preserve every Original and make any index rebuildable. Never merge two Records on semantic similarity alone.

Scale check   /   [GAIK](https://gaik-project.github.io/gaik-toolkit/toolkit/hybrid-search/) improved from four of five inflected queries to five on 12 passages. That is a developer example. Try normalization locally before adding a database service.

## 07 / Comparable projects • How archives keep audio useful

> Quill offers the closest file architecture. OHMS offers the clearest playback interaction. Both can inform Voice Archive without a migration.

### 01   Quill and its Plume fork

[Quill](https://github.com/Nicoivazquez/quill) stores Markdown and JSON alongside local files and describes its database as rebuildable. It watches a folder, transcribes locally and can associate voice snippets with contacts. [Plume’s design](https://github.com/dismaien/plume/blob/main/docs/plume/voice-memo-archive.md) adds a distinction between copying audio and referencing an existing location. It calls for playback and restore checks before using references. Its Apple importer, time ledger and speaker review queue are listed as future work.

*Borrow* the rebuild test. From a temporary restore, find a known moment with the derived index missing, then rebuild and play the same moment. Keep copy-only import. References to a removable recorder would make playback depend on the recorder. Speaker recognition also needs separate evidence and privacy review.

### 02   Oral History Metadata Synchronizer

[OHMS](https://www.oralhistoryonline.org/) connects word search to a time-coded text or an interview index. It can publish an index without full text and separates the XML description from the viewer. This is particularly relevant when only parts of a long Record are intelligible.

*Borrow* direct playback from a matching Span with a few seconds of lead-in. Voice Archive already jumps from the reading page, while the [Summary lines tab](https://github.com/arousku/voice-archive/blob/e9248194e186eb15769bfaf6b04d372ff50c0bd0/README.md) plays the whole clip. Test whether removing that extra navigation step reduces time to hear the right words. Keep the viewer local.

### 03   Day One

[Audio entries](https://dayoneapp.com/guides/tips-and-tutorials/audio-recording/) preserve the journal context around a recording. The documented iOS transcription mode is limited to ten minutes and requires connectivity. [JSON export](https://dayoneapp.com/guides/tips-and-tutorials/exporting-entries/) can include media, and [encrypted sync](https://dayoneapp.com/guides/day-one-sync/end-to-end-encryption-faq/) requires access to the key. These are separate properties.

*Borrow* a dated listening view and an explicit restore check. A successful export alone cannot establish that the restored audio, Corrections and links agree. Check the exact Snapshot named in the test.

### 04   Buzz

[Buzz](https://buzzcaptions.com/) offers local Whisper variants and timestamped SRT/VTT exports. It is a useful reference for taking playable text out of one application. A caption file by itself cannot preserve Item decisions, uncertain clocks or links to different text versions.

Assessment basis   /   Published designs and documentation. No installation, private-data transfer or comparative accuracy test.

## 08 / Comparable projects • How apps turn speech into action

> Omi supplies the most useful implementation detail. Sift shows how to reveal evidence. The risks appear at different points in each workflow.

### 05   Omi

[Omi’s architecture](https://docs.omi.me/doc/how-omi-works/architecture) takes wearable audio through the phone to a backend. Its [signal mapping](https://github.com/BasedHardware/omi/blob/ac7afeef33e1ae3152449c16ee188846b7e6b7c7/backend/utils/task_intelligence/conversation_capture_policy.py) separates commands, commitments, direct requests and inferred steps. The [capture policy](https://github.com/BasedHardware/omi/blob/ac7afeef33e1ae3152449c16ee188846b7e6b7c7/backend/utils/task_intelligence/capture_policy.py) tests ownership and a concrete deliverable, with 0.8 thresholds for both capture and ownership confidence on its standard path. Automatic extraction can propose work for acceptance.

*Borrow* separate checks for owner and action. The confidence cutoffs lack calibration for this Finnish workflow. Mandatory acceptance would also change the goal of a low-effort Todo list. Test the checks as diagnostic labels first. The default audio route conflicts with local handling.

### 06   Sift

[Sift](https://github.com/mahekmee/Sift) splits a spoken stream into actions, calendar entries and draft messages. Tapping an Item highlights the supporting words. Items can move between lists, and calendar entries become locked locally after transfer. The author explicitly lists unverified browser, model and Google integrations.

*Borrow* source highlighting and an explicit handoff boundary. A highlight can be genuine while the interpretation is wrong. Include the surrounding clause and audio. Keep the scheduling state separate.

### 07   Meetily

[File import](https://docs.meetily.ai/features/audio-import) retains the input. [Templates](https://docs.meetily.ai/features/summary-templates) define sections to extract, while [summary providers](https://docs.meetily.ai/features/summary-providers) can be local or hosted. [Retranscription](https://docs.meetily.ai/features/retranscription) replaces saved text without automatically regenerating the summary.

*Borrow* visible job progress and separate model choices. Preserve Voice Archive’s text history and Stale status. A fluent line can outlive the version that supported it.

### 08   Voicenotes

[Import](https://help.voicenotes.com/en/articles/15391500-how-to-import-files-into-voicenotes) accepts existing recordings and [Ask AI](https://help.voicenotes.com/en/articles/10372858-how-to-use-ask-ai-in-voicenotes) searches across notes while retaining query history. Its [privacy policy](https://help.voicenotes.com/en/articles/9196879-voicenotes-privacy-policy) lists external processing and possible provider retention despite no-training terms.

*Borrow* a single search across capture sessions. Return timed evidence before synthesized answers. The processing terms rule out treating the app as a private drop-in replacement.

Source quality   /   Omi code inspected at ac7afeef. Other product claims come from their documentation or authors. None establishes Finnish Todo precision on Kodak recordings.

## 09 / Decision worksheet • The 5 January review

> Keep the agreed gate intact. Add enough context to tell whether the workload is acceptable and which single improvement would help most.

### Use counts from ordinary weeks

|Measure|What to record locally|
|---|---|
|Todo load|Start and end of observation, days covered, Todos from both stages and additional Todos from the pass. Separate the 13 December backlog. Leave missing counts blank.|
|False additions|Show the Holdout references of 0.098/min and 50/112 additions. If a checked sample exists, report its own numerator and denominator separately. Include missed actions as a separate count.|
|Time and delivery|Keep Recorded time to first import separate from import to Items. Record missing clocks, failures and retries. The held-back test medians of 9.5 and 25.7 days do not describe routine use.|
|Listening and recovery|Track voluntary opens, successes/attempts and time to the right audio. Record backup and restore checks separately for the active Archive. The last logged restore predates the post-rollout Snapshot.|

For a partial week, show the raw count and days covered. If you also report a weekly equivalent, multiply by seven and divide by days observed. Do not mix the backlog into that estimate.

### What zero date flags leaves open

The recorded re-score checked stored date fields. It did not re-evaluate every displayed Event time. Ranges, an unchecked clock and the hour around a clock change still need care. [Iqbal et al., 2026](https://aclanthology.org/2026.findings-aacl.32.pdf) found that time-expression extraction transferred unevenly across domains and input lengths. Their study removed normalization. It cannot certify calendar dates or delivery.

### Choose one change after the review

If imports are regularly late, fix the backlog first. If Todos dominate the burden, diagnose ownership, already completed actions and duplicates before changing the model. If listening is slow, test playback from the Span first. If long Unclear Records are the main loss, the bounded replay on page 4 is the next research step.

[McCallum & Munteanu, 2012](https://aclanthology.org/W12-2604.pdf) found that an automated extractive summary could hurt quiz performance versus no summary in a lecture study. For this pilot, the equivalent comparison is whether a person can actually find the audio or act with less effort.

Owner decision   /   Is this weekly load tolerable? M4 remains open until the owner judges the gate and records the outcome. [Pilot plan](https://github.com/arousku/voice-archive/blob/e9248194e186eb15769bfaf6b04d372ff50c0bd0/docs/02_IMPLEMENTATION_PLAN.md#L77-L143) · [Issue 26](https://github.com/arousku/voice-archive/issues/26) · [Status](https://github.com/arousku/voice-archive/blob/e9248194e186eb15769bfaf6b04d372ff50c0bd0/HANDOFF.md) · [Lag evidence](https://github.com/arousku/voice-archive/blob/e9248194e186eb15769bfaf6b04d372ff50c0bd0/docs/LOG.md#L404-L407)

## 10 / Reading list • Papers and evidence

> These 13 papers informed the recommendations. Titles link to the full texts. The most useful table or section follows each title.

### Action extraction and timing

Purver et al. (2007). [Detecting and Summarizing Action Items in Multi-Party Dialogue](https://aclanthology.org/2007.sigdial-1.4.pdf). Tables 1 and 6 on roles and speech recognition.

K. Kim & Cho (2026). [Thread-Preserving Chunking for LLM-Based Action Item Extraction from Enterprise Email under Constrained Context Budgets](https://aclanthology.org/2026.icnlsp-1.4.pdf). Tables 1–2 on context and false positives.

Iqbal et al. (2026). [Evaluating Multi-Dimensional Generalization of Large Language Models in Temporal Extraction Tasks](https://aclanthology.org/2026.findings-aacl.32.pdf). Section 2.1 on extracting time expressions.

### Finding passages and checking summaries

Zhong et al. (2021). [QMSum: A New Benchmark for Query-based Multi-domain Meeting Summarization](https://aclanthology.org/2021.naacl-main.472.pdf). Table 2 on finding evidence.

Zhu et al. (2023). [Annotating and Detecting Fine-grained Factual Errors for Dialogue Summarization](https://aclanthology.org/2023.acl-long.377.pdf). Tables 1 and 3 on error types.

Nagasawa & Shibayama (2026). [SIEVE: Slot-wise Evaluation of Information-Role Retention in Fixed-Length Meeting Summarization](https://aclanthology.org/2026.findings-aacl.184.pdf). Table 3 on unresolved issues.

McCallum & Munteanu (2012). [Ecological Validity and the Evaluation of Speech Summarization Quality](https://aclanthology.org/W12-2604.pdf). Lecture browser and quiz experiment.

### Speech recognition and what listeners hear

Moisio et al. (2022 preprint). [Lahjoita puhetta – a large-scale corpus of spoken Finnish with some benchmarks](https://arxiv.org/pdf/2203.12906). Section 3 on human disagreement.

Sharma et al. (2024). [Speech vs. Transcript: Does It Matter for Human Annotators in Speech Summarization?](https://aclanthology.org/2024.acl-long.790.pdf) Table 2 on recognition errors.

G. Kim et al. (2026). [When Does User-Scoped Glossary Injection Recover ASR-Corrupted Domain Terms in Meeting Summarization? Separating Term Recovery from Summary Utility](https://aclanthology.org/2026.emnlp-industry.180.pdf). Tables 1–2 and human evaluation.

### Personal search and Finnish retrieval

Dumais et al. (2003). [Stuff I’ve Seen: A System for Personal Information Retrieval and Re-Use](https://www.microsoft.com/en-us/research/wp-content/uploads/2003/01/siscore-sigir2003-final.pdf). Query characteristics and sorting.

D. Kim et al. (2026). [Axis-LoRA: Probing and Adapting Embedding Models for Personal-Memory Retrieval](https://aclanthology.org/2026.emnlp-main.542.pdf). Section 2.2 and Table 3 on date cues.

Reunamo et al. (2026). [Pretraining Finnish ModernBERTs](https://nejlt.ep.liu.se/article/download/6770/5533). Table 16 and Appendix H on Finnish and Swedish long-document retrieval.
