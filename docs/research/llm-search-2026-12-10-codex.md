# Finnish Items model search — 10 December 2026

**Stage 1 · read-only, nothing sent to an inference service.** Scope: local text models for one RTX 3060 12 GB and private EU/EEA inference for a Finnish individual. Only public source pages and the two permitted background notes were consulted. No audio, machine captions, Name list, or Archive or State files were read. No trial, installation, account creation, or download of model files took place.

## Key findings

- **Try Poro 2 Long Instruct first.** It has Finnish instruction scores, measured Finnish retrieval, and a 5.8 GB Q5 file. Its Finnish retrieval score falls from 67.20 at 8k tokens to 45.34 at 128k (vendor). [S1–S3]
- **Ahma 2 is the strongest short-clip alternative.** Its developers actually measured Finnish extraction. Its English summary accuracy and Czech ability remain not verified. [S4]
- **OVHcloud has the most promising untested cloud model.** Gemma 4 26B A4B has independent Finnish results. Its synchronous API supports JSON Schema. The November contract now explicitly covers text retention. The applicable consumer contract for a Finnish resident remains not verified. [S6–S8, S15–S17]
- **Privatemode has no new chat model to trial.** Its public list matches the three models in the owner's December 1 baseline. Its Qwen endpoint creates embeddings. Its DeepSeek endpoint performs OCR. [S13]
- **Measure recalled Todos and false positives together.** The owner reports 10/15 explicit Todos, a target of 11/15, and 16 false positives among 32 additions. The 82% true-line baseline uses the Name list. None of the cited studies measures these outcomes on noisy Finnish machine captions. [Owner brief; S1, S4, S6–S8, S24]
- **Keep the current span and summary checks in the comparison.** A copied span can contain every printed name and number while its English summary reverses the action. An ASR substitution can also leave the intended name unknowable from text alone. These are limits of the task as specified. [Owner brief]

## Table A. Local models

File sizes are publisher figures (vendor), in decimal GB. Fit judgments are **own estimates** for text-only use at modest context. Windows, the runtime, buffers, and the attention cache share the GPU. Full offload and peak WSL memory on this machine are **not verified**.

| Model | Release | Size / quant / VRAM fit | Finnish evidence | Structured output | Licence | Runtime | Verdict |
|---|---|---|---|---|---|---|---|
| LumiOpen/Llama-Poro-2-8B-Long-Instruct | Aug 2026 | 8B, Q5_K_M 5.8 GB. Likely full GPU at 8k. | Finnish MTBench 6.18 and IFEval 63.4. Finnish OneRULER at 8k / 32k / 64k / 128k scored 67.20 / 46.63 / 55.29 / 45.34 (vendor). [S1–S3] | JSON Schema → GBNF | Llama 3.3 Community | llama.cpp | **test** |
| Finnish-NLP/Ahma-2-4B-Instruct | Nov 2025 | 4B, Q5_K_M about 2.9 GB. Ample weight headroom. | Finnish MTBench extraction reached 7.30 single-turn and 6.55 multi-turn (vendor). Its older 7B instruct model scored 3.00 and 2.65. [S4] | JSON Schema → GBNF | Card says Apache-2.0. Parent has Gemma terms. Downstream scope not verified. [S4] | llama.cpp | **test** |
| mistralai/Ministral-3-14B-Instruct-2512 | Dec 2025 | 13.9B, Ollama Q4_K_M 9.1 GB. Tightest GPU fit here. | EuroEval Finnish rank field 1.90, Czech 1.92. Finnish Qwen3-14B without thinking scored 1.98. The tested Gemma 3 12B family also scored 1.90. [S6, S9] | Ollama schema in `format` | Apache-2.0 | Ollama | **test** at short context |
| Qwen/Qwen3.5-9B | Mar 2026 update | Dense 9B class, Ollama Q4_K_M 6.6 GB model layer, 7.6 GB package. Likely full GPU at short context. | EuroEval Finnish 2.23 and Czech 2.12. Vendor LongBench v2 55.2 and AA-LCR 63.0 measure context use. Neither is a Finnish Items score. [S6, S10] | Ollama schema in `format` | Apache-2.0 | Ollama | **maybe** for mixed clips |
| google/gemma-4-E4B-it | 2026, evaluated by April | 4.5B effective, about 8B including embeddings. Ollama Q4_K_M package 9.5 GB. Text-only peak not verified. | EuroEval Finnish 2.07 and Czech 2.07. Independent FIN-bench-v2 run scored 0.706 without chain-of-thought and 0.749 with it. [S6–S7, S11] | Ollama schema in `format` | Apache-2.0 | Ollama | **maybe**; lower priority after the owner's 12B result |
| LumiOpen/Llama-Poro-2-8B-Instruct | 2025 | 8B, Q5_K_M 5.8 GB. Original context limit 8,192. | Finnish IFEval 66.54 and MTBench 6.75 (vendor), both higher than the Long variant. Czech support is limited. [S1–S2, S12] | JSON Schema → GBNF | Llama 3.3 Community | llama.cpp | **maybe** for short Finnish clips |

EuroEval figures above use its published `rank` column. Lower is better. The rows mix validation and other configurations. They do not measure the proposed quantizations. The independent FIN-bench-v2 aggregate excludes SQuAD FI. That study found answer length affected span F1 even for semantically similar answers. [S6–S7]

**Practical context budget.** Poro Long inherits 32 layers, eight key/value heads and 128 dimensions per head. At FP16, the key/value cache uses about 1 GiB per 8,192 tokens, or 16 GiB at 131,072 tokens (own estimate, one sequence). Its advertised maximum therefore exceeds this GPU before loading weights. Count input, Name list, prompt and reserved output together. The original Poro's entire window is 8,192 tokens. [S1–S3, S12]

**Schema support.** llama.cpp accepts `response_format.json_schema` on chat completions and converts a JSON Schema subset to grammar rules. Ollama accepts the schema object in `format`. Neither constraint tests whether an English sentence is true. Exact compatibility with the project's schema was not tested during this review. [S5]

## Table B. Cloud hosts

Prices are **vendor** prices per million standard input / output tokens. The model column lists relevant text models. “Not verified” means the evidence does not establish that condition for this use.

| Host | Models | EU/EEA processing (quote) | Training | Retention (quote) | Individuals allowed | Attestation | Price | Verdict |
|---|---|---|---|---|---|---|---|---|
| Privatemode | GLM-5.3, GLM-5.3-Flash, gpt-oss-120b [S13] | “processed exclusively within the EU” [S14] | No [S14] | DPA §7: “No personal data are stored beyond the processing period.” Request metadata has separate rules. [S14] | Yes, ToS §1.1 and DPA preamble [S14] | Local proxy verifies the coordinator. Only attested workers receive keys. [S14] | Flash and GPT-OSS €0.20 / €0.65. GLM €1.55 / €5.74. [S13] | **no new candidate** |
| OVHcloud AI Endpoints | Gemma 4 26B A4B, Qwen3.5-397B, Qwen3.8-27B, DeepSeek V4.1 Flash. Catalog lists structured output. [S8, S15] | “hosted and executed on Resources located in the European Union” [S16] | Contract excludes training and evaluation. [S16] | Appendix 10 §7, synchronous calls: “Inputs and Outputs: no storage.” Batch and speech endpoints have separate terms. [S16] | Irish general terms explicitly include consumers. Finnish contract version not verified. [S17] | Standard endpoint attestation not verified. OCCAM is a separate alpha service. [S18] | Gemma $0.10 / $0.41. Qwen 397B $0.71 / $4.25. Qwen 27B $0.47 / $3.19. DeepSeek $0.31 / $1.25. [S8, S15] | **maybe** for synchronous Gemma after contract check |
| Scaleway Generative APIs | Qwen3.5-397B, Qwen3.8-27B, DeepSeek V4.1 Flash, Mistral Medium 3.5, Gemma 4 26B [S19] | “hosting the models on its infrastructure in Europe”; policy names Paris, France. [S19] | No model training [S19] | Serverless errors can expose full requests. “Data is stored for up to two weeks”. Dedicated deployments exclude this exception. [S19] | Personal contract coverage not verified. DPA listed in contract directory. [S19] | Not verified | Qwen 397B €0.60 / €3.60. Gemma €0.25 / €0.50. Mistral Medium €1.50 / €7.50. Dedicated charges are hourly. [S19] | **no** for serverless |
| IONOS AI Model Hub | Qwen3.5 9B and 397B, Qwen3.8 27B, Llama 3.3 70B, Mistral Small 24B, gpt-oss-120b [S20] | “data centers in Germany” [S20] | No [S20] | Content “is never logged”; documentation excludes persistent storage. The entity-specific DPA is named in the policy. [S20] | Finnish private customer eligibility not verified | Plaintext in host and GPU memory. Remote attestation not verified. [S20] | Qwen 397B €0.60 / €3.60. Qwen 27B €0.40 / €2.70. Llama €0.65 / €0.65. [S20] | **maybe**, consumer terms and model-specific schema support not verified |
| Mistral La Plateforme | Mistral Large 4, Small 4, Ministral 3, GLM and DeepSeek models. Custom schema supported by API. [S21] | EU endpoint description also says “EU and EFTA countries”. Exclusive EU/EEA processing for this route not verified. [S21] | Separate opt-out. Commercial terms exclude Labs and Preview models from that opt-out. [S22] | Approved ZDR: “does not store or log inputs and outputs for supported API requests longer than required to generate the output.” [S22] | Consumer terms exist. Application of commercial DPA and approved ZDR to this consumer API use not verified. [S22] | Not verified | Large 4 $0.70 / $2.10 standard. Regional surcharge 10%, or $0.77 / $2.31 (own estimate). [S21] | **no** under default terms |
| NEAR AI Cloud | Attested open-weight catalog. Exact eligible EU model and schema support not verified. [S23] | EU/EEA processing clause not verified | Contract not verified | “No logs of prompts or responses” is a product claim. DPA and binding retention clause not verified. [S23] | Not verified | Intel/NVIDIA TEEs and signed responses (vendor). [S23] | EU price not verified | **no** verified EU route |

For OVHcloud, Appendix 10 §7 also permits some remote operations. It describes content-free API logs and excludes team access to client content. The provider keeps security metadata for one year and detailed billing metadata for two years. This matters when comparing OVHcloud with an attested service. The report does not authorize another remote host under the project's existing decision. [S16; owner-supplied repository instructions]

## Checked, not candidates

- **Privatemode GLM-5.3 and gpt-oss-120b, local qwen3:14b, Gemma 3 12B QAT and Gemma 4 12B.** The owner already tested these configurations. [Owner brief]
- **Qwen3.5-35B-A3B.** The owner observed swapping on this host. Active parameter count did not establish memory fit. [Owner brief]
- **Viking-7B and Poro 2 Math Reasoning.** Viking's card describes a pretrained model. AMD describes its 2026 Poro variant as a math preview. Solving Finnish math problems does not establish transcription of spoken numerals. [S2, S25]
- **GLM-4-9B-0414 and DeepSeek-R1-Distill-Qwen-7B.** Finnish extraction, Czech grounding and an advantage over the current chain are not verified for either checkpoint. [S26]
- **EuroLLM-9B-Instruct.** It supports Finnish and Czech. Its Finnish IFEval of 44.17 trails original Poro 2's 66.54 (vendor). EuroEval gives it 2.64. [S6, S12, S27]
- **Berget AI.** ToS §1.3 excludes personal consumer use. Tinfoil, RedPill/Phala and Nebius serverless remain outside this search by owner instruction. [S23; owner brief]

## Top picks

1. **`LumiOpen/Llama-Poro-2-8B-Long-Instruct` — llama.cpp, Q5_K_M.** Its Finnish retrieval and bilingual instruction training make it the first test for keeping a commitment tied to its speaker across a digression. [S1–S3]
2. **`Finnish-NLP/Ahma-2-4B-Instruct` — llama.cpp, Q5_K_M.** Its single-turn Finnish extraction result makes it worth testing for a missed explicit Todo surrounded by side remarks. [S4]
3. **`mistralai/Ministral-3-14B-Instruct-2512` — Ollama, Q4_K_M (`ministral-3:14b`).** Its Finnish and Czech scores justify a mixed-language test of whether a case ending changes the direction of an action. [S6, S9]

**Conditional cloud pick:** OVHcloud `gemma-4-26b-a4b`, synchronous chat with `response_format` set to `json_schema`. Its independent Finnish score of 0.826 supports a test of gist selection and false Todos. That result covers a different inference configuration. The Finnish customer agreement remains open, so this model stays outside the trial ranking. [S6–S8, S15–S17]

## Open questions

- Can any candidate exceed 82% true English lines and recall at least 11/15 explicit Todos without increasing false additions? Keep Whisper text, Name list, prompt, schema and guards fixed. Select on tuning clips before the single holdout run. [Owner brief and repository instructions]
- Does the model preserve negation, direction and colloquial number words separately? Can it leave a name ambiguous when a listed name also has an ordinary meaning? No candidate-specific Finnish ASR evidence was verified for these errors. Mu-SHROOM labels hallucinated spans in Finnish and Czech outputs using external references. It does not evaluate these Items. [S24]
- Does more context help at the length this GPU can run? Evaluate whether the quoted span supports the summary when earlier context mentions another person. Qwen3.5-9B research found transferable signals for answerability, but decision thresholds did not transfer reliably. That experiment used an adapter and probe. [S1, S10, S24]
- Which OVHcloud terms govern a Finnish private customer's actual order? The Irish agreement establishes consumer eligibility for that contract. The Finnish general terms and DPA URLs were **not read**. IONOS's German DPA and Scaleway's standalone DPA PDF were also **not read**. The report gives their available documentation below. [S17, S19–S20]

## Sources

Each entry links to primary material. Model-card measurements and provider prices are vendor figures. EuroEval and independent experimental results come from their authors. Project figures come from the owner's task brief.

- [S1] [LumiOpen — Long Instruct card and Finnish OneRULER results](https://huggingface.co/LumiOpen/Llama-Poro-2-8B-Long-Instruct) · [Long Base architecture](https://huggingface.co/LumiOpen/Llama-Poro-2-8B-Long-Base)
- [S2] [AMD — Poro 2 Long release, original window and math variant](https://www.amd.com/en/blogs/2026/extending-context-and-exploring-multilingual-reasoning-with-poro.html)
- [S3] [GGUF publisher — Poro 2 Long quantizations](https://huggingface.co/mradermacher/Llama-Poro-2-8B-Long-Instruct-GGUF)
- [S4] [Finnish-NLP — Ahma 2 training and extraction results](https://huggingface.co/Finnish-NLP/Ahma-2-4B-Instruct) · [release history](https://huggingface.co/Finnish-NLP/Ahma-2-4B-Instruct/commits/main) · [GGUF publisher](https://huggingface.co/mradermacher/Ahma-2-4B-Instruct-GGUF) · [Google parent card](https://huggingface.co/google/gemma-3-4b-pt)
- [S5] [llama.cpp — schema conversion and limits](https://raw.githubusercontent.com/ggml-org/llama.cpp/master/grammars/README.md) · [Ollama — structured outputs](https://docs.ollama.com/capabilities/structured-outputs)
- [S6] [EuroEval — Finnish rank data](https://raw.githubusercontent.com/EuroEval/leaderboards/main/leaderboards/finnish_all_simplified.csv) · [Czech rank data](https://raw.githubusercontent.com/EuroEval/leaderboards/main/leaderboards/czech_all_simplified.csv). The public site's generative CSV exports were **not read**. These are the project's own all-model tables.
- [S7] [Janne Tompuri — 2026 FIN-bench-v2 experiment, scoring and limitations](https://raw.githubusercontent.com/jtompuri/finbench-eval/main/README.md)
- [S8] [OVHcloud — exact Gemma model ID, release, format and price](https://www.ovhcloud.com/en/public-cloud/ai-endpoints/catalog/gemma-4-26b-a4b/)
- [S9] [Mistral — Ministral 3 14B Instruct](https://huggingface.co/mistralai/Ministral-3-14B-Instruct-2512) · [Ollama package](https://ollama.com/library/ministral-3:14b)
- [S10] [Qwen — exact 9B benchmark column](https://huggingface.co/Qwen/Qwen3.5-9B) · [release metadata](https://huggingface.co/api/models/Qwen/Qwen3.5-9B) · [Ollama package](https://ollama.com/library/qwen3.5:9b)
- [S11] [Google — Gemma 4 E4B](https://huggingface.co/google/gemma-4-E4B-it) · [Ollama package](https://ollama.com/library/gemma4:e4b)
- [S12] [LumiOpen — original Poro 2 8B and Finnish comparisons](https://huggingface.co/LumiOpen/Llama-Poro-2-8B-Instruct) · [GGUF publisher](https://huggingface.co/mradermacher/Llama-Poro-2-8B-Instruct-GGUF)
- [S13] [Privatemode — model inventory](https://docs.privatemode.ai/models/overview) · [token prices](https://www.privatemode.ai/pricing)
- [S14] [Edgeless Systems — Data Processing Agreement §§7, 9–10](https://www.privatemode.ai/dpa) · [Terms of Service §1.1](https://www.privatemode.ai/terms-of-service) · [trust and retention](https://docs.privatemode.ai/security/trust-and-compliance/) · [proxy attestation](https://docs.privatemode.ai/security/attestation/overview/)
- [S15] [OVHcloud — model catalog and prices](https://www.ovhcloud.com/en/public-cloud/ai-endpoints/catalog/) · [Qwen 397B formats](https://www.ovhcloud.com/en-gb/public-cloud/ai-endpoints/catalog/qwen-3-5-397b/)
- [S16] [OVHcloud — Public Cloud Specific Conditions, 18 November 2026, Appendix 10 §§1–2 and 7](https://storage.gra.cloud.ovh.net/v1/AUTH_325716a587c64897acbef9a4a4726e38/contracts/85e9214-Conditions_particulieres_OVH_Stack-ALL-27.0.pdf#page=55)
- [S17] [OVHcloud — general terms, Ireland, introductory clause](https://contract.eu.ovhapis.com/1.0/pdf/contrat_genServices-ie.pdf) · [Data Protection Agreement, Ireland](https://contract.eu.ovhapis.com/1.0/pdf/OVH_Data_Protection_Agreement-ie.pdf) · Finnish URLs **not read**: [general terms](https://contract.eu.ovhapis.com/1.0/pdf/contrat_genServices-fi.pdf), [DPA](https://contract.eu.ovhapis.com/1.0/pdf/OVH_Data_Protection_Agreement-fi.pdf)
- [S18] [OVHcloud Labs — OCCAM attestation scope](https://labs.ovhcloud.com/en/confidential-computing-occam/)
- [S19] [Scaleway — Generative APIs Privacy Policy §§2–5](https://raw.githubusercontent.com/scaleway/docs-content/main/pages/generative-apis/security/data-privacy.mdx) · [catalog and pricing](https://www.scaleway.com/en/pricing/model-as-a-service/) · [contract directory](https://www.scaleway.com/en/terms/) · [Data Processing Agreement PDF, **not read**](https://www-uploads.scaleway.com/DPA_EN_v17072024_0ca3d55b58.pdf)
- [S20] [IONOS — data handling, retention and jurisdiction-specific DPA directory](https://docs.ionos.com/cloud/ai/ai-model-hub/governance-and-compliance/data-handling.md) · [EUR price list](https://docs.ionos.com/cloud/support/general-information/price-list/ionos-cloud-eur-en.md) · [German Datenschutzpaket, **not read**](https://cloud.ionos.de/terms-gtc/terms-enterprise-cloud/enterprise-datenschutzpaket/)
- [S21] [Mistral — regional inference](https://docs.mistral.ai/inference/regional-inference) · [standard rates and regional surcharge](https://docs.mistral.ai/inference/pricing?currency=eur) · [custom structured output](https://docs.mistral.ai/inference/conversations/structured-output)
- [S22] [Mistral — ZDR coverage and approval](https://docs.mistral.ai/admin/monitor-comply/zero-data-retention) · [Data Processing Addendum §2](https://legal.mistral.ai/terms/data-processing-addendum) · [commercial terms, consumer distinction and training §4.2](https://legal.mistral.ai/terms/commercial-terms-of-service)
- [S23] [NEAR AI — confidential inference and no-log claim](https://near.ai/) · [Berget — Terms of Service §1](https://berget.ai/terms)
- [S24] [Mu-SHROOM — multilingual span annotation and evaluation](https://arxiv.org/html/2504.11975v1) · [WMT 2026 — cross-lingual answerability probing with Qwen3.5-9B](https://www2.statmt.org/wmt26/pdf/2026.wmt-1.129.pdf)
- [S25] [LumiOpen — Viking 7B model card](https://huggingface.co/LumiOpen/Viking-7B)
- [S26] [DeepSeek — R1 Distill Qwen 7B](https://huggingface.co/deepseek-ai/DeepSeek-R1-Distill-Qwen-7B) · [Z.ai — GLM-4-9B-0414](https://huggingface.co/zai-org/GLM-4-9B-0414)
- [S27] [EuroLLM team — 9B Instruct language coverage](https://huggingface.co/utter-project/EuroLLM-9B-Instruct)
