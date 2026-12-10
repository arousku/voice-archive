# Local ASR Model Search for Colloquial Finnish (2026-12-10)

- **Date:** 2026-12-10
- **Scope:** Read-only web research for open-weight, offline ASR models and Finnish punctuation/truecasing post-processors that fit an RTX 3060 (12 GB VRAM, ~7 GB WSL2 RAM) and may beat stock `faster-whisper` large-v3 on colloquial Finnish (*puhekieli*) and secondary Czech.
- **Status:** Read-only, nothing downloaded.

## Key findings

- **Aalto's 471k-hour Finnish SSL family remains the strongest published model on colloquial Finnish (*Lahjoita puhetta*), and its missing capitals/punctuation now have strong local fixes.** The Oct 2026 Aalto paper (`arXiv:2610.13102`) reports *Lahjoita puhetta* (LP) WER of 16.27% (Transformer, already tested on owner audio), 16.74% (E-Branchformer), and 17.13% (Conformer) at ~966M parameters [S1][S2].
- **Two strong local punctuation + truecasing models now cover Finnish ASR output.** `Horizon-Labs/multilingual-punctuation-truecase-base` (Nov 2026, Apache-2.0, 307M params, ONNX int8 641 MB) restores casing and punctuation for both Finnish and Czech [S3]. `samuli/mateli-punct` (30M params, CC BY-NC 4.0, ONNX int8 available) targets Finnish ASR output specifically without altering words [S4].
- **`qvac/TranscribePsy2-0.6B` (Dec 2026, Apache-2.0) is the main new non-Whisper multilingual ASR release covering both Finnish and Czech.** Fine-tuned from `nvidia/parakeet-tdt-0.6b-v3`, it reports vendor gains across all 25 Open ASR Leaderboard test sets and 21/24 Common Voice 25.0 languages, with verbatim and optional clean modes in NeMo [S5][S6].
- **`GAIK-project/finnish-asr` is the source repository for the already-rejected `GAIK-project/whisper-large-v3-fi-dialects`.** It trains LoRA adapters on `whisper-large-v3` with SKN dialect data to output standard written Finnish; vendor WER is 7.5% on FLEURS (read speech) and 11.9% on VoxPopuli, with no *Lahjoita puhetta* benchmark [S7][S8].
- **New evidence on already-found models (not re-listed as discoveries):** `nvidia/canary-1b-v2` reports Czech FLEURS (read speech) WER of 7.86% (vendor, CC-BY-4.0) [S9][S10]; `moondream/parakeet-ultra` reports Czech FLEURS (read speech) WER of 9.97% vs 10.85% for `parakeet-tdt-0.6b-v3` (vendor, CC-BY-4.0) [S11].
- **Multilingual speech leaderboards still lack colloquial Finnish benchmarks.** The Hugging Face Open ASR Leaderboard multilingual track (active 2025–2026) relies on read/parliamentary sets (FLEURS, Common Voice, MLS) [S12]; ML-SUPERB 2.0 (Interspeech 2025) reports CER/LID [S13]; EuroEval (2025–2026) evaluates Finnish text LLMs, not speech [S14].
- **Major 2025–2026 speech-LLMs and Asian/Western compact ASR suites skip Finnish or publish no Finnish WER.** `Phi-4-multimodal` pre-trains speech on 8 languages (no Finnish) [S15]; `FireRedASR`, `SenseVoiceSmall`, and `Dolphin` do not cover Finnish [S16][S17][S18]; `Qwen2.5-Omni`, `Qwen3-Omni`, `MiniCPM-o`, `Kimi-Audio`, and `Step-Audio` publish no Finnish WER [S19].
- **`RASMUS/Finnish-ASR-Canary-v2` (previously rejected on paper) indeed lists `>= 48 GB VRAM` on its card.** That requirement comes from its NeMo + 6-gram KenLM / NGPU-LM setup [S20]; see Open questions on whether its base 1B weights run greedy-only inside 12 GB VRAM.

## Candidate and evaluated models

*Note: WERs come from different papers and cards with different text normalizers. Do not compare WER numbers across rows.*

| Model | Release date | Params / VRAM fit (source or own estimate) | Finnish WER + dataset + source | Czech WER | Capitals / punctuation | Licence | Runtime | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `qvac/TranscribePsy2-0.6B` | Dec 2026 [S5] | 627M; ~2–3 GB fp16 (own estimate); GGUF int4–fp16 available [S5][S6] | Vendor: -17% rel. errors vs `parakeet-tdt-0.6b-v3` on Open ASR multilingual track; -20% avg on Common Voice 25 (read speech, 21/24 langs). Per-language `fi` WER not verified from card/arXiv summary [S5][S6] | Covered (`cs`); per-language WER not verified from summary [S5] | Verbatim default; optional clean mode (NeMo GPU) adds punctuation & casing; GGUF is verbatim only [S5] | Apache-2.0 [S5] | NeMo (GPU) or `qvac-fabric-speech.cpp` (GGUF) [S5][S6] | **test** |
| `Horizon-Labs/multilingual-punctuation-truecase-base` *(post-processor)* | Nov 2026 [S3] | 307M (`mmBERT-base`); ~1 GB fp16 or 641 MB ONNX int8 (card) [S3] | Post-processor (no ASR WER). Vendor on multilingual eval (Europarl/TED/FLORES): `fi` 0.953 / 0.917 (F1/casing metrics on card) [S3] | Vendor: `cs` 0.935 / 0.888 (F1/casing metrics on card) [S3] | Adds `. , ? : -` and `lower / Cap / UPPER` in one pass [S3] | Apache-2.0 [S3] | `transformers` or `onnxruntime` [S3] | **test** *(pair with Aalto CTC)* |
| `samuli/mateli-punct` *(post-processor)* | 2025–2026 (exact date not verified) | ~30M (ELECTRA); <0.5 GB (own estimate); int8 ONNX (`samuli/mateli-punct-onnx`) [S4] | Post-processor for Finnish ASR; published F1 not verified from card summary [S4] | None (Finnish only) [S4] | Adds `, . ? !` and casing; never changes words; supports word-timing pauses [S4] | CC BY-NC 4.0 (allows personal use) [S4] | `transformers` or `onnxruntime` [S4] | **test** *(pair with Aalto CTC)* |
| `1-800-BAD-CODE/xlm-roberta_punctuation_fullstop_truecase` *(post-processor)* | Pre-2025 (exact date not verified) | ~278M (`xlm-roberta-base`, own estimate); <2 GB VRAM/RAM (own estimate) | Post-processor (47 langs incl. `fi`); Finnish F1 not verified [S21] | Covered (`cs`); Czech F1 not verified [S21] | Restores punctuation, full stops, and truecasing [S21] | Apache-2.0 [S21] | `punctuators` (ONNX) [S21] | **maybe** |
| `GetmanY1/wav2vec2-xlarge-ebranch-48l-fi-471k-finetuned` | Oct 2026 [S1][S2] | ~966M (48L E-Branchformer); ~2–4 GB fp16 (own estimate) [S2] | Vendor/paper: 16.74% *Lahjoita puhetta* (colloquial); 7.63% Parliament '16; 4.45% Common Voice (read) [S2] | None (Finnish only) [S2] | Lowercase CTC only (needs post-processor) [S2] | Apache-2.0 [S22] | `transformers` (`trust_remote_code=True`) [S2] | **maybe** |
| `GetmanY1/wav2vec2-xlarge-conformer-48l-fi-471k-finetuned` | Oct 2026 [S1][S2] | ~966M (48L Conformer); ~2–4 GB fp16 (own estimate) [S2] | Vendor/paper: 17.13% *Lahjoita puhetta* (colloquial); 7.78% Parliament '16; 3.68% Common Voice (read) [S2] | None (Finnish only) [S2] | Lowercase CTC only (needs post-processor) [S2] | Apache-2.0 [S22] | `transformers` (`trust_remote_code=True`) [S2] | **no** *(trails already-tested Aalto Transformer on LP)* |
| `RASMUS/w2v-bert-2.0-finnish-v1` | 2025–2026 (exact date not verified) | ~600M (`w2v-bert-2.0`); ~1.5–3 GB fp16 (own estimate) [S23] | No WER published on model card [S23] | None (Finnish only) [S23] | Normalized/lowercase CTC expected (not verified on card) [S23] | MIT (base model; checkpoint licence not verified on card) [S23] | `transformers` [S23] | **maybe** |
| `samuli/mateli` | 2025–2026 (exact date not verified) | 59.6M; <1 GB (CPU/ONNX `samuli/mateli-onnx`) [S24] | Vendor: 15.02% Common Voice 17 (read); 18.47% FLEURS (read); 17.44% VoxPopuli; author notes higher error on spontaneous speech [S24] | None (Finnish only) [S24] | Lowercase words + timestamps only (paired with `mateli-punct`) [S24] | CC BY-NC 4.0 [S24] | PyTorch / `onnxruntime` [S24] | **no** |
| `espnet/owsm_v4_medium_1B` | 2025 (Interspeech 2025) [S25] | ~1B; ~3–5 GB fp16 (own estimate) [S25] | Supported (`fi`); per-language Finnish WER in paper appendix not retrieved via search [S25] | Supported (`cs`); per-language WER not retrieved [S25] | Whisper-style punctuated text [S25] | CC-BY-4.0 [S25] | ESPnet (`espnet2`) [S25] | **no** |
| `facebook/seamless-m4t-v2-large` | Late 2023 [S26] | 2.3B; ~5–6 GB fp16 (own estimate) [S26] | Community snapshot (FLEURS, read speech): ~28.3% [S27] | Community snapshot (FLEURS, read speech): ~11.7% [S27] | Punctuated & cased [S26] | CC BY-NC 4.0 [S26] | `transformers` / `seamless_communication` [S26] | **no** |
| `facebook/mms-1b-all` / `mms-1b-fl102` | 2023 [S28] | 1B + language adapters; ~3–4 GB fp16 (own estimate) [S28] | Per-language FLEURS appendix value not retrieved; lowercase CTC without LM [S28] | Supported (`ces` adapter); appendix value not retrieved [S28] | Lowercase CTC only [S28] | CC BY-NC 4.0 [S28] | `transformers` [S28] | **no** |

## Checked, not candidates

- `GAIK-project/finnish-asr`: Source repo for the already-tested and rejected `GAIK-project/whisper-large-v3-fi-dialects` (plus its `all-skn` variant); converts dialects to standard written Finnish [S7][S8].
- `microsoft/Phi-4-multimodal-instruct`: Speech pre-training covers only 8 languages (EN, ZH, DE, FR, IT, JA, ES, PT); Finnish is text-only [S15].
- `FireRedASR` / `FireRedASR2`: Supports Mandarin/Chinese dialects and English only; no Finnish [S16].
- `FunAudioLLM/SenseVoiceSmall`: Official open checkpoint supports only 5 languages (ZH, YUE, EN, JA, KO); no Finnish [S17].
- `Dolphin` (DataoceanAI / Tsinghua): Covers 40 Eastern/Middle-Eastern languages only; no Finnish [S18].
- `Qwen2.5-Omni` / `Qwen3-Omni` / `MiniCPM-o` / `Kimi-Audio` / `Step-Audio`: Evaluated on Chinese and English; no published Finnish WER [S19].
- `oliverguhr/fullstop-punctuation-multilang-large`: Supports only EN, DE, FR, IT; no Finnish [S21].
- `kredor/punctuate-all`: Restores punctuation for Finnish, but does not perform truecasing/capitalization [S21].
- `qvac/TranscribePsy2-250M-EU-sub`: Covers only the smaller Multilingual LibriSpeech subset; does not include all 25 EU languages like the 0.6B model [S5].

## Top picks

1. **Aalto `GetmanY1/wav2vec2-xlarge-48l-fi-471k-finetuned` + `Horizon-Labs/multilingual-punctuation-truecase-base`** (`transformers` + `onnxruntime` or `transformers`)
   The Aalto 48L Transformer already beat stock Whisper large-v3 on the owner's audio and posts 16.27% WER on colloquial *Lahjoita puhetta*, failing earlier only because it lacked capitals and punctuation [S2]. Adding `Horizon-Labs/multilingual-punctuation-truecase-base` (Apache-2.0, Nov 2026, 641 MB int8 ONNX) restores both punctuation and truecasing in one pass for Finnish (vendor 0.953 / 0.917) and Czech (vendor 0.935 / 0.888) [S3].

2. **`qvac/TranscribePsy2-0.6B`** (`NeMo` GPU runtime for clean mode; or `qvac/TranscribePsy2-0.6B-ggufs` via `qvac-fabric-speech.cpp` for verbatim)
   Released in Dec 2026 under Apache-2.0, this 627M-parameter fine-tune of `nvidia/parakeet-tdt-0.6b-v3` covers both Finnish and Czech and easily fits 12 GB VRAM [S5][S6]. Vendor numbers report 17% fewer errors on the Open ASR Leaderboard multilingual track and 20% fewer errors on average on Common Voice 25.0, and the NeMo checkpoint adds an optional clean mode for punctuation and capitalization [S5].

3. **Aalto `GetmanY1/wav2vec2-xlarge-48l-fi-471k-finetuned` + `samuli/mateli-punct`** (`transformers` + `samuli/mateli-punct-onnx` via `onnxruntime`)
   `samuli/mateli-punct` (30M ELECTRA, CC BY-NC 4.0) is trained specifically on Finnish ASR output, never alters recognized words, and can use word-timing pauses to place punctuation [S4]. Test it head-to-head against `Horizon-Labs/multilingual-punctuation-truecase-base` on Finnish clips; note it does not handle Czech [S4].

4. **`GetmanY1/wav2vec2-xlarge-ebranch-48l-fi-471k-finetuned`** (`transformers` with `trust_remote_code=True`, paired with pick #1 or #3)
   This Oct 2026 E-Branchformer sibling (Apache-2.0, ~966M params) posts 16.74% WER on *Lahjoita puhetta* and 7.63% on Finnish Parliament '16 [S2][S22]. Try it only if the Transformer + punctuation pipeline succeeds and you want to test whether E-Branchformer handles noisy multi-speaker family audio better.

5. **`RASMUS/w2v-bert-2.0-finnish-v1`** (`transformers`, likely paired with a punctuation/truecasing post-processor)
   This 600M-parameter Finnish fine-tune of Meta's `facebook/w2v-bert-2.0` fits 12 GB VRAM easily and uses a distinct self-supervised backbone [S23]. Rank it last because its model card publishes no WER or colloquial-speech evaluation, making it a speculative fallback [S23].

## Open questions

- **Per-language Finnish and Czech WER of `qvac/TranscribePsy2-0.6B`:** Search summaries did not expose the per-language table from `arXiv:2612.01891` or the HF card. Check the full paper/card table before investing in a NeMo setup; also remember that base `parakeet-tdt-0.6b-v3` sounded worse than Whisper large-v3 by ear on owner audio.
- **Does `RASMUS/Finnish-ASR-Canary-v2` run greedy-only inside 12 GB VRAM?** Its card states `>= 48 GB VRAM` for the full NeMo + 6-gram NGPU-LM pipeline [S20], yet its base `nvidia/canary-1b-v2` is 1B parameters (~2–4 GB fp16, own estimate). If greedy inference without NGPU-LM runs in 12 GB VRAM, its vendor Finnish WERs (4.46%–7.75% on read/parliament sets [S20]) would make it worth re-checking.
- **How do `Horizon-Labs/multilingual-punctuation-truecase-base` and `samuli/mateli-punct` handle Finnish-Czech code-switching and Czech family names?** Proper names with diacritics and mixed-language sentences are untested on both models.
- **Can KenLM shallow fusion (`pyctcdecode`) improve Aalto's `wav2vec2-xlarge-48l-fi-471k-finetuned` on colloquial Finnish and family names?** The checkpoint ships `fairseq/dict.ltr.txt` [S2], so a small domain-adapted KenLM or Name list rescoring could be tested if raw CTC errors remain on proper names.
- **Does `Horizon-Labs/multilingual-punctuation-truecase-base` fix the `va items` Summary line failure on Aalto's output?** The earlier failure on Aalto's Transcription may have stemmed from missing sentence boundaries and capitalization; verifying this on the owner's 9 corrected clips is the cheapest high-leverage experiment.

## Sources

- [S1] Getman et al., *From 2.1M Hours of Raw Broadcast Audio to Finnish Speech SSL: Confidence Filtering and Architectural Analysis at Scale* (Oct 2026): https://arxiv.org/abs/2610.13102
- [S2] GetmanY1 Hugging Face profile and `wav2vec2-xlarge-*-48l-fi-471k-finetuned` model cards: https://huggingface.co/GetmanY1 , https://huggingface.co/GetmanY1/wav2vec2-xlarge-48l-fi-471k-finetuned , https://huggingface.co/GetmanY1/wav2vec2-xlarge-ebranch-48l-fi-471k-finetuned , https://huggingface.co/GetmanY1/wav2vec2-xlarge-conformer-48l-fi-471k-finetuned
- [S3] Horizon Labs `multilingual-punctuation-truecase-base` model card (Nov 2026): https://huggingface.co/Horizon-Labs/multilingual-punctuation-truecase-base
- [S4] Samuli `mateli-punct` and `mateli-punct-onnx` model cards: https://huggingface.co/samuli/mateli-punct , https://huggingface.co/samuli/mateli-punct-onnx
- [S5] Tether AI Research (QVAC) `TranscribePsy2-0.6B` and GGUF model cards (Dec 2026): https://huggingface.co/qvac/TranscribePsy2-0.6B , https://huggingface.co/qvac/TranscribePsy2-0.6B-ggufs
- [S6] QVAC TranscribePsy2 paper (`arXiv:2612.01891`, Dec 2026): https://arxiv.org/abs/2612.01891
- [S7] GAIK-project `finnish-asr` GitHub repository: https://github.com/GAIK-project/finnish-asr
- [S8] GAIK-project `whisper-large-v3-fi-dialects` model card: https://huggingface.co/GAIK-project/whisper-large-v3-fi-dialects
- [S9] Sekoyan et al., *Canary-1B-v2 & Parakeet-TDT-0.6B-v3: Efficient and High-Performance Models for Multilingual ASR and AST*: https://arxiv.org/abs/2509.14128
- [S10] NVIDIA `canary-1b-v2` model card: https://huggingface.co/nvidia/canary-1b-v2
- [S11] Moondream `parakeet-ultra` model card: https://huggingface.co/moondream/parakeet-ultra
- [S12] Hugging Face Open ASR Leaderboard (Multilingual track): https://huggingface.co/spaces/hf-audio/open_asr_leaderboard , https://github.com/huggingface/open_asr_leaderboard
- [S13] Interspeech 2025 ML-SUPERB 2.0 Challenge: https://www.isca-archive.org/ (referenced via ML-SUPERB 2.0 arXiv/ISCA proceedings)
- [S14] EuroEval multilingual LLM benchmark: https://euroeval.com/
- [S15] Microsoft `Phi-4-multimodal-instruct` model card: https://huggingface.co/microsoft/Phi-4-multimodal-instruct
- [S16] FireRedTeam `FireRedASR`: https://github.com/FireRedTeam/FireRedASR
- [S17] FunAudioLLM `SenseVoice`: https://github.com/FunAudioLLM/SenseVoice
- [S18] DataoceanAI `Dolphin` ASR: https://github.com/DataoceanAI/Dolphin
- [S19] Qwen2.5-Omni / MiniCPM-o / Kimi-Audio / Step-Audio repositories (no Finnish WER published): https://huggingface.co/Qwen/Qwen2.5-Omni-7B
- [S20] RASMUS `Finnish-ASR-Canary-v2` model card: https://huggingface.co/RASMUS/Finnish-ASR-Canary-v2
- [S21] Multilingual punctuation/truecasing cards: https://huggingface.co/1-800-BAD-CODE/xlm-roberta_punctuation_fullstop_truecase , https://huggingface.co/kredor/punctuate-all , https://huggingface.co/oliverguhr/fullstop-punctuation-multilang-large
- [S22] GetmanY1 `wav2vec2-fi-471k` licence metadata (Apache-2.0): https://huggingface.co/GetmanY1
- [S23] RASMUS `w2v-bert-2.0-finnish-v1` and Meta `facebook/w2v-bert-2.0` model cards: https://huggingface.co/RASMUS/w2v-bert-2.0-finnish-v1 , https://huggingface.co/facebook/w2v-bert-2.0
- [S24] Samuli `mateli` and `mateli-onnx` model cards: https://huggingface.co/samuli/mateli , https://huggingface.co/samuli/mateli-onnx
- [S25] ESPnet `owsm_v4_medium_1B` model card (Interspeech 2025): https://huggingface.co/espnet/owsm_v4_medium_1B
- [S26] Meta `seamless-m4t-v2-large` model card: https://huggingface.co/facebook/seamless-m4t-v2-large
- [S27] Community FLEURS evaluation snapshot for `seamless-m4t-v2-large`: https://eval.cards/
- [S28] Meta `mms-1b-all` / `mms-1b-fl102` model cards: https://huggingface.co/facebook/mms-1b-all , https://huggingface.co/facebook/mms-1b-fl102
