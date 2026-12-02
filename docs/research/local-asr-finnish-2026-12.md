# Local ASR for Finnish: update (RTX 3060 12 GB)

Date: 2026-12-02. Scope: local, offline, open-weight speech-to-text with a published Finnish WER that may fit 12 GB VRAM.
Baseline: Whisper large-v3, FLEURS fi 7.70 (NVIDIA, arXiv 2509.14128, Table 11) [S1].
Sources are primary only (model cards, official repos, papers). Read-only research. No audio sent. Nothing installed or downloaded.
"Not verified" means no primary source stated the claim. "Own estimate" means arithmetic, not a source.
Not re-researched (already rejected): Parakeet v3 (fi 13.21), Gemma 4 audio, Aalto, Finnish-NLP Whisper fine-tunes, Qwen3-ASR-1.7B, Omnilingual 3B, Finnish-ASR-Canary-v2.
Earlier notes: `asr-alternatives.md` (2026-11-04), `model-candidates-2026-12.md` (2026-12-01).

## Key findings

- Only one new model class has a Finnish number near the baseline and fits 12 GB: stock Canary-1B-v2 (fi 8.59 vs Whisper 7.70, same table) [S1]. It is not new, but it was never tested here.
- The best Finnish number found is Nemotron 3.5 Transcribe (6.27, vendor) [S3]. It does not fit. Its smallest GGUF decoder is 19.0 GiB, and the card names 24 GB GPUs as the minimum [S4].
- New since the last note: Moondream parakeet-ultra, a post-trained Parakeet v3. Vendor FLEURS fi 9.19 against 11.05 for stock v3, with the Open ASR Leaderboard pipeline [S9]. Those numbers use a different scorer than the 13.21 above. Do not compare them with 7.70.
- No new Canary version exists. canary-qwen-2.5b is English only [S5]. No other Finnish Canary fine-tune was found besides the one already rejected.
- Voxtral, Granite speech, Kyutai, Moonshine, GigaAM and SOV-Transcribe do not list Finnish. Qwen3-ASR-0.6B lists Finnish but scores fi 46.59.

## Summary table

FLEURS numbers come from different scorers. Compare only inside one source.

| Model | Finnish WER and source | VRAM (source) | Licence | Runtime | Capitals / punctuation | Verdict |
|---|---|---|---|---|---|---|
| Whisper large-v3 (baseline) | FLEURS 7.70, NVIDIA paper (vendor of other models) [S1] | faster-whisper large-v2 fp16 4525 MB on an 8 GB GPU [S12]; large-v3 not measured there | MIT | faster-whisper | yes (known behaviour; not re-checked) | baseline |
| Canary-1B-v2 (978M) | FLEURS 8.59, NVIDIA paper [S1]. Card has no fi row [S2] | No VRAM figure; "at least 6 GB RAM" to load [S2]. Own estimate: about 2 GB weights in BF16 | CC-BY-4.0 | NeMo main branch; onnx-asr lists Canary v2 [S11] | yes, automatic [S2] | test |
| parakeet-ultra (0.6B, Moondream post-train of Parakeet v3) | FLEURS 9.19 vs stock v3 11.05, vendor, Open ASR pipeline [S9] | Not stated. Own estimate: small (0.6B) | CC-BY-4.0 | Photon (`moondream` package) [S9] | "inherited from the original", no example [S9] | test, second |
| parakeet-redux (0.1B, 1.58-bit) | FLEURS 10.38 vs 11.05, vendor [S10] | 178 MB weights [S10] | CC-BY-4.0 | Photon; CPU and Apple silicon | inherited, no example | no, weaker than ultra |
| Nemotron 3.5 Transcribe 30B-A4B | FLEURS 6.27, vendor [S3] | GGUF IQ4_NL decoder 19.0 GiB + encoder 1.6 GiB; "24 GB or more" [S4] | OpenMDW-1.1 | NeMo-Speech.cpp, vLLM, NeMo | yes, by prompt [S3] | does not fit |
| Finnish-ASR-Canary-v2 (1B) | FLEURS 6.48 best (with KenLM), base 7.79; author's own eval [S6] | card: "NVIDIA GPU with >= 48 GB VRAM" [S6] | MIT | NeMo | yes (`pnc="yes"`) [S6] | already rejected |
| Qwen3-ASR-0.6B | FLEURS fi 46.59, vendor paper Table A.2(b) [S7] | not stated [S8] | Apache-2.0 | vLLM, transformers | not stated | no |
| Voxtral Mini 3B / Mini 4B Realtime | fi not listed [S13][S14] | about 9.5 GB / 16 GB or more [S13][S14] | Apache-2.0 | vLLM, transformers | not stated | no, no Finnish |
| Canary-Qwen-2.5B | English only [S5] | not stated | CC-BY-4.0 | NeMo | yes | no |
| Granite speech 4.0-1b / 5.0-2b | fi not listed [S15][S16] | not stated | Apache-2.0 | transformers, GGUF | yes | no |
| Kyutai STT, Moonshine | fi not listed [S17][S18] | n/a | n/a | n/a | n/a | no |
| Omnilingual (all sizes) | CER only; no WER (earlier note) | LLM-3B about 10 GiB [S19] | Apache-2.0 | fairseq2 | 3B: no capitals (project test) | already rejected |
| Fun-ASR-MLT-Nano-2512 (about 0.8B) | fi listed; no WER yet [S20] | not stated | Apache-2.0 | FunASR | not stated | Not verified, skip |
| Rumble-2-Flash (0.5B, Qwen3-ASR-0.6B fine-tune) | "45 languages", not listed; no fi row [S21] | not stated | Apache-2.0 | vLLM | controllable | no, base is weak in fi |
| VibeVoice-ASR (9B) | "50+ languages", fi not named; no WER text [S22] | not stated; own estimate: BF16 weights about 18 GB | MIT | see repo | not stated | does not fit |
| GigaAM-Multilingual-v2 (0.8B), SOV-Transcribe-1 (27B) | fi not listed [S23][S24] | n/a | MIT / Apache-2.0 | n/a | n/a | no |

## Per-model notes

### Canary-1B-v2 (NVIDIA)
- Finnish: listed among 25 languages [S2].
- Parameters: 978M (card architecture section); Safetensors lists 1.0B [S2].
- WER: FLEURS fi 8.59, Table 11 of arXiv 2509.14128. The paper authors are NVIDIA, so this is vendor-reported. The same paper puts Whisper large-v3 at 7.70 and Parakeet v3 at 13.21 [S1]. The card shows only an all-language FLEURS aggregate of 8.40 and per-language rows for bg, cs and da [S2]. No Common Voice WER on the card.
- The paper normalizer removes punctuation and lowercases. The WER does not measure capitals or punctuation quality [S1].
- Second view: the Finnish-ASR-Canary-v2 card reports base canary-1b-v2 at FLEURS 7.79 and Common Voice 17.95 [S6]. That is a third-party scorer, with different normalization. Common Voice fi 17.95 is a warning for casual speech. Not verified beyond that card.
- VRAM: the card gives only "at least 6 GB RAM for model to load" [S2]. No VRAM figure in any source read. It should fit 12 GB, but this is an own estimate from the 978M size.
- Runtime: NeMo main branch, because the release was not in NeMo 2.5 [S2]. The NeMo releases page lists v3.0.0 as latest; whether it includes Canary-1B-v2 is not stated [S25]. onnx-asr supports "Canary v1/v2"; its benchmark shows RTFx 21 on a T4 with CUDA [S11]. No WER there.
- Output: capitals and punctuation automatic [S2].
- Long audio: automatic dynamic chunking with 1 s overlap in `.transcribe()` [S2].
- Newer version: none. The card calls it current [S2]. HF search for new Canary repos (to 2026-11-29) found only GGUF, fp16, OpenVINO and ONNX conversions, and non-Finnish fine-tunes (Slovak, Nahuatl) [S26]. Conversion quality and Finnish WER of these: Not verified.

### Finnish-ASR-Canary-v2 (already rejected; one new fact)
- Finnish fine-tune of canary-1b-v2, MIT, tested by the author only. FLEURS 6.48 best (KenLM), base 7.79; Common Voice 4.58 vs 17.95; VoxPopuli best 5.73 vs 7.96 [S6].
- The card says it needs a GPU with at least 48 GB VRAM and was tested on a 96 GB card. It does not say why. The model has 1B parameters [S6]. Whether inference runs in 12 GB: Not verified. The author lists a Round 3 fix for number normalization, so the weights may still change.

### Nemotron 3.5 Transcribe 30B-A4B (NVIDIA, 2026-10-07)
- 34B total, about 4.3B active; offline; trained for up to one hour of audio [S3].
- FLEURS fi 6.27 (vendor, per earlier note [A5] in `model-candidates-2026-12.md`; the card page read now confirms the figure) [S3].
- Formats: BF16, FP8, NVFP4 (Blackwell) and GGUF. GGUF IQ4_NL decoder is 19.0 GiB and the F16 encoder is 1.6 GiB. The card says IQ4_NL is for NVIDIA GPUs with 24 GB or more, or the CPU [S4]. No CPU-offload instructions. The project has 7 GB RAM under WSL2, so a CPU run does not fit either (own estimate).
- Capitals and punctuation: yes, with the standard prompt [S3]. Licence OpenMDW-1.1.
- Verdict: does not fit 12 GB. Revisit only if the hardware changes.

### parakeet-ultra and parakeet-redux (Moondream, new)
- parakeet-ultra: post-trained Parakeet v3, same architecture and tokenizer, 0.6B, CC-BY-4.0 [S9].
- Finnish FLEURS: 9.19 vs 11.05 for stock v3. Moondream scored both with the Open ASR Leaderboard pipeline. The card is by the model developer, so it is vendor-reported [S9]. Stock v3 scores 13.21 in the NVIDIA paper, so the two scorers differ by 2.2 points on the same model. Ultra cannot be placed against Whisper 7.70 without a local re-run.
- Training data: not described [S9]. FLEURS leakage: Not verified.
- Runtime: Photon (`moondream` package). All numbers are for Photon on an NVIDIA GPU. The card does not say it runs in NeMo [S9]. Photon licence and offline use: Not verified.
- Long audio: an encoder head splits at pauses into segments of at most 30 s. TED-LIUM 3 test: 11 talks of 10 to 20 minutes, English only [S9].
- Punctuation and capitals: "inherited from the original", no example [S9]. Parakeet v3 outputs both (earlier note); Not re-verified.
- parakeet-redux: 1.58-bit, 178 MB, Finnish 10.38, for CPUs and Apple silicon [S10]. Not useful on a GPU.
- NVIDIA has no new multilingual Parakeet. Its repo list has only `parakeet-unified-en-0.6b` (English by name, not opened) and older models [S27].

### Whisper variants
- large-v3-turbo: 809M params (earlier note), MIT; the card shows no Finnish WER, only an aggregate [S28]. Finnish FLEURS for turbo: Not verified.
- No new open-weight OpenAI Whisper found. Search for "whisper-large-v4" found nothing [S29].
- Finnish fine-tunes (already rejected): many new conversions in 2026 (GGML, ONNX, CT2, MLX) of Finnish-NLP large-v3 [S30]. They add runtime options, not new WER evidence.

### Qwen3-ASR-0.6B
- Finnish listed; 0.9B on the card; Apache-2.0 [S8].
- Per-language FLEURS fi: 0.6B 46.59, 1.7B 25.23 (Table A.2(b), Qwen paper, vendor) [S7]. This confirms the earlier rejection of 1.7B.
- Qwen-Audio-3.0/3.1-ASR reports exist (arXiv 2609.07549, 2610.28711). The 3.1 abstract says 30 languages. No weights link and no sizes on the page [S31]. Not a candidate until weights exist.

### Voxtral (Mistral open weights)
- Voxtral-Mini-3B-2507: eight languages listed, no Finnish; about 9.5 GB GPU RAM; Apache-2.0; 30 minute transcription [S13].
- Voxtral-Mini-4B-Realtime-2602: FLEURS table of 13 languages, no Finnish; needs 16 GB or more; Apache-2.0 [S14].

### IBM Granite speech
- granite-4.0-1b-speech (2B listed): en, fr, de, es, pt, ja. No Finnish [S15].
- granite-speech-5.0-2b (2026-10-07): same languages. Q8_0 GGUF about 3.2 GB [S16].

### Kyutai, Moonshine
- Kyutai: stt-2.6b-en (English) and stt-1b-en_fr [S17].
- Moonshine STT: en, es, de, zh, ja, ko, vi, tl, uk, ar. No Finnish [S18].

### Omnilingual
- No new release found. All 13 repos date from 2025-11-27 [S32]. The only Finnish number is CER 1.2 for the 7B LLM model (earlier note). LLM-3B needs about 10 GiB (batch 1, 30 s, BF16, A100) [S19]. No WER. 3B has no capitals (project test).

### Others with no Finnish evidence
- Fun-ASR-MLT-Nano-2512: Finnish in its 31 languages, about 800M, Apache-2.0 on the card. The card says MLT-specific results are not published [S20].
- Rumble-2-Flash, 0.5B, fine-tuned from Qwen3-ASR-0.6B. Its table has no Finnish [S21].
- VibeVoice-ASR 9B (MIT): Finnish not named; no WER in text; 60 minutes in one pass [S22].
- GigaAM-Multilingual-v2: 21 languages, no Finnish [S23]. SOV-Transcribe-1: 27B, no Finnish [S24].

## Recommended top 2 to test

1. Canary-1B-v2 (stock, NeMo or onnx-asr). Published fi 8.59 is the closest to Whisper 7.70 that fits. It gives capitals and punctuation, and it chunks long audio itself. It is the only candidate with a clean same-table comparison. Risks: NeMo on WSL2, Common Voice fi 17.95 in a third-party eval [S6], and no confidence field in the card. Run it on the same clips with the same normalization.
2. parakeet-ultra (Moondream). It is the only new model that improves on Parakeet v3 for Finnish (11.05 to 9.19, same scorer). It is small (0.6B), so VRAM should not be a problem (own estimate). It is a cheap second check. Risks: vendor numbers, unknown training data, Photon runtime, and a likely gap to Whisper 7.70 (stock v3 is 13.21 in NVIDIA's scorer). Treat it as a long shot. If Photon is not acceptable offline, use stock Whisper large-v3 with `hotwords` instead.

Not recommended: Nemotron 3.5 Transcribe (best number, 6.27, but 24 GB or more).

## Open questions

- Real VRAM of Canary-1B-v2 under WSL2: Not verified in any source.
- Whisper large-v3 VRAM in faster-whisper: the README gives only large-v2 [S12].
- Which scorer gives Whisper vs Canary on colloquial Finnish: no source. Needs a local test.
- Finnish-ASR-Canary-v2 inference VRAM: not stated by the author.

## Sites that did not open

- `https://huggingface.co/NVIDIA-Nemotron-3.5-Transcribe-30B-A4B` returned 404 (wrong path; the correct repo is under `nvidia/`).
- `https://huggingface.co/api/models?author=UsefulSensors` returned an empty list. Moonshine was checked on GitHub instead.
- arXiv 2509.14128 Table 11 and the Nemotron card were truncated at 100000 characters on the first read. The Table 11 fi values were read on a second call at offset 100000. The Nemotron card past 100000 characters was not read.
- The Nemotron research page [S33] had no Finnish table. The Nemotron technical report was not opened.
- The Qwen-Audio-3.1 project page (`qwenaudio.github.io/qwen-audio-3.1-asr`) was not opened.
- Several cards (Granite, SOV, VibeVoice) show WER only as images. The fetch tool could not read them. Per-language numbers there: Not verified.

## Sources

- [S1] NVIDIA, arXiv 2509.14128, Table 11: https://arxiv.org/html/2509.14128
- [S2] Canary-1b-v2 card: https://huggingface.co/nvidia/canary-1b-v2
- [S3] Nemotron 3.5 Transcribe card: https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Transcribe-30B-A4B
- [S4] Nemotron GGUF card: https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Transcribe-30B-A4B-GGUF
- [S5] Canary-Qwen-2.5B card: https://huggingface.co/nvidia/canary-qwen-2.5b
- [S6] Finnish-ASR-Canary-v2 card: https://huggingface.co/RASMUS/Finnish-ASR-Canary-v2
- [S7] Qwen3-ASR technical report, Table A.2(b): https://arxiv.org/html/2601.21337
- [S8] Qwen3-ASR-0.6B card: https://huggingface.co/Qwen/Qwen3-ASR-0.6B
- [S9] parakeet-ultra card: https://huggingface.co/moondream/parakeet-ultra
- [S10] parakeet-redux card: https://huggingface.co/moondream/parakeet-redux
- [S11] onnx-asr README: https://github.com/istupakov/onnx-asr
- [S12] faster-whisper README: https://github.com/SYSTRAN/faster-whisper
- [S13] Voxtral-Mini-3B-2507: https://huggingface.co/mistralai/Voxtral-Mini-3B-2507
- [S14] Voxtral-Mini-4B-Realtime-2602: https://huggingface.co/mistralai/Voxtral-Mini-4B-Realtime-2602
- [S15] granite-4.0-1b-speech: https://huggingface.co/ibm-granite/granite-4.0-1b-speech
- [S16] granite-speech-5.0-2b: https://huggingface.co/ibm-granite/granite-speech-5.0-2b
- [S17] Kyutai STT: https://huggingface.co/kyutai/stt-2.6b-en
- [S18] Moonshine repo: https://github.com/moonshine-ai/moonshine
- [S19] omniASR-LLM-3B card: https://huggingface.co/facebook/omniASR-LLM-3B
- [S20] Fun-ASR-MLT-Nano-2512: https://huggingface.co/FunAudioLLM/Fun-ASR-MLT-Nano-2512
- [S21] Rumble-2-Flash: https://huggingface.co/Reson8/Rumble-2-Flash
- [S22] VibeVoice-ASR: https://huggingface.co/microsoft/VibeVoice-ASR
- [S23] GigaAM-Multilingual-v2: https://huggingface.co/ai-sage/GigaAM-Multilingual-v2
- [S24] SOV-Transcribe-1: https://huggingface.co/salesforce-sovereign-intelligence/SOV-Transcribe-1
- [S25] NeMo Speech releases: https://github.com/NVIDIA-NeMo/Speech/releases
- [S26] HF model search "canary" by date (2026-12-02): https://huggingface.co/api/models?search=canary&sort=createdAt&limit=40
- [S27] HF nvidia parakeet list: https://huggingface.co/api/models?author=nvidia&search=parakeet&limit=30
- [S28] Whisper large-v3-turbo card: https://huggingface.co/openai/whisper-large-v3-turbo
- [S29] Web search for "whisper-large-v4": no result (search only, no primary page).
- [S30] HF search "whisper finnish": https://huggingface.co/api/models?search=whisper+finnish&sort=createdAt&limit=30
- [S31] Qwen-Audio-3.1-ASR abstract: https://arxiv.org/abs/2610.28711
- [S32] HF omniASR list: https://huggingface.co/api/models?author=facebook&search=omniASR&limit=40
- [S33] Nemotron research page: https://research.nvidia.com/labs/nemotron/NVIDIA-Nemotron-3.5-Transcribe/
