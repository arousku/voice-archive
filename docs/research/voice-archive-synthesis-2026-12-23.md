# Voice Archive research comparison and next steps

**23 December 2026 · For the 5 January 2027 pilot review**

**Keep Whisper large-v3, the current Todo pass and the existing checks unchanged through the review.** The pass recovered six more Todo Labels per run on average, at the cost of 28 extra suggestions. The decision for January is whether that trade is worthwhile in everyday use. Measure the time it takes to hear a remembered moment, too. An Archive can help even when a passage is too uncertain to summarize.

This report compares three studies of the same project. Their agreement on trial results reflects shared evidence. It does not give us three independent tests. The recommendations below propose future work. They leave the [pilot plan](../02_IMPLEMENTATION_PLAN.md#L128-L144), [ADR 0008](../adr/0008-separate-todo-pass-in-items.md) and current permissions in place.

## What each report contributes

| Report | Strongest contribution | Where to be cautious |
| --- | --- | --- |
| [A · Current problems, literature and comparable projects](voice-archive-problems-2026-12-23.md) | A cheap local test of Whisper disagreement, ten real searches and a distinction between harmless and misleading Todos. | It treats pooled precision as Todo precision. Two Whisper models can also agree on a mistake. |
| [B · Antigravity research](voice-archive-problems-2026-12-23-agy.md) | An independent Finnish speech model as a check on Whisper, mixed Finnish/Czech speech, timed Corrections and the cost of late imports. | Several numerical claims conflict with the trial log. Proposed speaker and confidence thresholds have no local validation. |
| [C · Research and pilot review](voice-archive-research-2026-12-23.md) | A reconstruction of the Todo workload, separate tests for finding and summarizing a passage, and a path from search to playback. | Gives less attention to mixed-language speech, acoustic checks and who is speaking to whom. |

## Where the reports agree

- **Keep the Original accessible.** A Span tells us which machine caption supported an Item. Only listening can resolve a plausible caption that misrepresents the speech. Labels made from Transcriptions measure extraction from those captions.
- **Long Records can contain both useful and unreliable passages.** Rejecting the whole Record loses Memories. Extracting from every short passage risks losing context, including a later correction or cancellation.
- **Ownership and intent matter.** An instruction to a child, a request to the speaker and a plan the speaker will carry out for a child can use similar words. Speaker identity alone cannot distinguish them.
- **Test what the owner can do.** A lower word error rate (WER) does not guarantee better Summary lines. The practical outcomes are finding the right audio, recovering useful actions and spending little time sorting mistakes.

### What to borrow from other projects

[A’s review of Omi and Speakr](voice-archive-problems-2026-12-23.md#L81-L107) and [B’s code comparison](voice-archive-problems-2026-12-23-agy.md#L209-L226) suggest two tests. Include examples that should produce no open Todo, such as a cancelled plan. Then check whether each displayed claim leads to the right passage, including when a phrase occurs twice. [C’s review of Quill and OHMS](voice-archive-research-2026-12-23.md#L157-L171) adds a recovery test. Can the owner still reach that passage after restoring the Archive and rebuilding the search index? These are useful design ideas. None of the apps establishes accuracy on this Archive.

## Where the evidence settles a disagreement

### How many Todos are wrong?

**We do not know the proportion of suggested Todos that the owner would judge wrong.** Reports A and B infer it from 54.4% pooled precision. The [scorer](../../src/voice_archive/scoring.py#L201-L241) counts an Item as a precision hit when its Span covers at least half of any Label Span. A Todo overlapping only a Memory can count. Typed recall separately requires a distinct Item of the correct type. The [trial script](../../scripts/todo_pass_trial.py#L454-L482) combines all Item types for precision.

| Measure | Verified calculation | Interpretation |
| --- | --- | --- |
| Todo recall | Baseline 5/14 (35.7%). With the pass, 10, 12, 10 and 12 of 14, averaging 78.6%. | Four runs on the same 19 Records with 14 Todo Labels. Only eight were explicit. |
| Stricter overlap | 39/56 repeated opportunities (69.6%) when half the longer Span must overlap. | A sensitivity check. The mean gap of 1.25 Labels stayed below the 1.4 flag boundary. |
| Pooled precision | 198/364 Items (54.4%). | Measures overlap across all types. It cannot establish that the speaker owns an open obligation. |
| Unmatched additions | 50/112 extra Todos (44.6%) hit no Label. Mean 12.5 over 127.73 recorded minutes, or 0.098/min. | Applies only to additions. The remaining 62 can still include wrong types or duplicates. |
| Extra suggestions per additional match | 112 ÷ (44 − 4 × 5) = **4.67**. | A workload estimate for these runs. A matched Label still needs to be useful in real life. |

The [run log](../LOG.md#L386) and [approved decision](../adr/0008-separate-todo-pass-in-items.md#L7-L30) establish four runs, a 70% recall minimum, 50% pooled precision minimum, at most 0.129 unmatched additions per recorded minute and zero date flags. All passed. Report B gives three runs, a 57.1% baseline, a 75% recall minimum and a 0.5/min limit. Use the recorded figures above. The generic `va score` command can return `pass: null` and exit successfully on 19 clips. [The M4 review](../M4_END_REVIEW.md#L59-L65) explains why that exit code cannot decide this trial.

### Should vague Todos be hidden?

A would keep suggestions easy to ignore. B would reserve the main list for explicit commitments. C would measure the cost before changing the definition. A and B cite the same [Kocielnik et al. study](https://www.microsoft.com/en-us/research/uploads/prod/2019/01/chi19_kocielnik_et_al.pdf) in opposite directions. Participants gave the high-recall version higher post-use acceptance, **5.65 versus 5.12 out of 7** (Figure 7). They could ignore an incorrect highlight in an email. A false calendar entry would cost more to undo.

Keep vague intentions under the [current labelling guide](../labelling-guide.md#L39-L58). If they dominate the workload, test separate **Committed** and **Possible** views while keeping both searchable. Use uncertain speaker evidence to adjust ranking. Automatic suppression during child-directed speech could hide a genuine family commitment. Test that failure explicitly.

### Is faster capture the first priority?

B correctly identifies the risk of a Todo expiring on the recorder. The [19 test Records](../LOG.md#L405-L407) had a median 9.5 days from recording to import and about 25.7 days from import to Items. The test deliberately held clips back. Neither median establishes the routine delay. The 100 Todos added to 15 of 27 Records on 13 December also came from a one-time backlog. Keep that batch separate from weekly use.

## What to measure before 5 January

Keep counts and elapsed times locally, outside the repository. The sample sizes below are suggestions. Leave unmeasured fields blank. No review of the entire backlog is needed.

| Question | Suggested observation |
| --- | --- |
| Can the owner find a known moment? | Try ten real searches. Record successes, the cue used (word, person, date or event), time to find the Record and time until the right words play. Count failed attempts. |
| Is the Todo load tolerable? | Record dates covered, total Todos from both stages and how many came from the pass. For 20–30 naturally seen suggestions, distinguish useful, harmlessly wrong, misleading, duplicate and already expired. Track minutes spent reviewing. |
| What went missing? | On a small local listening sample, identify actions before looking at suggestions. Count missed actions separately. Reviewing only displayed Todos cannot reveal misses. |
| Are imports timely? | Track both delays for ordinary imports, unknown recorder clocks, retries and useful actions that arrived too late. Use trusted Recorded time for the first delay. |
| Is the Archive used and recoverable? | Count voluntary opens. Record the latest successful backup and the exact Snapshot last restored. The [last documented restore](../../HANDOFF.md#L14) predates the 13 December batch. |

At the review, show weekly volume alongside the Holdout rate and any separately checked sample. Report the sample denominator and avoid extrapolating from convenient examples. The owner judges whether the load is tolerable and records the M4 outcome under [ADR 0008](../adr/0008-separate-todo-pass-in-items.md#L42-L44). Zero stored date flags leave [known Event time limits](../02_IMPLEMENTATION_PLAN.md#L100-L126). Scheduling and delivery remain unverified.

## Pick one next step from the pilot

1. **Recurring backlog or expired actions.** Improve the import routine first. Measure how many useful actions arrive in time before considering phone capture or a network service.
2. **Slow searches or little voluntary listening.** If the right Record is already easy to find, play directly from the matching Span with a short lead-in. The [Summary lines tab](../../README.md#L12-L13) currently plays the whole clip. If finding the Record is slow, search all timed segments, including Unclear Records. Compare exact words with Finnish base forms, character n-grams and Czech normalization. Add person and date filters. Test semantic search only on remaining paraphrase misses.
3. **Too many misleading Todos.** Check who owns the action, whether it remains open, whether it was duplicated and whether the speaker changed plans. Include cases that should yield no Todo. If the decisive words survived transcription, address extraction or presentation first.
4. **Missing Memories or unreliable speech.** Use the two diagnostics below to locate the loss. Start with the one that matches the errors observed.

If the habit is not proving useful, simplify the workflow before adding features.

## Two diagnostics for long or noisy Records

### Does the Span support the claim?

In the [four long Unclear Records](../LOG.md#L398-L400), 12 of 14 missed Memory Labels looked readable. Twenty passage windows recovered 10 of those 12, but at least 12 of 49 Memories and 14 of 42 displayed Summary lines were unsupported. The two error counts may overlap. Two whole-Record replies hit the output limit. On the two usable pairs, passages recovered 6/7 readable Labels versus 1/7 for whole Records.

With separate approval, run the [planned offline replay](../plans/2026-12-11-extraction-quality-round.md#L146-L162) on the saved Items. Judge each Memory and Summary line against its own Span before revealing the Labels. Advance only if both unsupported counts fall while retaining all ten matches, distinct supported accounts and fully supported lines on retained Memories. A timed passage can still be useful when the Summary line fails.

### Did the Transcription capture the speech?

A proposes comparing Whisper small and large-v3. B proposes using Aalto wav2vec2, a model with a different recognition architecture. On [nine corrected Finnish clips](../LOG.md#L132), Aalto achieved 16.8% normalized WER versus Whisper’s 27.8%, yet failed the Summary line test. This makes it worth testing as an independent signal. Its ability to flag individual Whisper errors remains unknown.

[Kocharov et al.](https://arxiv.org/pdf/2506.11747v2) combined model disagreement, word probabilities, acoustic alignment and length. They used a 30% WER cutoff for training and reported 16% mean WER while retaining about 30% of speech on manually segmented English adult speech. That result cannot set a Finnish acceptance threshold. [Sayed et al.](https://arxiv.org/pdf/2609.04404v1) studied two English Conformer checkpoints. Their findings cannot guarantee zero fluent fabrications from the Finnish Aalto model.

If approved, compare the selectors on the same passages at matched shares of retained speech. Include the unfiltered baseline for context. Keep all Originals and raw Transcriptions unchanged.

| Variant | What it tests |
| --- | --- |
| 1 · Whisper large-v3 | Current baseline, including how much speech the existing workflow makes available. |
| 2 · Baseline plus word confidence and repetition flags | Whether inexpensive signals identify unreliable passages. |
| 3 · Variant 2 plus Whisper small disagreement | Whether a second Whisper run adds information. |
| 4 · Variant 2 plus Finnish Aalto disagreement and acoustic alignment | Whether another architecture catches mistakes the Whisper models share. Score Finnish separately. |
| 5 · Combined signals | Only worthwhile if variants 3 and 4 catch different errors. |

Use corrected Tuning clips. The four long Records lack Corrections, so the owner needs to check a sample locally against the audio before claiming better speech accuracy there. Keep mixed Finnish/Czech passages separate from monolingual ones and track wrong language switches in both directions. Compare retained duration, WER, readable Memories lost, unsupported claims, missed commitments, runtime and peak memory. A lower WER achieved by discarding the useful moments is a reason to stop.

Choose a variant on Tuning clips only if it preserves useful moments while reducing errors at an acceptable cost. Fix the pass criteria before testing it on a fresh Holdout under the [freeze rule](../adr/0008-separate-todo-pass-in-items.md#L36). Round 2 has already been used. Keep Corrections local. Defer further speech vendors, automatic text repair, voiceprint enrollment, calendar export and changes to audio retention pending evidence and the relevant owner decisions.
