# LLM search for Finnish speech Items (local and private EU cloud)

- **Date:** 2026-12-10
- **Scope:** Untested local LLMs (RTX 3060 12 GB VRAM, WSL2 7–13 GB RAM) and private EU/EEA cloud LLM hosts for extracting structured JSON Items (Memory, Todo, Memo), Gist, Span, and English Summary lines from Whisper large-v3 Finnish (and occasional Czech) Transcriptions with a Name list.
- **Safety:** Read-only, nothing sent. No accounts created, no API keys made, no models downloaded, no State root or Archive files read.
- **Source-reading note:** This environment has grounded web search (`search_web`) and no direct HTTP fetch tool. Claims dated 2026-11-19 and 2026-12-01 come from primary pages read in full in `docs/research/local-llm-task-lines.md` and `docs/research/private-cloud-llm-eu.md`. Claims dated 2026-12-10 come from grounded search summaries of primary pages; those full pages are **not read** and exact unverified numbers or legal clauses are marked accordingly.

## Key findings

- **Privatemode has no new chat models since 2026-12-01:** its LLM lineup remains `GLM-5.3`, `GLM-5.3-Flash`, and `gpt-oss-120b` (search summary; full page not read) [S1].
- **Scaleway Generative APIs is the strongest untested EU cloud host for a trial:** it runs in Paris with ZDR by default, no training, strict `json_schema` output, a 1M-token free tier, and serves `qwen3.5-397b-a17b`, `deepseek-v4.1-flash-1017`, and `mistral-medium-3.5-128b` [S2][S3][S4]. Its 2-week error-capture exception and whether its DPA covers a Personal account remain open checks [S2][S5].
- **No new EU-only attested confidential-computing host beats Privatemode yet:** Prem Enclave offers hardware-attested TEEs (AMD SEV-SNP / Intel TDX + NVIDIA) with `qwen38-27b` and `DeepSeek V4.1 Flash`, but runs on hardware across Switzerland, Europe, and the US; EU/Swiss-only pinning and individual DPA terms are not verified (search summary; full page not read) [S6].
- **Local models under 12 GB VRAM have two clear Finnish-backed candidates:** `LumiOpen/Llama-Poro-2-8B-Long-Instruct` (July 2026, 128K context, Finnish-only) and `utter-project/EuroLLM-9B-Instruct-2512` (Dec 2025, 32K context, Finnish + Czech) [S7][S8][S9]. Both fit Q4_K_M under 6.5 GB VRAM.
- **Two strong 2026 local models lack Finnish benchmark evidence:** `Qwen/Qwen3.5-9B` (Feb/Mar 2026, 262K context, Q4_K_M ~5.3 GB) and `mistralai/Ministral-3-14B-Instruct-2512` (late 2025/2026, 256K context, Q4_K_M ~8.5 GB) fit 12 GB VRAM, but without primary Finnish scores they stay `maybe` [S10][S11].
- **Faithfulness and negation remain weak spots across models:** Vectara HHEM (search summary; full page not read) shows large open models (`Qwen3-235B` ~2.5%, `DeepSeek-V4-Flash` ~4.2%, `Mistral Large` ~4.5%) beat small models on grounded summarisation, while 2025–2026 studies (`Thunder-NUBench`, `FinnGEC`) confirm that negation polarity and Finnish local-case endings drive meaning reversals [S12][S13][S14].
- **Long-context claims exceed effective context:** `NoLiMa` and `RULER` (search summary; full page not read) show sharp drops past 32K–64K tokens when literal keyword matching is absent, and reasoning traces can drift from source text (`FACTS Grounding`) [S12][S15]. For the future second-brain step, models with strong 32K–256K grounding matter more than 1M nominal windows.
- **No public benchmark measures colloquial spoken Finnish Todo recall or ASR-error name grounding:** live EuroEval Finnish/Czech leaderboards load dynamically and were not read in full [S16]. Only a labelled clip trial can verify gains on our failure modes.

## Table A: Local models (RTX 3060 12 GB VRAM, WSL2 7–13 GB RAM)

| Model | Release | Size / quant / VRAM fit | Finnish evidence + source | Structured output | Licence | Runtime | Verdict |
|---|---|---|---|---|---|---|---|
| `LumiOpen/Llama-Poro-2-8B-Instruct` | 2025-06 | 8.03B; Q4_K_M ~5 GB, Q5_K_M ~6 GB (own estimate); fits 12 GB easily | Vendor card (read in full): IFEval fi 66.54, MT-Bench fi 6.75, AlpacaEval 2 fi 28.89 (vs Llama 3.1 8B: 47.31 / 4.10 / 2.05) [S7]. Czech: poor/unknown. | llama.cpp GBNF / `json_schema`; Ollama `format` [S17][S18] | Llama 3.3 Community Licence [S7] | llama.cpp, Ollama | **test** |
| `LumiOpen/Llama-Poro-2-8B-Long-Instruct` | 2026-07 | 8.03B; Q4_K_M ~5 GB (own estimate); 128K context (LongRoPE); fits 12 GB easily (shorter ctx for KV) | Inherits Poro 2 8B Finnish SFT [S7][S8]; Long-Instruct card not read in full (search summary) [S8]. Czech: poor/unknown. | llama.cpp GBNF / `json_schema`; Ollama `format` [S17][S18] | Llama 3.3 Community Licence [S8] | llama.cpp, Ollama | **test** |
| `utter-project/EuroLLM-9B-Instruct-2512` | 2025-12 | 9.2B; Q4_K_M ~5.58 GB (~6.1 GB VRAM, search summary); 32K ctx; fits 12 GB easily | Trained and evaluated on all 24 EU languages incl. Finnish & Czech (MMMLU, FLORES-200, WMT24++, EuroEval in `arXiv:2506.04079` & `2602.05879`; exact fi/cs cells not read) [S9][S19]. | llama.cpp GBNF / `json_schema`; Ollama `format` [S17][S18] | Apache-2.0 [S9] | llama.cpp, Ollama | **test** |
| `Qwen/Qwen3.5-9B` | 2026-02 / 03 | 9.7B hybrid (Gated DeltaNet + attn); Q4_K_M ~5.2–5.3 GB (~7–9.4 GB VRAM at 16K ctx, search summary); 262K ctx; fits 12 GB | Vendor claims 201 languages incl. Finnish (search summary; full page not read) [S10]. No Finnish-specific benchmark score read. | llama.cpp GBNF / `json_schema`; Ollama `format` [S17][S18] | Apache-2.0 [S10] | llama.cpp, Ollama | **maybe** |
| `mistralai/Ministral-3-14B-Instruct-2512` | 2025-12 / 2026 | 14B (13.5B + 0.4B vision); Q4_K_M ~8.2–8.5 GB (search summary); 256K ctx; fits 12 GB at short ctx (tight on WSL2 RAM) | Vendor claims broad multilingual support incl. European languages (search summary; full page not read) [S11]. No Finnish-specific score read. | Native JSON/function calling + llama.cpp / Ollama `format` [S11][S17][S18] | Apache-2.0 [S11] | llama.cpp, Ollama | **maybe** |
| `Finnish-NLP/Ahma-2-4B-Instruct` | Late 2025 / 2026-01 | ~4B; Q4_K_M ~2.5–3 GB (own estimate); fits 12 GB easily | Finnish-specific instruction tuning to reduce anglicisms (search summary; full page not read) [S20]. No primary Finnish benchmark scores read; 4B is small for JSON extraction. | llama.cpp GBNF / `json_schema`; Ollama `format` [S17][S18] | Apache-2.0 [S20] | llama.cpp, Ollama | **maybe** |
| `LumiOpen/Viking-7B` / `Viking-13B` | 2024 | 7B / 13B; Q4_K_M fits 12 GB (own estimate) | Base models for Nordic languages incl. Finnish [S21]; older generation, no instruct tuning or 2026 update verified. | Base model (poor instruction/JSON fit) | Apache-2.0 [S21] | llama.cpp | **no** |

*Note on structured output:* All local models rely on runtime constrained decoding (`llama.cpp` GBNF / `json_schema` or Ollama `format`). Constrained decoding enforces JSON syntax, not factual faithfulness [S17][S18].

## Table B: Private EU/EEA cloud hosts

| Host | Models of interest | EU/EEA processing (verbatim) | Training | Retention (verbatim) | Individuals allowed | Attestation | Price (per 1M in / out) | Verdict |
|---|---|---|---|---|---|---|---|---|
| **Privatemode** (Edgeless, DE) | `GLM-5.3`, `GLM-5.3-Flash`, `gpt-oss-120b` (no new chat models since 2026-12-01; search summary) [S1] | "Prompts and responses are processed exclusively within the EU." (Scaleway FR, Lyceum DE) [S22][S23] | No ("aren't used for training") [S22] | "aren't stored after a request completes"; metadata up to 90 d [S22] | Yes ("including businesses and individuals"; DPA applies to "all users") [S23][S24] | Yes: AMD SEV-SNP / Intel TDX + NVIDIA GPU via local proxy [S22] | GLM-5.3 €1.55 / €5.74; Flash & gpt-oss €0.20 / €0.65 (5M free) [S1] | **current baseline** (no new model to test) |
| **Scaleway Generative APIs** (FR) | `qwen3.5-397b-a17b`, `deepseek-v4.1-flash-1017`, `mistral-medium-3.5-128b`, `qwen3.8-27b`, `qwen3-235b-a22b-instruct-2507`, `mistral-small-3.2-24b-instruct-2506`, `gemma-4-26b-a4b-it`, `llama-3.3-70b-instruct` [S3] | "All *Serverless models* are currently hosted in a secure data center located in Paris, France" [S4] | No ("not used for training, retraining, or improving the base models") [S2] | "By default we apply a Zero Data Retention Policy"; exception on misuse/errors: "Data is stored for up to two weeks" [S2] | "Personal" account type exists; DPA for Personal account **not verified** [S5] | No | qwen3.5-397b €0.60 / €3.60; mistral-small-3.2 €0.15 / €0.35; mistral-medium-3.5 €1.50 / €7.50 (snippet) (1M free) [S4] | **test** (verify Personal DPA first) |
| **IONOS AI Model Hub** (DE) | `Qwen3.5 397B A17B`, `Qwen3.8 27B`, `Llama 3.3 70B`, `gpt-oss-120b`, `Mistral Small 24B`, `Qwen3.5 9B` [S25] | Prompts and outputs "are processed there and nowhere else" (German DCs) [S26] | No ("not used to train, fine-tune or otherwise improve any model") [S26] | "The content of your prompts and of the outputs generated for you is never logged." [S26] | **Not verified** (no primary page allowing or excluding individuals read) [S26] | No | Qwen3.5-397B €0.60 / €3.60; Qwen3.8-27B €0.40 / €2.70; Llama 3.3 70B €0.65 / €0.65 [S25] | **test** (if individual sign-up works) |
| **OVHcloud AI Endpoints** (FR) | `Qwen3.5-397B-A17B`, `DeepSeek-V4.1-Flash-1017`, `Qwen3.8-27B`, `Meta-Llama-3_3-70B-Instruct`, `Mistral-Small-3.2-24B`, `gemma-4-26b-a4b`, `gpt-oss-120b` [S27] | "Our infrastructure, located in Gravelines, France, adheres to European data protection regulations." [S28] | No (marketing page only; not in contract read) [S28][S29] | "Data is not stored or shared during or after model use" (docs only; 2024 testing contract has no retention clause) [S28] | DPA part of agreement; individual Client **not verified** [S30] | No | Qwen3.5-397B $0.71 / $4.25; DeepSeek-V4.1-Flash $0.31 / $1.25; Qwen3.8-27B $0.47 / $3.19 [S27] | **maybe** (fallback; retention not in contract read) |
| **Mistral La Plateforme** (FR) | Mistral Small / Medium / Large / Ministral (search summary; exact 2026 API list not read) [S31] | Default endpoint is global; EU regional endpoint keeps inference in EU/EFTA (+10% surcharge; search summary, full page not read) [S31] | Commercial DPA: no; individual/free opt-out default **not verified** [S31][S32] | "thirty (30) rolling days to monitor abuse (unless zero data retention is activated)"; ZDR requires commercial approval [S32][S33] | Consumer vs Commercial terms split; individual API DPA **not verified** [S32][S34] | No | Standard list + 10% EU surcharge (exact per-model table not read) [S31] | **no** (30-day abuse log; Scaleway serves Mistral Medium 3.5 with ZDR default) |
| **Prem Enclave** (PREM SA, CH) | `qwen38-27b`, `DeepSeek V4.1 Flash`, custom open-weight models (search summary; full page not read) [S6] | Hardware in Switzerland, Europe, **and the United States**; EU/CH-only pinning **not verified** (search summary; full page not read) [S6] | No (client-encrypted TEE; search summary) [S6] | Zero retention in TEE (search summary; contract/DPA text **not read**) [S6] | Developer self-serve exists; individual DPA **not verified** [S6] | Yes: AMD SEV-SNP / Intel TDX + NVIDIA GPU, client KEK (`Reticle`) [S6] | qwen38-27b ~$0.30 / $2.40; DeepSeek-V4.1-Flash ~$0.35 / $1.40 (search summary) [S6] | **maybe** (needs verification of CH/EU-only routing & DPA) |

*Structured output on EU clouds:* Scaleway, OVHcloud, and IONOS all expose OpenAI-compatible `/v1/chat/completions` with `response_format: { "type": "json_schema", "strict": true }` (search summary; full pages not read) [S35]. Privatemode already supports `response_format` in our current setup.

## Checked, not candidates

- **Gemma 3 12B QAT, Gemma 4 12B, local `qwen3:14b`, Privatemode `glm-5.3` and `gpt-oss-120b`:** already tested and rejected or no better than `glm-5.3-flash`.
- **`Qwen3.5-35B-A3B` (local):** already tested; swaps on 7–13 GB WSL2 RAM.
- **`utter-project/EuroLLM-22B-Instruct-2512` (local):** Q4_K_M is ~13.6–13.7 GB (~14–18 GB VRAM needed), so it does not fit 12 GB VRAM [S36].
- **`gemma-4-26b-a4b-it` (local):** Q4_K_M is ~15.6–15.9 GB (~17–20 GB VRAM needed with KV cache), so it does not fit 12 GB VRAM [S37].
- **`Qwen3.8-27B` / `Qwen3.5-27B` and `Mistral Small 3.2 24B` (local):** 24B–27B dense models need ~15–17 GB at Q4_K_M (own estimate), exceeding 12 GB VRAM.
- **`Poro-34B`, `Llama-Poro-2-70B`, `Viking-33B`, `Llama-3.3-70B` (local):** far exceed 12 GB VRAM at any usable quant [S7][S21].
- **`Mistral Nemo 12B Instruct` (local):** older 2024 release; model card covers 8 languages with neither Finnish nor Czech [S7].
- **Tinfoil (US), Phala / RedPill (US/India), Nebius Token Factory serverless (Global):** ruled out for non-EU processing [S22].
- **Berget AI (SE):** terms explicitly exclude consumers and private persons for personal use [S38].
- **Azure / GCP / AWS Confidential VMs and CoCo/Kata self-hosting:** require managing dedicated cloud GPU VMs rather than a serverless token API, adding ops and fixed hourly cost [S39].

## Top picks (ranked)

Every top pick below has Finnish or European-including-Finnish benchmark evidence; `Qwen3.5-9B` and `Ministral-3-14B` remain `maybe` until Finnish scores are verified.

1. **`qwen3.5-397b-a17b` on Scaleway Generative APIs** (or `Qwen3.5 397B A17B` on IONOS AI Model Hub if individual sign-up works; Paris / Germany, `response_format` `json_schema`, €0.60 / €3.60 per 1M, 1M free tokens on Scaleway) [S2][S3][S4][S25][S40].
   Its 397B MoE capacity, 88.50% MMMLU (vendor, search summary), explicit Finnish/Uralic coverage, low Qwen-family hallucination (~2.5% on 235B HHEM, search summary), and 1M context directly target colloquial Finnish case-ending reversals, spelled-out number errors ("kakstoista"), and missed Todos while leaving headroom for future second-brain context [S12][S40].

2. **`deepseek-v4.1-flash-1017` on Scaleway Generative APIs** (same Scaleway account, Paris, ZDR default, `json_schema`; also on OVHcloud at $0.31 / $1.25) [S2][S3][S27][S41].
   Its ~1.57 EuroEval European Generative rank (includes Finnish tasks; search summary) and ~4.2% Vectara HHEM hallucination rate (95.8% consistency; search summary) make it the strongest candidate for cutting Todo false positives, side-remark promotion, and invented names at low cost [S12][S41].

3. **`mistral-medium-3.5-128b` on Scaleway Generative APIs** (same Scaleway account, Paris, ZDR default, ~€1.50 / €7.50 snippet; avoids Mistral's 30-day abuse log) [S2][S3][S4][S41].
   A 128B dense European-focused model scoring ~1.78–1.79 on EuroEval European Generative (includes Finnish tasks; search summary) is well suited to preserving colloquial Finnish negation/polarity and distinguishing real Todos from passing remarks [S41].

4. **`LumiOpen/Llama-Poro-2-8B-Long-Instruct` (or `Llama-Poro-2-8B-Instruct`) local via Ollama / llama.cpp** (Q4_K_M ~5 GB or Q5_K_M ~6 GB, fits RTX 3060 12 GB easily, GBNF / `format` JSON schema) [S7][S8][S17][S18].
   Continued pre-training on 165B Finnish/English tokens (IFEval fi 66.54, MT-Bench fi 6.75; vendor) directly attacks colloquial Finnish idioms, Finnish words mistaken for names ("sade" = rain), and Finnish spelled-out numbers ("kakstoista"), with 128K context for long clips—at the cost of poor Czech support [S7][S8].

5. **`utter-project/EuroLLM-9B-Instruct-2512` local via Ollama / llama.cpp** (Q4_K_M ~5.58 GB, fits RTX 3060 12 GB easily, 32K context, Apache-2.0, GBNF / `format` JSON schema) [S9][S17][S18][S36].
   Dedicated training across all 24 EU languages—including both Finnish and Czech—with strong Finnish/Czech–English parallel data (`EuroBlocks-SFT-2512`) makes it the best local candidate for accurate English Summary lines and number translations on mixed Finnish/Czech clips without hallucinating names [S9][S19].

## Open questions

1. **Scaleway Personal DPA:** Does Scaleway's downloadable console DPA cover a `Personal` account, and is the 2-week HTTP-500 error-capture window acceptable for family Transcription text? [S2][S5]
2. **IONOS individual eligibility:** Can a private individual open an IONOS AI Model Hub account? If yes, IONOS's "never logged" policy with zero sub-processors is cleaner than Scaleway's 2-week error-capture exception [S26].
3. **Prem Enclave routing and DPA:** Can Prem Enclave pin inference strictly to Swiss/EU enclaves (excluding US hardware), and does its DPA cover a private individual? [S6]
4. **Exact EuroEval Finnish and Czech ranks:** Live tables at `euroeval.com/leaderboards/` and the per-language appendices in `arXiv:2602.05879` (EuroLLM-22B/9B) were not read in full; checking exact Finnish/Czech sub-task scores (`turku_ner_fi`, `tydiqa_fi`, `xlsum_fi`) would sharpen the ranking [S16][S19].
5. **Reasoning mode vs grounding:** `FACTS Grounding` / `HalluHard` summaries note that reasoning chains can drift from source text [S12]; when testing `qwen3.5-397b-a17b` or `deepseek-v4.1-flash-1017`, compare `no-thinking` vs low reasoning on our labelled clips.
6. **Untested local `maybe` models:** If local `Llama-Poro-2-8B-Long-Instruct` and `EuroLLM-9B-Instruct-2512` fall short on JSON instruction-following or Todo recall, `Qwen/Qwen3.5-9B` and `mistralai/Ministral-3-14B-Instruct-2512` are worth a secondary local check despite lacking published Finnish scores [S10][S11].

## Sources

- [S1] Privatemode pricing & models overview (read 2026-12-01; re-checked via search summary 2026-12-10, full page not re-read): https://www.privatemode.ai/pricing and https://docs.privatemode.ai/models/overview
- [S2] Scaleway Generative APIs data privacy (read 2026-12-01 via GitHub source): https://github.com/scaleway/docs-content/blob/main/pages/generative-apis/security/data-privacy.mdx
- [S3] Scaleway supported models (read 2026-12-01 via GitHub source): https://github.com/scaleway/docs-content/blob/main/pages/generative-apis/model-capabilities/supported-models.mdx
- [S4] Scaleway FAQ & pricing (read 2026-12-01 via GitHub source; snippet for `mistral-medium-3.5-128b`): https://github.com/scaleway/docs-content/blob/main/pages/generative-apis/faq.mdx and https://www.scaleway.com/en/pricing/model-as-a-service/
- [S5] Scaleway account types & contracts (read 2026-12-01 via GitHub source): https://github.com/scaleway/docs-content/blob/main/pages/account/concepts/understanding-account.mdx and https://github.com/scaleway/docs-content/blob/main/pages/account/support/download-scaleway-contracts.mdx
- [S6] Prem AI / Prem Enclave docs, pricing & legal (search summary 2026-12-10; full pages not read): https://www.premai.io/ and https://prem.io/
- [S7] `LumiOpen/Llama-Poro-2-8B-Instruct` & `Mistral-Nemo-Instruct-2407` cards (read 2026-11-19 in `docs/research/local-llm-task-lines.md`): https://huggingface.co/LumiOpen/Llama-Poro-2-8B-Instruct and https://huggingface.co/mistralai/Mistral-Nemo-Instruct-2407
- [S8] `LumiOpen/Llama-Poro-2-8B-Long-Instruct` (search summary 2026-12-10; full page not read): https://huggingface.co/LumiOpen/Llama-Poro-2-8B-Long-Instruct
- [S9] `utter-project/EuroLLM-9B-Instruct-2512` & EuroLLM collection (search summary 2026-12-10; full page not read): https://huggingface.co/utter-project/EuroLLM-9B-Instruct-2512 and https://huggingface.co/collections/utter-project/eurollm-66b2bd5402f755e41c5d9c6d
- [S10] `Qwen/Qwen3.5-9B` (search summary 2026-12-10; full page not read): https://huggingface.co/Qwen/Qwen3.5-9B
- [S11] `mistralai/Ministral-3-14B-Instruct-2512` (search summary 2026-12-10; full page not read): https://huggingface.co/mistralai/Ministral-3-14B-Instruct-2512
- [S12] Vectara Hallucination Leaderboard (HHEM) & FACTS Grounding (search summary 2026-12-10; full pages not read): https://github.com/vectara/hallucination-leaderboard and https://deepmind.google/
- [S13] Thunder-NUBench negation benchmark & ICLR/ICML negation studies (search summary 2026-12-10; full papers not read): https://arxiv.org/ and https://openreview.net/
- [S14] FinnGEC (2026) & Finnish colloquial translation error studies (search summary 2026-12-10; full papers not read): https://aclanthology.org/ and https://www.helsinki.fi/
- [S15] RULER & NoLiMa long-context benchmarks (search summary 2026-12-10; full pages not read): https://github.com/adobe-research/NoLiMa
- [S16] EuroEval Leaderboards (Finnish & Czech; dynamic UI, full tables not read): https://euroeval.com/leaderboards/ and https://huggingface.co/spaces/EuroEval/euroeval_leaderboard
- [S17] llama.cpp grammars & JSON Schema docs (read 2026-11-19): https://github.com/ggml-org/llama.cpp/blob/master/grammars/README.md
- [S18] Ollama structured outputs docs (read 2026-11-19): https://docs.ollama.com/capabilities/structured-outputs
- [S19] EuroLLM-9B & EuroLLM-22B Technical Reports (search summary 2026-12-10; full PDFs not read): https://arxiv.org/abs/2506.04079 and https://arxiv.org/abs/2602.05879
- [S20] `Finnish-NLP/Ahma-2-4B-Instruct` (search summary 2026-12-10; full page not read): https://huggingface.co/Finnish-NLP/Ahma-2-4B-Instruct
- [S21] `LumiOpen/Viking-7B` & `LumiOpen/Poro-34B` (search summary 2026-12-10; Poro-34B read 2026-11-19): https://huggingface.co/LumiOpen/Viking-7B and https://huggingface.co/LumiOpen/Poro-34B
- [S22] Privatemode trust, compliance & attestation (read 2026-12-01): https://docs.privatemode.ai/security/trust-and-compliance/ and https://docs.privatemode.ai/security/attestation/overview/
- [S23] Privatemode DPA (read 2026-12-01): https://www.privatemode.ai/dpa
- [S24] Privatemode Terms of Service (read 2026-12-01): https://www.privatemode.ai/terms-of-service
- [S25] IONOS AI Model Hub models & EUR price list (read 2026-12-01): https://docs.ionos.com/cloud/ai/ai-model-hub/models/llms.md and https://docs.ionos.com/cloud/support/general-information/price-list/ionos-cloud-eur-en.md
- [S26] IONOS AI Model Hub data handling (read 2026-12-01): https://docs.ionos.com/cloud/ai/ai-model-hub/governance-and-compliance/data-handling.md
- [S27] OVHcloud AI Endpoints catalog (read 2026-12-01): https://www.ovhcloud.com/en/public-cloud/ai-endpoints/catalog/
- [S28] OVHcloud AI Endpoints docs & 2024 testing contract (read 2026-12-01): https://github.com/ovh/docs/blob/develop/pages/public_cloud/ai_machine_learning/endpoints_guide_02_capabilities/guide.en-gb.md and https://storage.gra.cloud.ovh.net/v1/AUTH_325716a587c64897acbef9a4a4726e38/contracts/48743bf-AI_Endpoints-ALL-1.1.pdf
- [S29] OVHcloud AI Endpoints product page (read 2026-12-01): https://www.ovhcloud.com/en/public-cloud/ai-endpoints/
- [S30] OVHcloud DPA (IE version, 17.10.2025; read 2026-12-01): https://contract.eu.ovhapis.com/1.0/pdf/OVH_Data_Protection_Agreement-ie.pdf
- [S31] Mistral API EU regional endpoint & pricing (search summary 2026-12-10; full page not read): https://docs.mistral.ai/
- [S32] Mistral Privacy Policy (read 2026-12-01): https://legal.mistral.ai/terms/privacy-policy
- [S33] Mistral Zero Data Retention docs (read 2026-12-01): https://docs.mistral.ai/admin/monitor-comply/zero-data-retention
- [S34] Mistral DPA (read 2026-12-01): https://legal.mistral.ai/terms/data-processing-addendum
- [S35] Scaleway, OVHcloud & IONOS structured outputs docs (search summary 2026-12-10; full pages not read): https://www.scaleway.com/en/docs/generative-apis/ and https://docs.ionos.com/cloud/ai/ai-model-hub
- [S36] `EuroLLM-9B-Instruct-2512` & `EuroLLM-22B-Instruct-2512` GGUF Q4_K_M sizes (search summary 2026-12-10; full pages not read): https://huggingface.co/utter-project/EuroLLM-22B-Instruct-2512
- [S37] `gemma-4-26b-a4b` GGUF Q4_K_M size & VRAM fit (search summary 2026-12-10; full pages not read): https://huggingface.co/google/gemma-4-26b-a4b-it
- [S38] Berget AI Terms, section 3 (read 2026-12-01): https://berget.ai/terms
- [S39] EU confidential computing VM infrastructure (search summary 2026-12-10; full pages not read): https://www.cncf.io/projects/confidential-containers/
- [S40] `Qwen3.5-397B-A17B` & `Qwen3-235B-A22B` multilingual / MMMLU / Uralic coverage (search summary 2026-12-10; Qwen3 technical report `arXiv:2505.09388` Table 36 read 2026-11-19): https://arxiv.org/abs/2505.09388 and https://qwen.ai/
- [S41] EuroEval European Generative ranks for `Mistral-Medium-3.5-128B` & `DeepSeek-V4.1-Flash` (search summary 2026-12-10; full pages not read): https://euroeval.com/leaderboards/ and https://github.com/EuroEval/EuroEval
