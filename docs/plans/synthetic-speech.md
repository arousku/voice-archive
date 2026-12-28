# Voice Archive | Synthetic speech benchmark v1

**Design proposal · offline · no pilot changes.** Can a change preserve what the speaker meant, especially whether anyone has to do something and when? Use this benchmark to reject regressions and select one change for further evaluation. Synthetic speech cannot establish performance on spontaneous family speech, reopen the ASR decision, or pass M4 or M5.

## Start with one contrast

Play tuning cases 01 and 02 in the same voice through the same codec. The first means “I'll call the harbour tomorrow.” The second means “I won't call the harbour tomorrow.” Expect exactly one explicit Todo across the pair, on 01 only. With a checked Recorded time of 2026-02-10 10:00 +02:00, expect 11 February on 01. Repeat with an unchecked clock and keep the word *huomenna* without computing a day. Set Imported time to 15 February in both trials.

If the caption for 02 loses *en*, record a polarity loss even when the remaining words match. If the intact text also produces a Todo, record a separate extraction fault. If 01 disappears, a system returning nothing cannot win on false positives. Both members must pass to credit the pair.

## Freeze the cases before comparing systems

| Partition | Composition | Purpose |
|---|---|---|
| Tuning | [24 fictional scripts](synthetic-speech-tuning.csv) in 12 pairs | Debug and choose one variant. Cases 01–04, 13–16 plus the controls below make a quick check. |
| Synthetic Holdout | 12 new pairs written independently after the rubric is settled | One comparison against the baseline. Keep the scripts and audio sealed until selection. |
| No speech | 5 s silence, 10 s shaped noise, 8 s of generated taps, 35 s of room-like noise | Detect invented speech, repeated captions and invented Items. Use fresh durations and seeds in the Holdout. |

For each partition use nine Finnish pairs, one Czech, one Finnish–English and one Finnish–Czech. Cover polarity, softeners, time, self-repair, play or reported speech, repeated versus distinct actions, Memory, Memo, inflected names and language switches. Include at least six scripts without Items and ten explicit Todos. In the Holdout use different situations, verbs, names and sentence structures. Include a child-directed present action voiced by an adult, a conditional, a quoted command and an interrupted account. Keep paraphrases, speakers derived from one voice, and all audio variants of a script together across splits. Use distinct voice identities between splits. Never tune on an inspected Holdout. Retire it to tuning after disclosure and build a fresh one for a new decision.

The CSV is a design aid. Each pipe separates Items. E means explicit, V vague, and a dash means no due phrase. The watch column names a vulnerable phrase for inspection. A word hit alone earns no credit. Before rendering, have a fluent reviewer apply the [guide](../labelling-guide.md) independently, resolve disagreements and freeze exact Spans, action and object, speaker, polarity, due words, allowed Event time and prohibited claims per case. Mark uncertain interpretations exploratory before running. In particular, 07–08 propose following the last correction or cancellation. Keep those separate pending agreement. Never infer that all child-directed requests are negatives.

## Produce repeatable audio locally

1. Use two licensed offline synthetic adult voices per partition capable of the scripted languages. No cloning, family material, private Name list, real Archive, cloud calls or automatic downloads. Use isolated temporary Archive and State roots with cloud and Todo pass disabled. Keep generated audio and model output outside the checkout and sync folders.
2. Render both voices on every script. Use ordinary and brisk conversational delivery respectively, matched within each pair. Voice and pace are confounded here, so compare systems within each render. Include natural pauses and colloquial forms. Add a separate long version of the episode pair in each voice with fictional neutral play talk and pauses placing the relevant phrase across 30 s. Target 35–45 s total. Check the added talk introduces no Items.
3. Listen before ASR. Reject misread negatives, language switches or names. Record what was actually spoken, including repetitions, in a synthetic reference. Hand-mark action and time boundaries in decoded audio milliseconds. Freeze before testing. Keep short fragments and report how many clips fall in the usual 5–10 s range.
4. For each accepted take make three matched files. A is clean 16 kHz stereo PCM. B encodes A as [current Kodak format](../02_IMPLEMENTATION_PLAN.md#post-pilot-considerations-proposals-not-commitments), MPEG-2 Layer III, 160 kbps CBR, no Xing/LAME header. C adds seeded pink noise at +10 dB active-speech SNR before the same encode. Use identical gain with headroom, verify no clipping, probe format and check decoded timing for encoder delay. B minus A isolates encoding. C minus B estimates noise cost. Neither simulates the recorder microphone.
5. Each partition has (24 × 2 + 2 × 2) × 3 = 156 speech files plus four no-speech controls encoded as B. Freeze file hashes, script and take IDs, reference revision, synthesis engine and voice versions, license, seed, speed, processing commands and decoded duration. Reuse identical bytes for both arms. Reject missing or duplicate IDs and split leakage.

## Run three comparisons

| Input | Measure | What a failure tells us |
|---|---|---|
| Audio → local ASR | Compare machine captions to the heard references, including missing segments | Did speech recognition lose the intent or its timing? |
| Heard reference → Items | Feed the same frozen text to the local extractor with the same settings on every arm | Can extraction handle the words when heard correctly? |
| Audio → Transcription → Items | Use the actual Transcription and normal Unclear handling. Check the displayed Summary line, Span, audio jump and Event time | What reaches review, including omissions caused by abstention? |

Use [Whisper large-v3](../ASR.md) as the baseline with VAD on and a frozen language configuration. For an optional diagnostic use Finnish forced for Finnish and auto for the rest. This diagnostic uses the known language. For the main comparison run a single fixed policy (auto for all clips) without revealing the script language. First challenger changes only VAD to off. Pin device, compute type, decoding settings, local qwen3:14b revision, notes2 prompt, seed and clock. Record version hashes, runtime and peak memory. Run baseline twice on tuning to expose instability. Alternate arm order by pair. Cache identical extraction inputs within a run. Use deterministic doubles for offline unit checks and report real-model trials separately.

Use the existing benchmark for WER with synthetic Corrections in a disposable copy. Keep the pipeline copy free of Corrections. Bind every output to its own Transcription ID and hash. Never refresh a labelled Record in place. These comparisons require a future harness. Existing commands alone do not compute the proposed measures.

## Count the mistakes that change meaning

- **Primary** — Count pairs where both scripts have the right actions, polarity, Item types, distinct Item counts and time handling. Require both voices to pass. Report out of 12 per condition, with exploratory pairs separately identified and removed from the decision denominator. Report the long versions separately.
- **Recognition** — Pool substitutions, deletions and insertions over reference words for strict and normalised WER per language and condition using the [existing rules](../ASR.md). Also count negation, name, number, language switch and due-phrase losses per opportunity. For silence or noise count nonempty captions and Items per control. Never divide by zero.
- **Items** — A reviewer blind to arm matches each prediction at most once to a same-type Label with the same meaning and supporting Span in its input. Use the audio anchors across different wordings. Count extras and duplicates as false positives and unmatched Labels as misses. Report precision and recall by type, explicit Todo recall, false Todos per no-Todo clip, unsupported Summary lines and Unclear counts. Missing output on a positive counts as a miss. Report undefined ratios as unavailable. This semantic review is separate from va score.
- **Time and playback** — Count incorrect or unsupported computed days, missing eligible days and changed due words separately. Recheck time cases with the clock unchecked and with a softener. Neither should produce a computed relative day. For timed outputs report start and end errors and how many fall within ±500 ms of both anchors. Check that playback with 400 ms preroll contains the first relevant word. Mark unavailable timing explicitly.
- **Attribution** — For each failure inspect the caption and both extraction paths. Report lost speech, extraction error on intact words, Unclear suppression, display error or unresolved interaction. Multiple causes can coexist.

## Decision and report

Proposed regression rules, independent of the pilot. Block a clean verdict for any missing run, changed fixture, unreviewed critical case or broken scorer. Plant a dropped negative, swapped day, duplicate Todo, omitted second action, invented silence caption and shifted timestamp of +1 s. Each must trigger its intended counter before model comparison.

Reject a challenger with any new false Todo on a negative, unsupported computed day, invented Item on noise, or lost explicit Todo previously captured on clean or Kodak audio. List inherited failures even on a tie. Advance only if the challenger improves at least one eligible Kodak pair, loses none there and does not reduce clean or noisy pair totals. Otherwise retain the baseline. Treat a gain within baseline repeat variation as inconclusive. These are conservative screening choices. Twelve related pairs cannot support a population claim.

Publish one table per condition with eligible pairs, wins/losses/ties by pair ID, explicit Todos found/expected, false Todos/opportunities, wrong days/opportunities, WER counts, Unclear count and wall seconds per audio minute. Attach a failure ledger keyed by case, voice, condition, arm, stage and violated expectation. Never count codec or voice repetitions as independent scripts. Record the decision, unresolved cases and exact run configuration. A synthetic win warrants further review only.
