# Model candidates: Finnish ASR and LLM (update)

Date: 2026-12-01. Scope: what is new or was missed since `asr-alternatives.md` (2026-11-04) and `local-llm-task-lines.md` (2026-11-19).
Hardware: RTX 3060 12 GB VRAM, WSL2 with 7 GB RAM. Baseline: faster-whisper large-v3 + qwen3:14b (Ollama).
Sources are primary only (model cards, papers, official repos, the leaderboard's own data). Vendor numbers are vendor claims.
"Not verified" means no primary source was read for the claim. "Own estimate" means arithmetic, not a source.
No audio and no transcript text was used. No model was downloaded. Nothing was installed.
Cloud privacy terms are in `cloud-llm-and-asr-eu.md`. This file covers quality only.

## Key findings

- New since 2026-11-04: Aalto released Finnish wav2vec2 X-Large models (2026-11-24 on HF). The training data includes 471K hours of Finnish speech. Test WER on Lahjoita puhetta (colloquial Finnish) is 16.27 [A1][A2].
- The Lahjoita puhetta (LP) references keep colloquial forms as spoken ("pitsaa", not "pizzaa") [A4]. This is the closest public match to the 28% colloquial-reference WER. No source gives a Whisper large-v3 WER on LP.
- The new Aalto models are Finnish-only CTC models. The output is lowercase a-z plus åäö, with no punctuation and no digits [A3]. Name capitals are lost.
- faster-whisper has a `hotwords` parameter ("Hotwords/hint phrases to the model") [A7]. The earlier ASR doc does not mention it. It is a zero-cost test for family names. **Note (main session):** the project already tested `hotwords` in the names slice and closed it (HANDOFF, LOG R2, ADR 0004 amendment 2026-11-28). Pick 2 below is therefore not new.
- The strongest new open ASR model is NVIDIA Nemotron 3.5 Transcribe (2026-10-28). Vendor FLEURS fi WER is 6.27 [A5]. It has 34B total parameters and does not fit this hardware (own estimate).
- LLM: on EuroEval Finnish, Gemma 4 12B-it ranks above qwen3:14b (rank score 2.01 vs 2.19; lower is better) [L1][L2]. The per-task scores are mixed. qwen3:14b leads on reading comprehension. Gemma 4 leads on NER.
- No model at 12 GB clearly beats qwen3:14b on every Finnish task. Poro 2 and Viking do not beat it on the EuroEval tasks that have scores [L1].

## ASR candidates

FLEURS numbers come from different sources and normalisations. Do not compare them across rows.

| Model | Release | Size / fit 12 GB | Finnish evidence (WER %) | Licence | Run with | Names / vocabulary | Trial? |
|---|---|---|---|---|---|---|---|
| Whisper large-v3 (baseline) | 2023 | fits (in use) | FLEURS 7.70 (NVIDIA paper) [A6]. FLEURS 12.04, CV11 14.81 (Finnish-NLP card) [A9]. LP: no public number. | MIT | faster-whisper | `hotwords`, `initial_prompt` [A7] | yes, with hotwords |
| Aalto wav2vec2 X-Large Transformer 48L fi-471k (finetuned) | HF repo 2026-11-24; paper 2026-10-09 | 965.5M params; F32 about 4 GB (own estimate) | LP 16.27, Parliament'20 6.26, CV16.1 3.85, FLEURS 9.37, broadcast (KAVI) 19.54 [A1][A2] | Apache-2.0 [A3] | transformers `AutoModelForCTC`, no remote code [A3] | none built in. pyctcdecode has hotword boosting for CTC [A8] (not tested with this model) | yes |
| Aalto X-Large Conformer / E-Branchformer 48L fi-471k | same | about 965M | Conformer: LP 17.13, FLEURS 9.08. E-Branchformer: LP 16.74, FLEURS 9.13 [A1][A2] | Apache-2.0 | transformers, `trust_remote_code=True` [A2] | as above | only if the 48L Transformer looks good |
| Aalto wav2vec2-large fi-lp-cont-pt-1500h | Interspeech 2024 | 0.3B | LP test 18.04, dev 16.24 [A10] | Apache-2.0 | transformers | none | no, superseded |
| NVIDIA Nemotron 3.5 Transcribe 30B-A4B | 2026-10-28 | 34B total, 4.3B active. RTX 3060 not in GPU list. NVFP4 is for Blackwell [A5][A11] | FLEURS 6.27 (vendor, card) [A5] | OpenMDW-1.1 | vLLM + NeMo plugin, NeMo, transformers, GGML [A5] | prompt "Context terms: ..." [A5] | no, does not fit (own estimate) |
| NVIDIA Nemotron 3.5 ASR Streaming 0.6B | 2026-06-04 | 0.6B | FLEURS 18.34 to 21.61 by chunk size (vendor card) [A12] | OpenMDW-1.1 | NeMo, transformers | not mentioned | no, weak fi |
| Gemma 4 12B / E4B (audio input) | 2026 | 12B BF16 24 GB; Ollama tags have no audio input [A13][A14] | no per-language number. Aggregate FLEURS 0.069, without Chinese [A13] | Apache-2.0 | transformers only (audio) | prompt | no: 30 s audio limit, no fi number |

Checked, not candidates:
- BuzzASR/finnish (Whisper fine-tune, EMNLP 2026 Findings). FLEURS WER 24.11, CV25 28.68. Its CER table is worse than zero-shot Whisper and conflicts with its own text [A15].
- Cohere Transcribe (2026-03): 14 languages, no Finnish [A16]. Voxtral Transcribe 2 and Voxtral Realtime: Finnish is not listed [A17].
- Qwen3.5-Omni: the Qwen org on HF has no Qwen3.5-Omni repo. Only Qwen3-Omni-30B-A3B (2025) exists [A18]. Qwen3-ASR was in the earlier doc.
- No new Whisper from OpenAI with open weights was found. Not verified beyond a search.
- Canary-1B-v2, Parakeet v3 and Omnilingual are in `asr-alternatives.md`. Nothing new with a Finnish number was found for them.

## LLM candidates (EuroEval Finnish, generative leaderboard)

EuroEval rank score: mean rank over the tasks; lower is better [L2]. Few-shot by default; cloud rows are zero-shot [L2].
Task columns show the first of the two metrics that EuroEval prints per task. The metric names were not read. Not verified.
Data read from the leaderboard's own CSV on 2026-12-01 [L1]. 431 model rows in the full table.

| Model | Release | Size / Ollama file | Rank score | NER | Reading comp. | Summ. | Licence | Trial? |
|---|---|---|---|---|---|---|---|---|
| qwen3:14b, no-thinking (baseline) | 2025-04-28 [L1] | 14.8B; `qwen3:14b` 9.3 GB [L7] | 2.19 | 57.58 | 71.40 | 30.44 | Apache-2.0 | baseline |
| Gemma 4 12B-it | HF repo 2026-05-23; EuroEval 2026-06-03 | 11.96B; `gemma4:12b-it-qat` 7.2 GB, `gemma4:12b` 8.0 GB [L5] | 2.01 | 69.18 | 60.74 | 31.76 | Apache-2.0 [L4] | yes |
| Gemma 3 12B-it | 2025-03-12 | 12.2B | 2.12 | 60.27 | 63.18 | 32.09 | Gemma terms | no, Gemma 4 replaces it |
| Ministral 3 14B Instruct 2512 | 2025-12-02 [L1] | 13.9B; `ministral-3:14b` 9.1 GB [L8] | 2.20 | 50.57 | 65.62 | 29.96 | Apache-2.0 [L6] | no, ties baseline |
| Qwen3.5-9B (reasoning type in EuroEval) | 2026-02-27 [L1] | 9.65B [L3] | 2.28 | 50.02 | 43.78 | 26.71 | Apache-2.0 [L3] | no |
| EuroLLM-9B-Instruct-2512 | HF repo 2026-01-26 | 9.15B | 2.64 | - | - | - | not read | no |
| Llama Poro 2 8B Instruct | 2025-05-27 | 8.03B | no score (4 tasks only) | 48.34 | 60.79 | - | Llama 3.3 | no |
| Llama Poro 2 8B Long Instruct | HF repo 2026-06-24 | 8B | not on EuroEval | MT-Bench fi 6.18, IFEval fi 63.4 (card) [L9] | | | Llama 3.3 [L9] | no |
| Ahma-2-4B-Instruct (Finnish-NLP, Gemma 3 4B base) | 2025-11-24 | 4B | no score; NER 29.39, RC 25.23 | MT-Bench fi 7.26 single-turn (own card) [L10] | | | Apache-2.0 | no |
| Viking 7B / 13B / 33B | 2024-02 | - | no score; NER 32 to 35 | | | | not read | no, old |

Poro 2 8B Instruct (earlier card): MT-Bench fi 6.75, IFEval fi 66.54 [L11]. Poro 2 Long scores lower on both [L9].
Better rank scores exist, but those models do not fit 12 GB VRAM with 7 GB RAM (own estimate):
Gemma 4 26B-A4B-it 1.86 (Ollama QAT 16 GB [L5]), Qwen3.6-27B-FP8 1.58, Qwen3.5-35B-A3B-FP8 1.78, Gemma 4 31B-it 1.54 [L1].

Reading the table:
- Gemma 4 12B leads qwen3:14b on NER (69.18 vs 57.58). Names are a known error source here.
- qwen3:14b leads on reading comprehension (71.40 vs 60.74). This is the closest task to "understand the text".
- Summarisation is close (31.76 vs 30.44).
- EuroEval uses standard written Finnish. No benchmark found tests colloquial Finnish or Finnish-to-English summary lines.

Strongest cloud models on the same leaderboard (quality only; zero-shot, so not like-for-like with the few-shot open rows) [L1]:
gpt-6.2-astra 1.22 (rank 1); gemini-3.7-flash 1.29; gpt-6 / gpt-6.1 / gpt-6.2 variants 1.27 to 1.37; deepseek-flash 1.57; claude-sonnet-4-5 (thinking) 1.64; claude-sonnet-4-6 1.81.
GLM-5.3-Flash (open weights, 321B) scores 1.31. Gemini Pro and Claude Opus rows were not found. For data terms, see `cloud-llm-and-asr-eu.md`. A cloud trial sends transcript text off the device. The owner decides that.

## Worth a trial

Use the same 9 clips. Score the end result (summary lines true or false), not only WER.
Colloquial-verbatim ASR output can lower WER but still confuse the LLM.

ASR:
1. Aalto wav2vec2 X-Large Transformer 48L fi-471k. Test: run it on the Finnish parts of the 9 clips. Score WER with the same lowercase, no-punctuation normalisation for Whisper and Aalto. Then feed both texts to qwen3:14b and compare true summary lines (baseline 16 of 21).
   Limits: Finnish only, so keep Whisper for Czech parts (route on Whisper language ID). No capitals, no punctuation, no digits [A3]. No timestamps or confidence on the card. Not verified.
2. Whisper large-v3 with `hotwords`. Test: pass an owner-written list of family names and frequent slang words to `hotwords`. Re-run the 9 clips. Count name errors and WER against the current run. Check that no listed name appears where nobody said it.
   Limits: no source measures the effect of `hotwords` on Finnish. Not verified.

LLM:
1. Gemma 4 12B-it QAT (`gemma4:12b-it-qat`, 7.2 GB). Test: run the existing summary-line prompt on the existing Whisper text of the 9 clips, temperature 0. Score lines with the same true/false rule. Count errors from mistranslated colloquial Finnish separately.
   Limits: the evidence is mixed (better NER, worse reading comprehension than qwen3:14b).

No second LLM pick. The other models that fit either tie qwen3:14b or score lower.

## Uncertainties

1. No colloquial head-to-head exists. No source gives Whisper large-v3 WER on LP. The Aalto LP numbers (16.27) and the project's 28% use different references and normalisation. Only a local test can compare them.
2. No benchmark covers colloquial Finnish to English. EuroEval uses standard Finnish, and its per-task results for Gemma 4 12B vs qwen3:14b go in opposite directions.
3. FLEURS numbers come from different vendors and normalisations (Nemotron 6.27 vendor, Whisper 7.70 NVIDIA paper, Aalto 9.37). They do not rank the models.
4. Real VRAM and RAM use under WSL2 with 7 GB RAM was not measured for any new candidate. File sizes are from Ollama and HF only.
5. "Release" dates mix HF repo creation dates and leaderboard dates. They can differ by weeks (Gemma 4 12B: 05-23 vs 06-03).
6. The meaning of "(val)" in EuroEval model names was not read. Not verified. EuroEval metric names per task: not verified.
7. The Aalto paper does not say whether an LM was used for the Table III WERs, or which WER normalisation it used [A2].
8. Gemma 4 12B in Ollama: text and image only. Audio input via Ollama is not available [A14].

## Sources

ASR
- [A1] Aalto, Transformer 48L card (Table III): https://huggingface.co/GetmanY1/wav2vec2-xlarge-48l-fi-471k-finetuned
- [A2] Paper arXiv 2610.13102 (2026-10-09) and Conformer card: https://arxiv.org/html/2610.13102 , https://huggingface.co/GetmanY1/wav2vec2-xlarge-conformer-48l-fi-471k-finetuned
- [A3] vocab.json and README of [A1]: https://huggingface.co/GetmanY1/wav2vec2-xlarge-48l-fi-471k-finetuned/raw/main/vocab.json
- [A4] Moisio et al. 2022, Lahjoita puhetta corpus, transcription rules: https://pmc.ncbi.nlm.nih.gov/articles/PMC9362968
- [A5] Nemotron 3.5 Transcribe card: https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Transcribe-30B-A4B
- [A6] NVIDIA, arXiv 2509.14128, Table 11: https://arxiv.org/html/2509.14128
- [A7] faster-whisper `transcribe.py` docstring (`hotwords`, `initial_prompt`): https://github.com/SYSTRAN/faster-whisper/blob/master/faster_whisper/transcribe.py
- [A8] pyctcdecode README (hotword boosting): https://github.com/kensho-technologies/pyctcdecode
- [A9] Finnish-NLP whisper-large-finnish-v3 card: https://huggingface.co/Finnish-NLP/whisper-large-finnish-v3
- [A10] Aalto colloquial 1500h card: https://huggingface.co/GetmanY1/wav2vec2-large-fi-lp-cont-pt-1500h
- [A11] Nemotron 3.5 Transcribe research page: https://research.nvidia.com/labs/nemotron/NVIDIA-Nemotron-3.5-Transcribe/
- [A12] Nemotron 3.5 ASR Streaming card: https://huggingface.co/nvidia/nemotron-3.5-asr-streaming-0.6b
- [A13] Gemma 4 model card: https://gemma.ai/models/gemma-4/model-card/ and https://huggingface.co/google/gemma-4-12B-it
- [A14] Ollama gemma4 tags (input "Text, Image"): https://ollama.com/library/gemma4/tags
- [A15] BuzzASR Finnish card: https://huggingface.co/BuzzASR/finnish
- [A16] Cohere Transcribe card: https://huggingface.co/CohereLabs/cohere-transcribe-03-2026
- [A17] Voxtral Transcribe 2 announcement: https://mistral.ai/news/voxtral-transcribe-2
- [A18] Qwen org model list (HF API, read 2026-12-01): https://huggingface.co/api/models?author=Qwen&search=Omni

LLM
- [L1] EuroEval Finnish leaderboard, generative (data read 2026-12-01): https://euroeval.com/leaderboards/finnish
- [L2] EuroEval leaderboard README (rank score, few-shot default): https://euroeval.com/leaderboards
- [L3] Qwen3.5-9B card: https://huggingface.co/Qwen/Qwen3.5-9B
- [L4] Gemma 4 12B-it card: https://huggingface.co/google/gemma-4-12B-it
- [L5] Ollama gemma4 tags: https://ollama.com/library/gemma4/tags
- [L6] Ministral 3 14B Instruct card: https://huggingface.co/mistralai/Ministral-3-14B-Instruct-2512
- [L7] Ollama qwen3 tags: https://ollama.com/library/qwen3/tags
- [L8] Ollama ministral-3 tags: https://ollama.com/library/ministral-3/tags
- [L9] Poro 2 8B Long Instruct card: https://huggingface.co/LumiOpen/Llama-Poro-2-8B-Long-Instruct
- [L10] Ahma-2-4B-Instruct card: https://huggingface.co/Finnish-NLP/Ahma-2-4B-Instruct
- [L11] Poro 2 8B Instruct card: https://huggingface.co/LumiOpen/Llama-Poro-2-8B-Instruct
