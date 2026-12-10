# Local ASR for colloquial Finnish — 2026-12-10

Scope: open weights for offline use on an RTX 3060 with 12 GB VRAM and 7 GB WSL RAM. Read-only, nothing downloaded. Local results and acceptance criteria below come from the owner's task brief.

## Key findings

- **Try punctuation on the existing Aalto output first.** The owner's Name-list fixed the name errors, but only 7 of 12 summary lines were true. Adding sentence boundaries tests a different explanation without changing any recognized word.
- **The best new acoustic trial is Aalto's 36-layer E-Branchformer.** In the same study, it scored 16.11% WER on spontaneous Lahjoita puhetta (LP). The already-tested 48-layer Transformer scored 16.27%. That small gap supports a controlled trial, with little reason to expect a large gain. [S1, S2]
- **GAIK's repository is the source of the rejected dialect model.** It also documents a separate glossary-trained revision. GAIK reports 93% correct listed names and terms with prompting, versus 76% without prompting. Those are vendor Parliament results. [S3, S4]
- GAIK evaluated spontaneous SKN dialect interviews from held-out municipalities. Its main model scored 19.4% WER against Whisper's 40.4%. On separate LA-murre interviews, a blind model judge assigned 11.7 versus 24.4 meaning-error points per 100 words. Both corpora feature mainly older speakers. [S3, S4]
- No source reviewed demonstrates a pass on the owner's summary test. It requires over 67% true lines, at least 14 true lines, and zero changed names or dates. The owner's baseline WER was 101/363, or 27.8%.

## Model evidence

WER values are percentages. FLEURS tests read speech. “Vendor” includes checkpoint authors. Memory estimates assume one short chunk at a time. Weight sizes exclude activations and runtime overhead. Exact RTX 3060 and WSL peaks are **not verified**.

| Model | Release date | Params / VRAM fit | Finnish WER + dataset + source | Czech WER | Capitals/punctuation | Licence | Offline runtime | Card read fully | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| Aalto E-Branchformer, 36 layers [S1, S2] | Paper 2026-10-09. Exact weight date not verified | 317.4M. Own estimate 1.27 GB FP32 weights. Short chunks fit comfortably by estimate | Vendor LP **16.11**, KAVI broadcast 20.09, FLEURS 9.30 [S1, S2] | Not verified. Finnish fine-tune | Character CTC. Exact symbol inventory not verified. Plan for separate formatting | Apache-2.0 | Transformers, local custom E-Branchformer code | Yes | **test** |
| GAIK dialect Whisper, revision `glossary` [S3, S4] | Main revision dates to 2026-10-21. Glossary release day not verified | Large-v3 class, about 1.55B. Own estimate 3.1 GB FP16 weights. Use one 15–25 s chunk | Vendor Parliament names-and-terms set **11.6** prompted, 12.2 unprompted. Branch FLEURS not verified [S3] | Not verified | Cased, punctuated Finnish. Name-list prompt | Apache-2.0 on repository card [S4] | Transformers FP16, glossary revision and prompt | No, branch card not read. Main card and author repository read | **test** if previous run used another revision |
| Orukeet r3 by Oruk, built on Parakeet-TDT v3 [S5, S6] | Paper 2026-09-09 [S7]. Exact r3 upload day not verified | 627M. CPU INT8 available, zero GPU memory needed on CPU. Own estimate about 0.63 GB for INT8 parameters alone | GAIK SKN **48.5**, LA-murre **64.0** [S3]. Vendor FLEURS **9.35**, EuroSpeech Finnish **15.20** [S6] | Vendor FLEURS **8.97**, VoxPopuli **7.39** [S6] | Native casing and punctuation [S5] | CC BY-SA 4.0 weights | sherpa-onnx INT8. Vendor WER used NeMo, not the INT8 export | Yes | **maybe** for bilingual use |

## Checked, not candidates

- **GAIK main** already failed locally. Its positive SKN result belongs to a different speech setting. On GAIK's name-heavy webinar, plain large-v3 led the open models on meaning. [S3, S4]
- **Orukeet as a Finnish-first replacement** has direct counterevidence. On the same GAIK webinar it scored 26.4% WER versus Whisper's 14.7%. GAIK's two judges also assigned it more meaning errors. The vendor notes prior adaptation overlap in the broader domain benchmark. [S3, S6]
- **Canary-1B-v2**, already known, scored 45.6% on SKN and 65.6% on LA-murre in GAIK's evaluation. Its webinar judges credited 13 and 10 of 14 names or terms. [S3]
- **Moondream parakeet-ultra**, already known, reports vendor Czech FLEURS WER of 9.97%. Its meeting and podcast evidence concerns English. [S8]
- **Finnish-NLP XLS-R 1B with KenLM** has a Finnish decoder, but its card evaluates read speech. GAIK's webinar result used the version without KenLM. It cannot settle the KenLM question. [S3, S9]
- **Aalto 24-layer Conformer** scored vendor LP 16.46% and KAVI 19.86%. The 36-layer E-Branchformer gives the stronger LP trial in the same comparison. [S2]
- **Seamless, MMS, HuBERT, w2v-BERT 2.0 and speech-LLMs** yielded no additional checkpoint with verified colloquial Finnish WER, licence and hardware fit in this search. Coverage is incomplete.
- **Leaderboard coverage, checked 2026-12-10.** HF's November 2026 evaluation guide lists FLEURS, MCV and MLS for its multilingual track. A live Finnish ranking was not verified. GAIK's October 2026 tables provide an inspectable Finnish dialect comparison. [S3, S10]
- **ML-SUPERB 2.0** (Interspeech 2024) reports aggregated character error rates. **EuroEval** describes a language-model benchmark. A Finnish conversational WER ranking from either was not verified. [S11, S12]

## Ranked local trials

1. **GetmanY1/wav2vec2-large-ebranch-36l-fi-471k-finetuned — Transformers.** Its different encoder and LP training could recover a missed verb or name that changes a summary line. Compare it with the tested Aalto model using identical Name-list and punctuation processing, so formatting cannot explain a gain. [S1, S2]
2. **GAIK-project/whisper-large-v3-fi-dialects, revision glossary — Transformers FP16.** This separately trained revision accepts a Name-list during recognition, when it can still recover a misheard name. Include absent names in the prompt to test false insertions, and score meaning and dates separately. [S3, S4]

### Sentence boundaries on the existing Aalto captions

Use **Horizon-Labs/punctuation-restoration-small** as the first control, before either acoustic trial. It labels punctuation after existing words. Keep the successful Name-list casing and apply only punctuation labels. Its vendor Finnish punctuation F1 was **0.942** on cased FLORES text and **0.898** on lowercased text. FLORES is written text. On actual Whisper output from FLEURS read speech, the 20-language score was **0.754**. That speech test omitted Finnish and Czech. The model supports local Transformers inference. [S13]

**Horizon-Labs/multilingual-punctuation-truecase-small** offers a second option under Apache-2.0, with a 268 MB quantized ONNX file. Vendor Finnish FLORES scores were **0.932 casing F1** and **0.896 punctuation F1**. Czech scored **0.928** and **0.916** respectively. On actual recognizer output, pooled punctuation F1 was **0.751** across 20 languages. The model lowercases its input, so it can undo a correct name capital. Neither tagger can restore a missing word or a missing Czech accent. [S13, S14]

## Open questions

- Does punctuation alone stop the summarizer from joining statements from different speakers? A fixed-word comparison on tuning clips isolates that effect.
- Which GAIK revision did the owner test? Can the glossary revision distinguish spoken family names from plausible names absent from the audio?
- Do any gains survive overlapping child speech, outdoor noise and Finnish–Czech switches? Separate Finnish and Czech WER scores cannot answer this.
- Are 30-minute clips practical within 7 GB WSL RAM when decoded in chunks? Boundary losses, peak RAM and end-to-end accuracy on this machine are not verified.
- Access gaps: the GAIK glossary branch card and detailed experiment plan failed to load. The Aalto vocabulary page also failed. The HF Space exposed no usable Finnish result table. Raw Horizon card access failed, but the rendered card loaded. [S1, S3, S4, S10, S14]

## Sources

- [S1] [Aalto 36-layer E-Branchformer model card, architecture, scores and runtime](https://huggingface.co/GetmanY1/wav2vec2-large-ebranch-36l-fi-471k-finetuned)
- [S2] [Getman et al., Finnish speech SSL, October 2026, Tables III and IV](https://arxiv.org/html/2610.13102v1)
- [S3] [GAIK Finnish ASR experiments, glossary results, dialect and webinar tables](https://github.com/GAIK-project/finnish-asr)
- [S4] [GAIK main model card, revision descriptions, licence and limitations](https://huggingface.co/GAIK-project/whisper-large-v3-fi-dialects)
- [S5] [Orukeet model card, weights, licence and offline exports](https://huggingface.co/oruk/orukeet/raw/main/README.md)
- [S6] [Orukeet r3 paired results and overlap disclosure](https://huggingface.co/oruk/orukeet/raw/main/docs/current-checkpoint-benchmarks.md)
- [S7] [Orukeet paper and submission date](https://arxiv.org/abs/2609.10054)
- [S8] [Moondream parakeet-ultra vendor results](https://huggingface.co/moondream/parakeet-ultra/raw/main/README.md)
- [S9] [Finnish-NLP XLS-R with Finnish KenLM](https://huggingface.co/Finnish-NLP/wav2vec2-xlsr-1b-finnish-lm-v2)
- [S10] [HF Open ASR evaluation guide](https://github.com/huggingface/open_asr_leaderboard) and [leaderboard](https://huggingface.co/spaces/hf-audio/open_asr_leaderboard)
- [S11] [ML-SUPERB 2.0, metrics and aggregation](https://www.isca-archive.org/interspeech_2024/shi24g_interspeech.pdf)
- [S12] [EuroEval, benchmark scope](https://euroeval.com/)
- [S13] [Horizon Labs punctuation-only model, written and ASR evaluations](https://huggingface.co/Horizon-Labs/punctuation-restoration-small)
- [S14] [Horizon Labs joint punctuation and casing model, methods and language results](https://huggingface.co/Horizon-Labs/multilingual-punctuation-truecase-small)
