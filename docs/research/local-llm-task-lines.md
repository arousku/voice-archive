# Local LLM for passive-voice task lines (fi, cs)

Date: 2026-11-19. Sources are web only. No model was downloaded. No code was run. No personal data was read.
"Not verified" means no primary source was read for the claim. Vendor model cards are primary for what the vendor claims, not for quality.

## Question

Can a local model on one RTX 3060 12 GB (WSL2) turn a 1-3 sentence Finnish, Czech or mixed span into one short passive to-do line in the same language, without adding facts? Can it also tell a task (explicit commitment or request) from a thought (vague idea)?

## Short answer

- No source proves that any 8-14B model does this well in fi or cs. No published benchmark tests this exact task.
- Gemma 3 12B QAT Q4_0 (8.07 GB file) fits 12 GB. Its card claims 140+ languages but names neither fi nor cs.
- Qwen3-14B has family-level evidence only (Belebele: Uralic about 88-91, Indo-European about 87-89). Its Q4 build probably fits, but no source read gives a size.
- Constrained decoding (llama.cpp GBNF, vLLM, Ollama) fixes the output format. It does not stop invented facts.
- Published work supports an entity check against the source, but no source found tests it on fi or cs.
- Most realistic: a hybrid. The model classifies (constrained choice) and picks the span. A deterministic guard rejects any number, date or name not in the span. Test it with a labelled 20-clip run.

## Candidate models

Fit values come from file sizes on the cards. KV cache and runtime overhead are not on the cards. Fit for 12 GB is an estimate unless stated.

| Model | Size / quant / VRAM | Licence | fi / cs evidence (benchmark, score) |
|---|---|---|---|
| Gemma 3 12B it, QAT Q4_0 GGUF | 12B; Q4_0; file 8.07 GB; no VRAM figure on card ([QAT card](https://huggingface.co/google/gemma-3-12b-it-qat-q4_0-gguf)) | Gemma terms ([card](https://huggingface.co/google/gemma-3-12b-it), [terms](https://ai.google.dev/gemma/terms)) | None per language. Card says "over 140 languages" and does not name fi or cs ([card](https://huggingface.co/google/gemma-3-12b-it)). Aggregate multilingual scores, PT 12B: Global-MMLU-Lite 69.4, WMT24++ ChrF 53.9, FloRes 46.0 (same card). Only the 27B model appears in a Finnish benchmark: FIN-bench-v2 SQuAD FI F1 0.29 zero-shot, about 0.59 one-shot; TruthfulQA FI ROUGE-1 Max 20.3 ([arXiv 2512.13330](https://arxiv.org/html/2512.13330)). Not 12B. |
| Qwen3-14B (Q4 GGUF) | 14.8B total; Q4 size not read; Q4 may be near 9 GB (own estimate) | Apache-2.0 ([card](https://huggingface.co/Qwen/Qwen3-14B)) | Card says "100+ languages", names neither ([card](https://huggingface.co/Qwen/Qwen3-14B)). Report gives Belebele family averages, not per language. Qwen3-14B non-thinking: Indo-European (contains cs) 87.4, Uralic (contains fi) 87.7; thinking: 88.6 and 91.0. Table 36 lists fin_Latn and ces_Latn among Belebele languages ([arXiv 2505.09388](https://arxiv.org/html/2505.09388)). Belebele is multiple-choice reading comprehension, not generation. |
| EuroLLM-9B-Instruct | 9.154B; quant not read; Q4 likely fits (own estimate) | Apache-2.0 ([card](https://huggingface.co/utter-project/EuroLLM-9B-Instruct)) | Card lists Czech and Finnish as supported (35 languages). No per-language scores in text; tables are images. Card says it is comparable to Gemma-2-9B on multilingual tasks (same card). |
| Poro 2 8B Instruct (LumiOpen) | 8.03B; BF16 about 16 GB (own estimate), so quantize | Llama 3.3 Community Licence ([card](https://huggingface.co/LumiOpen/Llama-Poro-2-8B-Instruct)) | Finnish only. IFEval fi 66.54, MT-Bench fi 6.75, AlpacaEval 2 fi 28.89. Llama 3.1 8B Instruct: 47.31, 4.10, 2.05 (same card). Card: "Limited proficiency in languages other than English and Finnish", so cs is poor or unknown. |
| Poro 34B | 34.2B; about 68 GB BF16 (card-derived estimate) | Apache-2.0 | Finnish and English only. Base model, no scores on card ([card](https://huggingface.co/LumiOpen/Poro-34B)). Does not fit 12 GB at any common quant (own estimate). Excluded. |
| Mistral Nemo 12B Instruct | 12B; quant not read | Apache-2.0 ([card](https://huggingface.co/mistralai/Mistral-Nemo-Instruct-2407)) | Card lists 8 benchmark languages (es, pt, de, fr, it, ru, zh, ja). No fi or cs. |
| Llama 3.1 8B, Phi, Mistral Small, Viking | not checked | not checked | No source read. Viking not checked. |

## Runtimes

| Runtime | Version (GitHub latest release tag on 2026-11-19) | Structured / constrained output |
|---|---|---|
| llama.cpp | [v1.0.0](https://api.github.com/repos/ggml-org/llama.cpp/releases/latest) (published 2026-11-13) | GBNF grammars; JSON Schema subset via `json_schema` / `response_format`. The schema is not shown to the model, so describe it in the prompt. Unsupported schema features are skipped silently. Docs say `additionalProperties: false` gives "fewer hallucinations" ([grammars README](https://github.com/ggml-org/llama.cpp/blob/master/grammars/README.md)). |
| Ollama | [v0.40.16](https://api.github.com/repos/ollama/ollama/releases/latest) (2026-11-09) | `format` parameter takes `"json"` or a JSON schema. Docs advise putting the schema in the prompt and validating the result. Engine that enforces it is not named ([docs](https://docs.ollama.com/capabilities/structured-outputs)). |
| vLLM | [v0.34.0](https://api.github.com/repos/vllm-project/vllm/releases/latest) (2026-11-16) | `structured_outputs` with choice, regex, json, grammar; backends xgrammar or guidance ([docs](https://docs.vllm.ai/en/latest/features/structured_outputs.html)). |

WSL2 and the 3060: NVIDIA documents CUDA on WSL 2 for GeForce and RTX GPUs. Install only the Windows driver, not a Linux one. Pinned memory is limited ([NVIDIA WSL guide](https://docs.nvidia.com/cuda/wsl-user-guide/index.html)). Whether vLLM runs well on 12 GB under WSL2 was not checked. llama.cpp or Ollama is the simpler path (opinion).

Does constrained output stop invented facts? Not by itself. A grammar controls the form of tokens. A grammar can limit the free text to a short length or a fixed frame, for example a fixed passive template with one slot. A grammar can also force a `choice` label for task or thought. No source read says grammar constraints reduce fact invention in free text.

## Risks: hallucination and faithfulness

- Summarisation models invent content that is not in the input. Human annotators found "substantial amounts of hallucinated content in all model generated summaries" ([Maynez et al. 2020](https://aclanthology.org/2020.acl-main.173/)). This is for older English models.
- Entity hallucination means names "not present in the source document" ([Nan et al. 2021](https://arxiv.org/abs/2102.09130)).
- Multilingual LLMs show more hallucination in low-resource languages in summarisation. The study covers zh, es, fr, hi, tr, vi and older models (Phoenix, BLOOMZ, Vicuna). It does not cover fi or cs ([Qiu et al. 2023](https://arxiv.org/pdf/2305.13632)).
- Gemma 3 card: models "may generate incorrect or outdated factual statements" ([card](https://huggingface.co/google/gemma-3-12b-it)).
- Mu-SHROOM tests hallucination span detection in 14 languages, including Czech (test only, about 100 items) and Finnish ([SemEval-2025 Task 3 summary](https://arxiv.org/abs/2504.11975)). It tests detection, not rewriting quality of small models.
- ASR errors are an extra risk. The model may "fix" a wrong word into a different name. No source read measures this. Not verified.
- Finnish and Czech are inflected. A passive line may need a case change for a name from the span (for example a genitive). A literal-match guard may reject a correct inflected name. This follows from the language grammar, not from a source.

## Alternatives that avoid free text

1. Extractive only. Output the span, or a trimmed span, as the to-do text. There is no invention risk. The line is not passive and not short. Realistic as a fallback.
2. Rule templates. Finnish and Czech passive forms need morphology (verb form, case of the object). No source read shows a rule set for this. A full rule system is a large job. Not realistic for open text. It may work for a small verb list (for example "soittaa", "varata", "zavolat"), but that is untested.
3. Hybrid. The model (a) labels task or thought with a constrained `choice`, (b) returns the character offsets of the action phrase, or a short verb plus object copied from the span. Code builds the line from the copy with a small template. The model writes no new fact words. Realistic. It still needs a passive form, so the first test should check whether the model can output the passive verb alone, with the object copied from the span.
4. Free generation plus guard (next section). Realistic as a baseline. The guard decides accept or fallback to option 1.

For task versus thought: no benchmark found for this in fi or cs. Treat it as an unvalidated classifier. Use the 20-clip test to measure it.

## Guard design

Rule: extract every digit string, date pattern and capitalised token (name candidate) from the output. Each must occur in the span after normalisation (case-fold, strip punctuation, optional prefix match for inflection). If any fails, reject the line and use the extractive fallback.

Support from sources:
- Entity-level consistency is a published metric idea: count summary entities that are absent from the source ([Nan et al. 2021](https://arxiv.org/abs/2102.09130)). The abstract says they define entity-level metrics and that filtering training data reduces the problem. The exact metric definitions were not read (PDF not readable by the fetch tool).
- No source read tests this guard for fi or cs. No source read tests it with inflected forms. Not verified.
- A guard catches new numbers, dates and names only. It does not catch a wrong verb, wrong negation, a wrong task or thought label, or a changed meaning. Use a human check on the 20 clips.

## Recommendation for a labelled test of 20 clips

Use text spans only, with ASR errors left in. Label each clip: task or thought, the gold passive line, and the allowed facts. Report: format validity, guard pass rate, human faithfulness (yes or no), language match, label accuracy.

Try first:
1. Gemma 3 12B QAT Q4_0 via llama.cpp, grammar for a one-line output plus a `choice` label, temperature 0, guard on. Reason: fits, large language claim, QAT card.
2. Qwen3-14B Q4 via llama.cpp (non-thinking mode), same prompt and guard. Reason: best published family-level fi and cs reading scores in this research. Check that it fits 12 GB with context; size not verified.
3. Hybrid with no free text: the model only labels and picks the action span; a template and guard write the line. Run it on the same 20 clips with whichever of 1 or 2 labels better. Reason: lowest invention risk.

Optional fourth: EuroLLM-9B-Instruct, only if both fi and cs fail on 1 and 2 (card lists both languages, no scores read). Add Poro 2 8B for the Finnish-only clips if Finnish quality is poor.

## Not verified

- Per-language fi and cs scores for Gemma 3 12B and Qwen3-14B. Only aggregates and family averages were read.
- The 119-language claim for Qwen3 (the fetched text did not support the count) and whether fi and cs are in its training languages beyond Table 36.
- Q4 file sizes and real VRAM use (with KV cache) for Qwen3-14B, EuroLLM-9B, Mistral Nemo and Poro 2 8B on a 3060 under WSL2.
- Any benchmark of passive to-do rewriting, or task versus thought classification, in fi or cs.
- Any source showing that grammar-constrained decoding reduces invented facts in free text.
- Any source for a literal-match guard on fi or cs, and the behaviour of the guard with inflected forms.
- Exact Nan et al. metric definitions and numbers (PDF not readable).
- Faithfulness of Gemma 3 12B, Qwen3-14B or EuroLLM-9B in fi and cs summarisation or rewriting.
- ASR error effects on LLM rewriting quality.
- Llama 3.1 8B, Phi, Mistral Small 3 and Viking: not checked. Mistral Small (24B) is probably too large for 12 GB (own estimate).
- Whether vLLM runs on a 3060 12 GB under WSL2.
- The release tags above come from the GitHub API on the research date; llama.cpp "v1.0.0" is as reported, not cross-checked with release notes.
- FIN-bench-v2 scores are for Gemma 3 27B, not 12B.
