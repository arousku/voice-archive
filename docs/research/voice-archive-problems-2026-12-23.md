# voice-archive: current problems, the literature, and comparable projects

Date: 2026-12-23. Repo state read: `e924819` (2026-12-14). No audio, Transcription, Label or Item text was read. No code, settings or Archive files were changed.

"Read" means I read the paper's method and results, or the project's source code. "Search summary" means I saw only a search result or a vendor page summary. The recommendations are hypotheses. None has been tested on your recordings.

## Short version

1. **The main weakness is trust, not the choice of speech model.** One clip can hold both clear and garbled speech, but the pipeline accepts or refuses the clip as a whole. Research on similar recordings keeps only the parts likely to be right, and leaves the rest as audio.
2. **Checking an Item against the transcript cannot catch a wrong transcript.** Your trial (al) showed this. A second, independent signal from the audio is needed.
3. **Nobody has solved this well.** The most candid comparable project audited its own vault and called it "not usable". The most developed one publishes a good test method but no results.
4. **Before 2027-01-05, measure use and run no new model trials.** The pilot answers a question no trial can: do you go back to the recordings, and do the Todos help?
5. **After that, the best single test is local and cheap:** does disagreement between two Whisper models mark the wrong passages in the clips you have already corrected?

## 1. The problems, from the project's own records

| # | Problem | Evidence |
|---|---|---|
| P1 | Speech recognition is weak on distant, overlapping and mixed Finnish/Czech speech | Normalised word error rate 30.1% on 17 tuning clips, 36–42% on later ones. Every hosted and fine-tuned alternative tried so far failed or was not adopted |
| P2 | Long clips are refused whole | 14 of 22 Memory Labels sit in 4 long Unclear Records. A reading found 12 of those 14 readable |
| P3 | Loosening that gate invents things | Passage trial: 10 of 12 readable Labels found, but at least 12 of 49 Memories and 14 of 42 Summary lines unsupported |
| P4 | About half the Todos are wrong | Holdout: recall 78.6%, precision 54.4%, with no owner review planned |
| P5 | The system does not know who speaks, or to whom | Present action or play with a child caused 4 of 11 stable false-addition clusters. Speakers merge in Summary lines. The local diarization test was never run |
| P6 | The evidence base is small | 24 of 31 Todo Labels come from 2 clips. An agent made the Labels, from machine text |
| P7 | Usefulness is unknown | The pilot started 2026-12-06. Retrieval time and voluntary opens have no result in the repo yet |

P2 and P3 are one problem seen from two sides. P4 is partly P5.

## 2. What the papers say

### Keep only the speech you can trust (P1, P2, P3)

**Kocharov et al. [1], read. The closest match I found.** They transcribe recordings from child-worn devices. They predict, for each utterance, whether its error rate is 30% or less, and drop the rest. The signals are disagreement between a small and a large Whisper model, word confidence, forced-alignment confidence and length.

- Kept: about 30% of the speech, with mean error 16% (median 0%).
- Unfiltered: mean error 51% (median 52%).
- A stricter threshold kept 7.9% of the speech at 6% mean error.
- Limits: English, adult speech only.

**Two facts in your repo decide how to apply this:**

- Whisper's `avg_logprob` is shared by all segments of a 30-second window, and it overlapped between good and garbled clips (`scripts/summary_trial.py`). It cannot select passages. Word probabilities and model disagreement are finer.
- Trial (al) asked the language model to use only readable passages. It then carried a transcription error into a Gist and a Memory. The language model sees only text, so it cannot tell which fluent text is wrong.

**Naderi et al. [2], read.** Letting a language model correct Whisper helped weak models. It made large-v3 slightly worse on most sets, even with confidence filtering. This agrees with your failed clean-up trial (m). Use confidence to *select* text, not to *repair* it.

**Cochran et al. [3], abstract and introduction read.** A preregistered test on 10.6 hours of oral-history cassettes. Names and biography in the prompt gave no detectable improvement in word error rate, and differences between repeat runs were larger than the effect. More name-list tuning is unlikely to fix P1, and single-run comparisons can mislead.

### Who is speaking to whom (P4, P5)

**Charlot et al. [4] and Kakouros et al. [5], read.** Audio can separate child-directed from adult-directed speech, and 10 seconds of context helps (average F1 53 to 67). With automatic segmentation, average F1 on held-out data falls to 38.6. In [5], laboratory data gives about 93% F1 and real home recordings about 66%. Neither covers Finnish or Czech, as far as I found.

**Peurey et al. [6], read.** A review of 15 years of child-worn recording. The standard commercial tool averages 59% precision and 64% recall for voice type, and quality varies in ways the authors could not predict.

So speaker evidence can lower a Todo's rank. It is too weak to delete one.

### How wrong may a list be? (P4)

**Kocielnik et al. [7], read.** Two versions of a meeting-request detector had equal accuracy. People accepted the one with more false alarms and fewer misses. The authors think this is because a false alarm was cheap to ignore, and warn that it depends on that cost.

At 54% precision, a "possible Todos" list next to the play button is defensible. Reminders, calendar entries or an exported task list are not.

### Will anyone listen again? (P7)

**Petrelli et al. [8], read.** Ten families made audio mementos. Recordings kept on a dictaphone or PC were rarely replayed and were forgotten. Put into a radio-like object in a shared room, the same kind of recordings led to long listening and talk.

**OmniQuery [9], key sections read.** 299 real questions people asked about their own captured memories. Only 75 were plain content searches. 191 combined content with context such as time, place or event. The system answered 71.5% correctly. Date, person and event filters matter as much as text search.

**Memoro [10], key sections read.** Explicit questions gave 6.7% wrong answers. When the system guessed the question itself, 23.5% were wrong. Prefer answering what is asked over volunteering.

## 3. Comparable projects and their methods

| Project | How I assessed it | Purpose | Closest overlap |
|---|---|---|---|
| Omi [11] | Source and docs | Always-on wearable: memories, tasks, chat | Task and memory extraction |
| Chronicle [12] | Source and internal audits | Self-hosted, Omi devices, Markdown vault | Architecture and failure modes |
| Speakr [13] | Source | Self-hosted recorder with speaker labels | Voice profiles, cited answers |
| Remento [14] | Search summary of its help pages | Family stories from voice | Family use |
| OHMS [15] | Search summary | Oral-history indexing | Navigation without a perfect transcript |

### Omi: the strongest method, with no published results

**Good**
- A task counts only if the owner committed to it or was directly asked. "The person who says they will do something, or who is asked and accepts, owns it." If the speaker is unknown, the owner field stays empty.
- Personal memories use only speech with a positive owner voice match. Without one, nothing is written about the owner. The full transcript stays available.
- Its test set labels what must **not** be kept: TV, jokes, hypotheticals, other people's statements, reminders, plans changed later.
- It scores the same conversation twice, clean and artificially damaged. The gap is the cost of transcription and diarization errors.

**Weak**
- The test days are invented and mostly model-labelled. The README says no baseline is checked in, and calls the set fit "to catch regressions, not to pick winners".
- Its discard step keeps any conversation when the check fails, and skips the check for long transcripts. Neither guards against long garbled clips like yours.

### Chronicle: the best warning

Its own audit of 169 rebuilt conversations concluded that the vault was "not usable as a clean memory reconstruction":

- 396 tasks were generated. In 261 the action verb did not occur in the source. The audit calls this a warning sign, not proof, but manual samples confirmed invented tasks.
- The speaker-match threshold was 0.15, not the default 0.5. 63% of named segments scored below 0.5. False identities spread into titles, facts and task ownership.
- The earlier check had only confirmed that each file existed.

**Lesson:** a wrong name is worse than no name, because everything after it inherits the error. voice-archive already avoids much of this with exact Spans, code checks and pre-fixed pass rules.

### Speakr: the most useful engineering details

- A voice needs 15 seconds of speech before it can train or match a profile. Samples are stored separately, so a wrong one can be fully removed. The code defines an ambiguity margin and rejects outlier samples.
- Answers cite a segment with exact words. Code checks that the words occur there, and a click plays the moment.
- Its calendar extraction relies on a long list of "do not extract" rules. I found no accuracy evaluation in its docs.

### Family products and archives

Remento turns speech into a polished story and keeps the recording. That suits telling a story on request. It suits your archive badly, because rewriting hides errors. OHMS links index entries to time codes, so a listener can find a moment without a full transcript. That fits garbled family speech better than a Summary line that may be wrong.

I found no independent test of false or missed tasks for consumer recorders such as Plaud or Bee.

### Where voice-archive stands

- **Ahead:** real recordings, frozen holdouts, failed trials recorded as failures, exact source Spans, originals never changed.
- **Behind:** no speaker evidence, no within-clip trust, no labelled "must not keep" cases, no measure of what transcription errors cost extraction.

## 4. Recommendations, in order

### Until 2027-01-05: measure, and freeze the models

1. **Ten real retrievals.** Note what you looked for, whether you found it, and the time to playback. Also note what the search needed: a word, a date, a person or an event.
2. **A small Todo check.** For each Todo you happen to see: useful, harmlessly wrong, or misleading. Only "misleading" argues for higher precision.
3. **Keep `tasks.md` and calendar export off**, as already planned.

### After the review: choose by what the pilot shows

**A. If wrong or missing Items are the main complaint: passage trust test.**
- Local only, no language model, no Archive writes. Transcribe the corrected clips again with Whisper `small`. Compare it with the current text and add word probabilities.
- Question: does agreement separate passages with low error from passages with high error?
- Suggested rule, to fix before the run: kept passages have a mean error at or below half the unfiltered figure, and at least 30% of the speech is kept.
- If it passes, extract only from trusted passages and show "listen here" for the others. If it fails, stop.
- Limits: your Corrections began as one model's text, which favours that model. The four long Unclear Records have no Correction, so a few minutes of them must be corrected first.

**B. The support-check replay already proposed.** Worth doing with A, not in place of it. It catches Items the text does not support. It cannot catch Items that faithfully repeat wrong text.

**C. If child-scene Todos are the main complaint: speaker test.**
- Run local diarization on the tuning clips. Check whether a child's voice near the Span separates the false Todos from the real ones.
- Copy Speakr's minimum-speech rule and Omi's habit of leaving the owner empty when unsure. Use the result to rank, never to delete.
- Voice profiles are biometric data about family members. That needs your explicit decision, and local storage only.

**D. If you rarely open the archive: improve listening, not extraction.** Try "this day last year", a shuffled play queue, or date and person filters. This is much cheaper than another extraction round.

### For any later test round

- Add "must not keep" Labels: play talk, jokes, someone else's task, changed plans.
- Run extraction on the Correction and on the machine text of the same clips. The gap shows how much better transcription could ever help. I found only an early 3-clip test on Correction text, and no paired one.

### Do not spend time on

- Another speech vendor, Voxtral 3.1 included, unless the paired test shows transcription is the limit.
- Language-model repair of transcripts.
- More prompt wording for unclear clips.
- Automatic naming of people from voice.

## 5. What is not confirmed

- Finnish or Czech results for [1], [4] and [5]. This is the largest risk to recommendation A.
- Whether `small` disagrees usefully on Finnish. It may be wrong so often that disagreement says little. The test would show this quickly.
- Actual quality of Omi, Speakr, Remento, Plaud or Bee output. I ran none of them.
- Pilot results so far. They are kept outside the repo.

## Sources

1. Kocharov, Galama, Räsänen. Automatic transcription of child-centered recordings. https://arxiv.org/pdf/2506.11747
2. Naderi et al. LLMs with ASR confidence measures. https://arxiv.org/pdf/2407.21414
3. Cochran, Dodson, Nore. Prompt context on an oral-history corpus. https://arxiv.org/pdf/2608.28875
4. Charlot et al. Context-aware child-directed speech detection. https://arxiv.org/pdf/2606.01134
5. Kakouros, Kocharov, Räsänen. Addressee benchmark. https://arxiv.org/pdf/2610.10240
6. Peurey et al. Fifteen years of child-centered recordings. https://arxiv.org/pdf/2506.11075
7. Kocielnik, Amershi, Bennett. CHI 2019. https://microsoft.com/en-us/research/uploads/prod/2019/01/chi19_kocielnik_et_al.pdf
8. Petrelli et al. FM Radio. CHI 2010. https://shura.shu.ac.uk/2912/1/CHi10-FMRadio.pdf
9. Li et al. OmniQuery. https://arxiv.org/pdf/2409.08250
10. Zulfikar, Chan, Maes. Memoro. https://arxiv.org/pdf/2403.02135
11. Omi. https://github.com/BasedHardware/omi (`ac7afeef`: `backend/evals/memory_accuracy/`, `backend/utils/llm/conversation_notes_prompts.py`, `backend/utils/conversations/owner_attribution.py`) and https://docs.omi.me/
12. Chronicle. https://github.com/Ushadow-io/chronicle (`docs/memory-rebuild-audit-2026-07-16.md`, `docs/codex-vault-evaluation-2026-07-17.md`)
13. Speakr. https://github.com/murtaza-nasir/speakr (`12ae19e`: `src/services/voice_profiles.py`, `src/services/citations.py`, `src/tasks/processing.py`)
14. Remento help pages. https://help.remento.co/en/articles/8365873-what-is-remento-and-how-does-it-work
15. OHMS. https://uknowledge.uky.edu/libraries_facpub/242

voice-archive evidence: `HANDOFF.md`, `docs/LOG.md` (2026-12-11 to 2026-12-13), `docs/adr/0004`, `0005` (m), (o), (al), `0008`, `docs/plans/2026-12-11-extraction-quality-round.md`, `scripts/summary_trial.py`.
