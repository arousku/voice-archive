# ASR alternatives for Finnish and Czech

Date: 2026-11-04. Scope: local, open-weight, offline ASR with Finnish (fi) and Czech (cs).
Baseline: faster-whisper large-v3 / large-v3-turbo.
Sources are primary only (model cards, official repos, papers, docs).
"Not verified" means no primary source was read for the claim.
No audio was used. No model was downloaded. Nothing was installed.

## Key finding: published FLEURS WER (fi, cs)

One paper has all four models in one table. It is the best like-for-like source.
Source: NVIDIA, arXiv 2509.14128, Table 11 (FLEURS WER %). https://arxiv.org/html/2509.14128

| Model | cs | fi |
|---|---|---|
| whisper-large-v3 | 11.33 | 7.70 |
| seamless-m4t-v2-large | 9.31 | 12.24 |
| Parakeet-TDT-0.6B-v3 | 11.01 | 13.21 |
| Canary-1B-v2 | 7.86 | 8.59 |

Reading: for Finnish, Whisper large-v3 beats Parakeet v3 by a large margin on FLEURS.
For Czech, the two are close. Canary-1B-v2 is best for Czech and close to Whisper for Finnish.
The authors of the table are NVIDIA. They also publish Parakeet and Canary. Treat the table as vendor-reported.
FLEURS is read speech. It may not match phone recordings or casual speech.

Other WER numbers disagree with this table. The Finnish-NLP card gives Whisper large-v3 FLEURS fi WER 12.04 (normalized 9.63).
That is a different normalization and setup. Do not mix numbers from different sources.
Parakeet v3 card: "WERs exclude punctuation and capitalization".
Source: https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3 and https://huggingface.co/Finnish-NLP/whisper-large-finnish-v3

## 1. NVIDIA parakeet-tdt-0.6b-v3

- Languages: the card lists "Czech (cs)" and "Finnish (fi)" among 25 European languages. It detects the language itself. Source: https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3
- Licence: CC BY 4.0 (same card).
- Size: about 0.6B parameters (card). NeMo checkpoint download size: not verified.
- ONNX int8 build (sherpa-onnx): encoder 622 MB, decoder 12 MB, joiner 6.1 MB, folder total 640 MB. Source: https://k2-fsa.github.io/sherpa/onnx/pretrained_models/offline-transducer/nemo-transducer-models.html
- Runtimes:
  - NeMo 2.4 (`pip install -U nemo_toolkit['asr']`), Linux preferred. Card lists Ampere, Blackwell, Hopper, Volta GPUs. The RTX 3060 is Ampere, but the card does not name it. Card gives no minimum VRAM figure.
  - onnx-asr: model name `nemo-parakeet-tdt-0.6b-v3`; MIT licence; CUDA, TensorRT and others. Source: https://github.com/istupakov/onnx-asr
  - sherpa-onnx: v3 int8 package is listed (see link above). Apache-2.0 (https://github.com/k2-fsa/sherpa-onnx). CUDA support for it: not verified on the repo page.
  - NeMo-Speech.cpp with q8_0 GGUF is listed on the card.
- Timestamps: "Accurate word-level and segment-level timestamps". Character level also in the NeMo example (card).
- Confidence: the model card does not mention it. NeMo docs describe word confidence under `decoding.confidence_cfg` with `preserve_word_confidence` (https://docs.nvidia.com/nemo/speech/3.0.0/asr/asr_language_modeling_and_customization.html). Open issue 15143 reports a words versus word_confidence length mismatch with this model; a fix PR 16064 exists, merge status not verified (https://github.com/NVIDIA-NeMo/Speech/issues/15143). onnx-asr "can return token-level timestamps and log probabilities". These are not the same as Whisper `avg_logprob` or `no_speech_prob`. There is no `no_speech_prob` equivalent in any source read.
- Long audio: card says up to 24 minutes with full attention on an A100 80GB, and up to 3 hours with local attention (`rel_pos_local_attn`, `att_context_size=[256, 256]`). The 24-minute figure is for an 80 GB GPU. Behaviour on 12 GB: not verified. onnx-asr says "The maximum audio length for most models is 20-30 seconds" and advises VAD.
- WER (greedy, no LM, FLEURS): cs 11.01, fi 13.21. Common Voice: not reported on the card (CoVoST column has "-" for cs and fi). Source: model card.
- Noise: average WER over all languages rises from 6.34 (clean) to 11.66 at SNR 0 and 19.88 at SNR -5 (MUSAN noise; card).
- Overlap and multi-speaker: the card says nothing. Not verified.
- Training data: 10,000 h NeMo ASR Set 3.0 plus 660,000 h pseudo-labelled Granary (card). Paper Appendix A lists ASR Granary hours cs 15043.85, fi 10856.40 (column order was inferred by the fetch tool; re-check in the PDF).
- Caveat in card: "Transcripts may be not 100% accurate"; accuracy depends on accent, noise, domain.

## 2. NVIDIA Canary models

### canary-1b-v2
- Languages: lists "Czech (cs)" and "Finnish (fi)" among 25 languages. Also does translation. Source: https://huggingface.co/nvidia/canary-1b-v2
- Licence: CC BY 4.0. Parameters: 978 million (card).
- WER FLEURS: cs 7.86 (card, self-reported), fi 8.59 (paper Table 11 above). The card has no fi row in the part I could read.
- Timestamps: word and segment level for transcription. Needs NeMo main branch "until NeMo 2.5" (card).
- Long audio: dynamic chunking with 1 s overlap, automatic in `.transcribe()` (card). Paper: 30-40 s chunks, token-level merge; Earnings22 WER 15.61 to 13.93 with parallel chunking (arXiv 2509.14128).
- Runtime: NeMo. GPUs: Ampere, Blackwell, Hopper. Needs at least 6 GB RAM to load. onnx-asr lists Canary v2 at RTFx 21 on a T4 (https://github.com/istupakov/onnx-asr).
- Confidence: not mentioned on the card. Overlap: not mentioned.
- Size download: not verified.

### canary-1b-flash
- Only English, German, French, Spanish. No Finnish or Czech. 883M parameters. CC BY 4.0. Source: https://huggingface.co/nvidia/canary-1b-flash
- Not a candidate.

## 3. Whisper fine-tunes

### Baselines (OpenAI)
- Licence MIT; large 1550 M parameters, about 10 GB VRAM; turbo 809 M, about 6 GB VRAM. Source: https://github.com/openai/whisper
- Model card says turbo is large-v3 with decoder layers cut from 32 to 4 (https://huggingface.co/openai/whisper-large-v3-turbo).
- faster-whisper: `Segment` has `avg_logprob` and `no_speech_prob` (https://github.com/SYSTRAN/faster-whisper/blob/master/faster_whisper/transcribe.py). `word_timestamps=True` gives word times. Needs CUDA 12 and cuDNN 9 (README).
- Whisper reads 30 s windows; long audio uses sliding or chunked decoding (turbo card).
- Overlap: not verified.

### Finnish
- Finnish-NLP/whisper-large-finnish-v3: fine-tune of Whisper Large V3, Apache-2.0, about 2B params in F16 safetensors (as listed). Source: https://huggingface.co/Finnish-NLP/whisper-large-finnish-v3
  - Card WER (their own eval): FLEURS test WER 10.1, normalized 8.21; base large-v3 12.04 / 9.63. Common Voice 11 test WER 11.47, normalized 8.23; base large-v3 14.81 / 10.82.
  - The card does not describe the training data used for the fine-tune (only google/fleurs listed as training set). Because FLEURS is also an eval set, check for leakage. Not verified.
- CTranslate2 versions exist (found via HF API search, https://huggingface.co/api/models?search=finnish+whisper):
  - Finnish-NLP/whisper-large-finnish-v3-ct2: same org. Card shows `faster_whisper.WhisperModel("Finnish-NLP/whisper-large-finnish-v3-ct2")` and WhisperX usage; Apache-2.0; no WER on the card (https://huggingface.co/Finnish-NLP/whisper-large-finnish-v3-ct2).
  - RASMUS/whisper-large-v3-turbo-finnish-ct2: the page says "No model card". Base, training data, WER, licence: not verified (https://huggingface.co/RASMUS/whisper-large-v3-turbo-finnish-ct2). Appears to be a turbo fine-tune by name only.
  - Others (mpasila, q-henric, Hessu): not checked.
- Because it is a large-v3 fine-tune, the segment, word timestamp and logprob behaviour is the same as stock faster-whisper. This is an inference from the format, not a quoted claim.

### Czech
- mikr/whisper-large-v3-czech-cv13: fine-tune of large-v3, Apache-2.0. Card WER 0.0789 on "the evaluation set". Dataset is listed as "None". Treat the number as unverified. Source: https://huggingface.co/mikr/whisper-large-v3-czech-cv13
- ThinkHome/whisper-large-v3-czech-cv13-ct2-fp16: CTranslate2 / faster-whisper FP16 conversion of the model above, Apache-2.0. The card says the WER "should not be treated as a new benchmark" for the conversion. Source: https://huggingface.co/ThinkHome/whisper-large-v3-czech-cv13-ct2-fp16
- Cem13/whisper-large-v3-czech and Cem13/whisper-large-v3-czech-ct2 exist (HF search). The search snippet reports eval WER about 11.36 on a "combined" dataset; I did not open the card. Not verified.
- No Czech fine-tune with a clean FLEURS or Common Voice test number against stock large-v3 was found. Not verified.

## 4. Meta MMS and Omnilingual ASR

### MMS-1B-all
- Card says it supports 1162 languages (and "1107" elsewhere on the same page); "fin" and "ces" are in the list. Source: https://huggingface.co/facebook/mms-1b-all
- Licence: CC-BY-NC 4.0 (non-commercial). 1B parameters, F32.
- Output: Wav2Vec2 CTC; example output is lowercase without punctuation. Timestamps and long-audio notes: not on the card.
- WER for fi and cs: not verified. Card has only leaderboard mean WER 22.54 (English-heavy set).
- Low priority: weak accuracy signal, non-commercial licence.

### Omnilingual ASR (omniASR)
- Languages: lang_ids.py includes `fin_Latn` and `ces_Latn` (https://github.com/facebookresearch/omnilingual-asr/blob/main/src/omnilingual_asr/models/wav2vec2_llama/lang_ids.py). Paper: 1,600+ languages (https://arxiv.org/abs/2511.09690).
- Licence: Apache 2.0 for code and models (README).
- Per-language results for the 7B LLM-ASR (CSV in repo): ces_Latn CER 1.9, 318.3 training hours; fin_Latn CER 1.2, 329.6 training hours. This is character error rate, not WER. The test set is not named in the CSV. Source: https://github.com/facebookresearch/omnilingual-asr/blob/main/per_language_results_table_7B_llm_asr.csv
- Variants (README, https://github.com/facebookresearch/omnilingual-asr):
  - CTC 300M: 325 M params, 1.3 GiB download, about 2 GiB VRAM.
  - CTC 1B: 975 M, 3.7 GiB, about 3 GiB. CTC 3B: 3.08 B, 12 GiB, about 8 GiB.
  - LLM 1B: 2.28 B, 8.5 GiB, about 6 GiB. LLM 3B: 4.38 B, 17 GiB, about 10 GiB. LLM 7B: 7.8 B, 30 GiB, about 17 GiB.
  - VRAM figures are for batch size 1, 30 s audio, BF16, A100.
- Long audio: "only audio files shorter than 40 seconds are accepted" for CTC and LLM models. `omniASR_LLM_Unlimited_*_v2` models handle unlimited length (README).
- Runtime: fairseq2 and libsndfile. No ONNX or CTranslate2 build found in the README.
- Timestamps and confidence: not mentioned in the README.
- Fit on RTX 3060 12 GB: README VRAM table suggests CTC 1B/3B and LLM up to 3B fit. WSL2 behaviour with fairseq2: not verified.
- FLEURS or Common Voice WER for fi and cs: not verified.

## 5. Other models checked

| Model | Finnish | Czech | Licence | Note | Source |
|---|---|---|---|---|---|
| Qwen3-ASR-1.7B | yes (listed) | yes (listed) | Apache-2.0 | About 2B params. Timestamps need a separate ForcedAligner whose 11 languages do not include fi or cs. Per-language WER for fi and cs not reported (only a 10-language FLEURS aggregate, 12.60). | https://huggingface.co/Qwen/Qwen3-ASR-1.7B |
| SeamlessM4T v2 large | yes | yes | CC-BY-NC 4.0 | 2.3B params. FLEURS cs 9.31, fi 12.24 (arXiv 2509.14128). Non-commercial. | https://huggingface.co/facebook/seamless-m4t-v2-large |
| Voxtral-Mini-3B-2507 | not listed | not listed | Apache-2.0 | Transcription list: en, es, fr, pt, hi, de, nl, it. Not a candidate. | https://huggingface.co/mistralai/Voxtral-Mini-3B-2507 |
| Canary-1b-flash | no | no | CC BY 4.0 | See section 2. | https://huggingface.co/nvidia/canary-1b-flash |

Not checked: Gemma 3n audio, IBM Granite speech, Google USM, Seamless streaming, Whisper distil variants. Not verified whether they fit.

## WSL2 and CUDA

NVIDIA's WSL guide: WSL 2 is required; GeForce and RTX GPUs are supported; do not install a Linux driver inside WSL (https://docs.nvidia.com/cuda/wsl-user-guide/index.html).
It lists limits: pinned memory is limited, full unified memory is unavailable.
Nothing read states that Parakeet, Canary or Omnilingual run on WSL2 with an RTX 3060 12 GB. No source names that GPU for these models. Not verified for any candidate.
The RTX 3060 is Ampere, and NeMo cards list Ampere. This is an inference, not a test.

## Comparison table

| Model | fi | cs | FLEURS WER fi / cs | Licence | Runtime | Word times | Confidence | Long audio |
|---|---|---|---|---|---|---|---|---|
| Whisper large-v3 (baseline) | yes | yes | 7.70 / 11.33 | MIT | faster-whisper (CT2) | yes | avg_logprob, no_speech_prob | 30 s windows, sequential |
| Finnish-NLP large-finnish-v3 (CT2 exists) | fine-tune | no | card: 10.1 vs 12.04 base (own eval) | Apache-2.0 | faster-whisper | yes (same engine) | same as Whisper | same |
| mikr czech-cv13 (CT2 by ThinkHome) | no | fine-tune | no valid number | Apache-2.0 | faster-whisper | yes (same engine) | same as Whisper | same |
| Parakeet-TDT-0.6B-v3 | yes | yes | 13.21 / 11.01 | CC BY 4.0 | NeMo, onnx-asr, sherpa-onnx | word + segment | NeMo word confidence (bug open) | 24 min full attn (A100 80GB), 3 h local attn |
| Canary-1B-v2 | yes | yes | 8.59 / 7.86 | CC BY 4.0 | NeMo (onnx-asr lists it) | word + segment (NeMo main) | not mentioned | auto chunking, 1 s overlap |
| Omnilingual 7B LLM | yes | yes | CER 1.2 / 1.9 (not WER) | Apache-2.0 | fairseq2 | not mentioned | not mentioned | 40 s, or Unlimited variant |
| Qwen3-ASR-1.7B | yes | yes | not reported | Apache-2.0 | not checked | not for fi/cs | not checked | supported |
| MMS-1B-all | yes | yes | not verified | CC-BY-NC | Transformers CTC | no | no | not mentioned |
| SeamlessM4T v2 | yes | yes | 12.24 / 9.31 | CC-BY-NC | Transformers | no | no | not mentioned |

## What to try first

1. Run Canary-1B-v2 (NeMo) next to faster-whisper large-v3 on your own consented test clips. It has the best published cs and near-best fi.
2. Run Parakeet v3 via onnx-asr or sherpa-onnx with VAD. Use it for Czech or as a second opinion, not as the main Finnish engine.
3. Try Finnish-NLP/whisper-large-finnish-v3-ct2 as a drop-in for fi. It keeps the current faster-whisper code and fields.
4. Score all engines on your clips with one fixed normalization. Public WER numbers use different setups.
5. Treat Omnilingual CTC/LLM 3B as a later experiment. Its CER is promising, but the toolchain and WER are unproven.

## Open questions

- How do Parakeet and Canary compare to Whisper on phone audio, noise, and casual speech? FLEURS does not answer this.
- Does a no_speech or low-confidence signal exist for Parakeet and Canary that we can trust? Check the TDT confidence fix status.
- Does NeMo run on WSL2 with an RTX 3060 12 GB for 10-minute clips? Not verified. Needs a test.
- How do the models behave on overlapping speakers? No source read says anything.
- Is there a Czech fine-tune with a clean test number? None found.
- Does the Finnish-NLP fine-tune leak FLEURS into training? The card is unclear.
- Omnilingual: what test set gives the per-language CER, and what is the WER?

---

# Part 2: Hosted ASR services (data terms, fi and cs)

Date: 2026-11-04. Documentation only. No audio sent, no API called, no sign-up, no key.

## Owner decision needed

Using any hosted service needs an explicit owner decision. AGENTS.md bans it today:
- line 9: do not upload or transmit real family audio or transcripts to a cloud agent or LLM without exact approval;
- line 50: "No telemetry, network callbacks, speech uploads, crash-reporting SDKs or auto-cloud AI fallback";
- line 51: "No remote LLM calls, even to claimed confidential-computing endpoints, until a separate, reviewed approval design exists".

This section is a reading list for that decision. It does not recommend any service.
"Vendor statement, not verified" means the claim is a docs or marketing promise. No audit was read.
I do not call any service private or safe. Terms change; recheck the cited page before any decision.
Contract terms (DPA, enterprise order forms) were not read unless a URL says so.

## Summary table

| Vendor | fi / cs | Stores by default | Trains by default | No-retention route | EU region | Price (as read) |
|---|---|---|---|---|---|---|
| Google STT (Chirp) | yes / yes | no logging (opt-in program) | only if opted in to logging | default is off | eu location listed | see below |
| Azure AI Speech | yes / yes | real-time and fast: no; batch: your storage | not stated on page read | default for real-time | not read | not verified |
| Amazon Transcribe | yes / yes | content may be stored | content may be used | org opt-out policy | eu regions exist | $0.006/min batch |
| OpenAI audio | whisper-1 98 langs; new model not verified | abuse logs up to 30 days | no (API) | ZDR by approval | eu.api.openai.com | $0.006/min |
| ElevenLabs Scribe | yes / yes | not read | not read | Zero Retention Mode (Enterprise) | Enterprise only | $0.22/h |
| Deepgram | yes / yes | yes, retained | yes (program default) | `mip_opt_out=true` | api.eu.deepgram.com | $0.0043/min |
| AssemblyAI | yes / yes (Universal-2) | audio 24-48 h, transcript 30 d | per contract; opt-out | ZDR not for async | EU servers | $0.15/h |
| Speechmatics | yes / yes | batch 7 days | no, opt-in discount | realtime not stored | EU/US/AUS choice | $0.45/h std |
| Mistral Voxtral | no / no | n/a | n/a | n/a | n/a | n/a |

## Google Cloud Speech-to-Text (Chirp)

- fi / cs: yes. Language table lists `chirp_3`, `long`, `short` in region `eu` for fi-FI and cs-CZ; `chirp_2` also listed in other regions (not every region row read). Source: https://docs.cloud.google.com/speech-to-text/docs/speech-to-text-supported-languages
- Stores: "By default, Cloud Speech-to-Text does not log customer audio data or transcripts." Source: https://docs.cloud.google.com/speech-to-text/docs/data-logging
- Trains: only when you opt in to the data logging program (set per project). Then Google uses logged data to improve its products. Logged data is not deleted with the project; a deletion request form is needed. Same source.
- No-retention route: the default. No separate ZDR page was read. Vendor statement, not verified beyond the docs page.
- Region: the `eu` location exists in the language table. Whether all processing stays in the EU: not verified.
- Subprocessors: DPA section 11 covers authorization, 30 days notice of new subprocessors, and a right to object by terminating. List not read. Source: https://cloud.google.com/terms/data-processing-addendum
- Price: a search snippet says V2 standard $0.016/min. I could not read the pricing page. Not verified. https://cloud.google.com/speech-to-text/pricing

## Azure AI Speech

- fi / cs: yes. fi-FI and cs-CZ have real-time, batch, fast transcription and "Azure LLM Speech" marks. Source: https://learn.microsoft.com/en-us/azure/ai-services/speech-service/language-support?tabs=stt
- Stores: "For real-time speech to text, audio input is processed only on the Azure's server memory, and no data is stored at rest." Real-time, fast transcription, pronunciation assessment and speech translation: "Microsoft does not retain or store the data". In batch you give your own storage. Output may sit in Microsoft storage if you give none; delete by API or `timeToLive`. Source: https://learn.microsoft.com/en-us/legal/cognitive-services/speech-service/speech-to-text/data-privacy-security (redirects to the Foundry copy of the page)
- Trains: this page does not say. Not verified.
- Containers: the page says speech containers run in your own environment and audio is "not sent to the cloud based Speech service". Container language coverage for fi and cs: not verified. This is a possible local-ish route. It still needs the owner to decide, since containers may need billing calls to Azure. Not verified.
- Region and subprocessors: not read. Price: the pricing page showed "$-" for all rates. Not verified.

## Amazon Transcribe

- fi / cs: yes. fi-FI and cs-CZ: batch and streaming. Source: https://docs.aws.amazon.com/transcribe/latest/dg/supported-languages.html
- Stores and trains: AWS AI services opt-out page says: "AWS AI services may use and store customer content for service improvement ... or model training". It may store content in a Region other than the one you use. Source: https://docs.aws.amazon.com/organizations/latest/userguide/orgs_manage_policies_ai-opt-out.html
  - Whether Transcribe is on the supported-services list of that policy: not verified (list page not read).
- No-retention route: AWS Organizations AI services opt-out policy. Opting out deletes earlier stored copies kept for improvement (same page). This is not a "zero retention" promise for content needed to run the job.
- Region: eu-central-1, eu-west-1, eu-west-2, eu-north-1 (batch) and others are listed. Source: https://docs.aws.amazon.com/transcribe/latest/dg/what-is.html
- Price: batch $0.006/min and streaming $0.01/min in the US East examples. Source: https://aws.amazon.com/transcribe/pricing/ (tier table not seen).

## OpenAI audio API

- fi / cs: `whisper-1` "supports 98 languages, but accuracy varies by language". The page does not name Finnish or Czech. The current `gpt-transcribe` model page does not list languages by name. Not verified for fi/cs. Source: https://developers.openai.com/api/docs/guides/speech-to-text
- Timestamps: word and segment timestamps only for `whisper-1`, which the page says is deprecated (shutdown listed for 2027-02-26). File limit 25 MB. Same page.
- Stores: abuse monitoring logs kept "up to 30 days" unless law requires more. Source: https://developers.openai.com/api/docs/guides/your-data
- Trains: "data sent to the OpenAI API is not used to train or improve OpenAI models" unless you opt in. Same page. Vendor statement, not verified.
- No-retention route: Zero Data Retention "subject to prior approval by OpenAI"; contact sales. `/v1/audio/transcriptions` is ZDR-eligible. Same page.
- Region: `eu.api.openai.com` for EEA and Switzerland. It needs ZDR or modified abuse monitoring, approval, and an amendment. Same page.
- Price: `whisper-1` and `gpt-4o-transcribe` about $0.006/min; `gpt-4o-mini-transcribe` about $0.003/min. Source: https://developers.openai.com/api/docs/pricing

## ElevenLabs Scribe

- fi / cs: both in the top tier "Excellent (up to 5% WER)" on the vendor page. That figure is a vendor claim; no test set is named there. Word-level timestamps and speaker IDs. Source: https://elevenlabs.io/docs/capabilities/speech-to-text
- Price: $0.22 per hour (Scribe), $0.39 per hour (realtime), from the pricing FAQ. Source: https://elevenlabs.io/pricing/api
- Zero Retention Mode (ZRM): a search result summary says audio and transcript are not kept after processing. I could not open the ZRM docs page (HTTP 403). Plan and enablement steps: not verified. Contact the vendor.
- Region: "Data residency is an Enterprise feature". EU environment exists. ZRM "is not enabled automatically" in isolated environments. Processing "may nevertheless occur outside of the selected location", including by subprocessors; list not given. Source: https://elevenlabs.io/docs/overview/administration/data-residency
- Default storage and training for standard accounts: not read. Not verified.

## Deepgram

- fi / cs: Nova-3 lists `cs` and `fi` in monolingual and multilingual lists. Source: https://developers.deepgram.com/docs/models-languages-overview
- Stores and trains: by default audio and transcripts are retained, "Retained to improve our models". Requests join the Model Improvement Program by default. Source: https://developers.deepgram.com/trust-security/your-data
- No-retention route: add `mip_opt_out=true` to each request. "Opting out gives you zero data retention"; request metadata and usage logs are still recorded. Same page. Also https://developers.deepgram.com/docs/the-deepgram-model-improvement-partnership-program
- Region: `api.eu.deepgram.com`. For in-region handling, also set `mip_opt_out=true`. Same page.
- Price: Nova-3 pre-recorded $0.0043/min monolingual, $0.0052/min multilingual (pay as you go). Source: https://deepgram.com/pricing
- Subprocessors: not shown on the pages read.

## AssemblyAI

- fi / cs: both listed under Universal-2 in the "Good accuracy (over 10% to 25% WER)" group. Newer models: not verified. Source: https://www.assemblyai.com/docs/getting-started/supported-languages
- Stores: without TTL or BAA, uploaded audio deletion starts at 24 h and ends within 48 h; transcripts follow 30 days; you can delete on request. Source: https://assemblyai.com/docs/faq/how-long-does-aai-retain-data
- Trains: "Only certain files ... as permitted by the applicable contract" are used for training. Opt-out exists. Files from European servers are excluded. Same page.
- No-retention route: ZDR is offered for streaming, sync STT, dictation, TTS, LLM Gateway if you opt out of training. The page does not describe ZDR for asynchronous pre-recorded transcription. Same page.
- Region: European servers selectable. Subprocessors: not read.
- Price: Universal-2 pre-recorded $0.15 per hour. Source: https://www.assemblyai.com/pricing

## Speechmatics (UK company; EU/US/AUS processing choice)

- fi / cs: both in the transcription language table. Source: https://docs.speechmatics.com/speech-to-text/languages
- Stores: batch "Audio files, transcripts, and job configuration are stored for 7 days, then deleted automatically"; delete sooner by API. Realtime audio "is never recorded or stored". Source: https://docs.speechmatics.com/administration/security-and-compliance
- Trains: pricing page says "No data logging for model training by default"; a cheaper rate needs opt-in ("Off by default on your account"). Source: https://www.speechmatics.com/pricing . Vendor statement, not verified.
- Region: pricing page says processing location can be EU, US or AUS (same page).
- DPA and subprocessors: a search summary says the Trust Center holds the DPA behind a request and NDA. I did not open it. Not verified.
- Price: batch standard $0.45/h, enhanced $0.75/h (with training opt-in: $0.30 and $0.50). Same pricing page.

## Mistral Voxtral

- Voxtral Mini Transcribe V2 supports 13 languages (en, zh, hi, es, ar, fr, pt, ru, de, ja, ko, it, nl). Finnish and Czech are not listed. Source: https://docs.mistral.ai/capabilities/audio_transcription
- Not a candidate. Data terms not read.

## Other EU vendors

- Gladia (France): I found only Gladia's own blog pages, which conflict on training defaults (Starter vs Enterprise) and did not name Finnish or Czech. Treat as not verified. Example: https://www.gladia.io/blog/enterprise-and-on-premise-speech-to-text-security-sla-and-data-residency
- Not checked: Soniox, Rev, Voxtral via third parties, Google Gemini audio, Azure OpenAI.

## Reading the data terms

- Default no-store: Google (no logging unless opted in), Azure real-time and fast transcription, Speechmatics realtime. All are vendor statements.
- Needs an opt-out flag each request: Deepgram (`mip_opt_out=true`).
- Needs approval or contract: OpenAI ZDR, ElevenLabs ZRM and EU residency (Enterprise), AWS org opt-out policy for training use.
- Async upload services keep files for days: AssemblyAI (24-48 h audio, 30 d transcript), Speechmatics (7 days), OpenAI abuse logs (up to 30 days).
- WER for fi and cs: no hosted vendor gave a primary, test-set-named WER in the pages read. ElevenLabs and AssemblyAI give tier bands only.

## Open questions (Part 2)

- Does the owner allow any cloud ASR at all? If yes, which data class (family audio vs synthetic)?
- Which plan gives a written zero-retention term (not only docs)? Needs vendor contact or DPA review.
- Do the DPAs name subprocessors and allow audit? Not read for any vendor.
- Azure speech containers: do they support fi and cs, and do they need a billing call to Azure?

---

# Part 3: Which hosted services are usable

Date: 2026-11-04. Documentation only. No audio sent, no account made, no API called, no key used.
Goal: a private person, self-serve account, zero storage, zero training on family voice.
"Vendor statement, not verified" marks a promise from a vendor page. I do not call any service private or safe.
Many pages were read through a summarising fetch tool. Re-read the quoted clause on the live page before any decision.

## 1. Quality evidence for fi and cs

| Vendor | Number found | Test set, date, URL |
|---|---|---|
| Google (Chirp 2/3) | no fi/cs number found | Open ASR Leaderboard paper has Google only in English tables (arXiv 2510.06961v4, counts "as of 27 March 2026", https://arxiv.org/html/2510.06961v4) |
| Azure AI Speech | no fi/cs number found | none read |
| Amazon Transcribe | no fi/cs number found | none read |
| ElevenLabs Scribe v2 | band only: fi and cs in "Excellent (up to 5% WER)" | vendor page, no test set or date: https://elevenlabs.io/docs/overview/capabilities/speech-to-text . Launch post (2025-02-26) shows FLEURS and Common Voice only as bar charts, no fi/cs text: https://elevenlabs.io/blog/meet-scribe |
| Deepgram Nova-3 | no fi/cs number found | none read |
| AssemblyAI | fi 10.10% WER (Universal-2); cs no number | FLEURS, vendor doc, Jan 2026: https://www.assemblyai.com/docs/pre-recorded-audio/benchmarks.md (first-party, not independent) |
| Speechmatics | no fi/cs number found | Ursa 2 post (2024-10-11) shows FLEURS per language only as chart images, text names only es 3.3 and pl 4.4: https://www.speechmatics.com/company/articles-and-news/ursa-2-elevating-speech-recognition-across-52-languages |
| OpenAI | no fi/cs number found for hosted models | launch post returned HTTP 403; model page gives no per-language data and marks `gpt-4o-transcribe` deprecated: https://developers.openai.com/api/docs/models/gpt-4o-transcribe |

- The independent Open ASR Leaderboard paper covers only de, fr, it, es, pt in its multilingual track. It has no fi or cs (same arXiv link).
- A search for Artificial Analysis found its AA-WER v2 (AgentTalk, VoxPopuli, Earnings22). It is a blended score. No fi/cs split was found. Page: https://artificialanalysis.ai/speech-to-text/non-streaming (not opened by me; seen in search only).
- A search snippet from an ElevenLabs marketing page claims FLEURS fi 3.1 and Common Voice fi 5.5. Another page on the same site gives a different Scribe v1 figure (2.4). Vendor claims that disagree. I did not use them.
- Local baseline from Part 1 for comparison: Whisper large-v3 FLEURS fi 7.70, cs 11.33 (NVIDIA, arXiv 2509.14128). No hosted number above is on the same footing.
- Conclusion: there is no like-for-like fi/cs evidence for any hosted vendor. Only the owner's own clip can fill this gap.

## 2. Access for an individual (zero retention, no training)

- Google: default no logging. Quote (Part 2 source): "By default, Cloud Speech-to-Text does not log customer audio data or transcripts." Needs a Google Cloud account with billing. No sales step found. Vendor statement, not verified. https://docs.cloud.google.com/speech-to-text/docs/data-logging
- Azure: real-time and fast transcription "no data is stored at rest" (Part 2 source). Needs an Azure subscription. Training default not stated on that page. Vendor statement, not verified.
- Amazon: opt-out is an AWS Organizations AI services policy, not a per-request flag. Whether a single personal account can use it, and whether Transcribe is covered: not verified. https://docs.aws.amazon.com/organizations/latest/userguide/orgs_manage_policies_ai-opt-out.html
- ElevenLabs: needs Enterprise. Quote from the ZRM article: "Enterprise customers can use Zero Retention Mode"; also "select enterprise customers"; API use is `enable_logging=false`; access may be restricted at ElevenLabs' judgment. https://elevenlabs.io/docs/eleven-api/resources/zero-retention-mode . The older `/overview/administration/zero-retention-mode` URL still returns 403; Wayback is blocked in this tool. Default retention and training for self-serve accounts: not verified.
- Deepgram: `mip_opt_out=true` per request. Quote: "Set `mip_opt_out=true` and the request is excluded from model improvement." The page states no plan limit. Request metadata and usage logs remain (Part 2). https://developers.deepgram.com/trust-security/your-data
- AssemblyAI: ZDR is not described for async pre-recorded files. Without a contract, audio is deleted within 24-48 h and transcripts after 30 days (Part 2 source). Training opt-out exists. Not a zero-retention route for file upload.
- Speechmatics: self-serve pay-as-you-go needs a card, no minimum spend. Quote: "No data logging for model training by default" for both plans. Batch files stay 7 days (Part 2). Free trial: $100 credits, no card. https://www.speechmatics.com/pricing
- OpenAI: not self-serve. Quote: "Currently, these controls are subject to prior approval by OpenAI and acceptance of additional requirements." Contact sales. Data residency also needs sales approval. https://developers.openai.com/api/docs/guides/your-data

## 3. Terms (DPA, subprocessors, region)

- Google DPA https://cloud.google.com/terms/data-processing-addendum:
  - 10.1: "Subject to Google's data location commitments under the Service Specific Terms ... Customer Data may be processed in any country where Google or its Subprocessors maintain facilities." The location commitments sit in the Service Specific Terms, which I did not read. EU-only processing: not verified.
  - 11.2: names, locations and activities of subprocessors are in Appendix 4. 11.4: 30 days notice of a new subprocessor; object within 90 days by terminating.
- ElevenLabs DPA https://elevenlabs.io/dpa: Section 1 says it covers self-serve ("Customer" means "you"). 6.1 general authorisation for subprocessors, list at compliance.elevenlabs.io (not read). 6.3: 30 days notice. 13.1: hosting location "may" be requested, at ElevenLabs' discretion. 13.1.1 to 13.1.3: processing can still occur elsewhere (subprocessors, support, moderation). Audio leaving the EU: possible per 13.1.
- AWS: the SCCs are in the Service Terms and "will apply automatically" for transfers (https://aws.amazon.com/compliance/gdpr-center/). Customer chooses the Region. The sub-processor list is on a separate AWS page, not read. The AI opt-out page says content may be stored in another Region (Part 2). Audio leaves the EU: not verified.
- Microsoft: DPA index page read, clause text not reached (truncated). Subprocessor, EU Data Boundary and Speech clauses: not verified. https://www.microsoft.com/licensing/docs/view/Microsoft-Products-and-Services-Data-Protection-Addendum-DPA
- Deepgram: no DPA text. The compliance page says request compliance documents through an Account Executive and gives an AU DPA by contact form. EU endpoint `api.eu.deepgram.com` exists. Subprocessors: https://deepgram.com/subprocessors returned 404. https://developers.deepgram.com/docs/data-privacy-compliance
- AssemblyAI: subprocessor page redirects to a Vanta trust portal that loaded no data for me. DPA: not read. Not verified.
- Speechmatics: pricing page lists "Data processing location choice (EU, US, AUS)" for both plans. DPA: pricing page does not mention it; Trust Center not reachable (trust.speechmatics.com did not resolve). Not verified.
- OpenAI: the data-controls page does not mention a DPA. EU residency (EEA + Switzerland) needs sales approval, ZDR or Modified Abuse Monitoring, and a Modified Retention amendment.

## 4. Verdict table

Prices from Part 2 plus pages read now. Google price is from a search snippet of Google's page ($0.016/min = $0.96/h standard V2; Dynamic Batch $0.003/min); the live page text did not load. Azure: page shows "$-" placeholders, price not verified.

| Vendor | fi/cs quality evidence | Zero-retention for individual | EU processing | Price per hour | Usable now? |
|---|---|---|---|---|---|
| Google STT / Chirp | none | yes by default (vendor statement, not verified) | not verified (DPA 10.1 allows any country) | about $0.96 (snippet) | Possible. No quality number. Opt-in logging must stay off. EU-only not shown. |
| Azure AI Speech | none | yes by default for real-time (vendor statement, not verified) | not verified | not verified | Possible. Price, training and region unread. |
| Amazon Transcribe | none | not verified (org policy) | EU Regions exist; storage may be elsewhere | about $0.36 (batch $0.006/min) | No. No clear per-request route; policy tied to Organizations. |
| ElevenLabs Scribe | band only (<=5%, vendor) | needs contract (Enterprise) | no: residency Enterprise only, processing may be elsewhere | $0.22 | No for zero-retention. Default self-serve terms unread. |
| Deepgram Nova-3 | none | yes by setting (`mip_opt_out=true`) | yes endpoint exists; DPA not read | about $0.26 | Possible. Logs of metadata remain. DPA unread. |
| AssemblyAI | fi 10.10 (vendor, FLEURS); cs none | no for async upload (24-48 h audio, 30 d text) | EU servers exist; subprocessors not read | $0.15 | No. Files kept by design. |
| Speechmatics | none | not for batch (7 days); realtime not stored (vendor) | yes by choice (vendor statement) | $0.45 std, $0.24 Melia 1 | Possible with 7-day batch retention. DPA unread. |
| OpenAI | none for hosted models | needs contract (sales approval) | needs contract | about $0.36 (`gpt-4o-transcribe` deprecated) | No. fi/cs not named; ZDR needs sales. |

## 5. Shortlist for a one-off test (owner records his own clip)

This is not a recommendation to upload family audio. Use a clip the owner reads himself, with no family voices and no private content, and only after the owner approves the AGENTS.md exception.
1. Google STT Chirp 3, region `eu`: only vendor with a documented default of no logging and a self-serve path. Tests whether quality justifies the open DPA 10.1 question.
2. Deepgram Nova-3 with `api.eu.deepgram.com` and `mip_opt_out=true`: only per-request opt-out with no stated plan limit. Cheap. Metadata still logged.
3. Speechmatics (EU location, no training opt-in): states "no data logging for model training by default" and has a $100 trial. Batch files stay 7 days, so use only the test clip.
Azure is the next candidate once its price and training terms are read. Compare any result against local Canary-1B-v2 and Whisper on the same clip with one fixed normalisation.

## Open questions (Part 3)

- Read the Google Service Specific Terms location clause, the Azure DPA, the AWS sub-processor page and the ElevenLabs subprocessor list.
- Does a personal ElevenLabs, AssemblyAI or Speechmatics account get a signed DPA? Needs vendor contact.
- Get fi/cs numbers from a named independent set. None was found for any hosted vendor.
