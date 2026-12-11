# Extraction quality: verification, voting, prompts, spans, Finnish, evaluation

Date: 2026-12-11. All pages were read on this date. Primary sources only (papers on arXiv or ACL pages, official repos, model cards, one leaderboard file).
Question: which published methods can cut false-addition todos without losing the wanted recall, and how should spans, summary lines and gists be scored?
Method: read the abstract page, and the HTML full text where numbers mattered. Public search terms only. No project data was opened or sent. No model was called.
Rules: "not confirmed" means no page read today states the fact. Every recommendation is a hypothesis for this use case. Numbers are scoped to the test in the source.

Use case in short: an LLM reads short Whisper transcripts (mostly Finnish, some Czech, some English words). It returns Items (type, literal span, English summary, unsure flag) and a topic list ("gist"). A separate todo pass reaches the recall target but adds todos that the labeller did not mark. Larger models raised recall and false additions together. Model spans are often shorter than labeller spans.

## 1. Extraction with verification

Evidence:
- Chain-of-Verification (CoVe) drafts an answer, plans check questions, answers them, then writes a final answer [P1].
- On Wikidata list questions (Llama 65B), precision rose from 0.17 (few-shot) to 0.36 (two-step CoVe) [P1].
- The same run cut wrong entities per answer from 2.95 to 0.68. Correct entities also fell, from 0.59 to 0.38 [P1]. So the precision gain had a real recall cost.
- "Factored" CoVe answers each check question without the draft in view. It beat "joint" CoVe on both list tasks (Wikidata precision 0.29 to 0.32) [P1].
- Call count: factored CoVe uses one prompt per check question, plus the draft and the final answer [P1].
- Self-verification for clinical extraction uses four steps with one LLM: extract, find omissions, cite evidence span, prune [P2].
- Medication names (GPT-3.5): the prune step raised precision from 0.929 to 0.949. Recall fell from 0.928 to 0.916 [P2].
- The omission step did the opposite: recall 0.928 to 0.946, precision 0.929 to 0.881 [P2]. A recall-seeking pass adds false additions in this test too.
- ICD-10 coding (GPT-4): prune raised precision 0.544 to 0.557, and recall did not fall (0.448 to 0.451) [P2].
- GPT-NER asks the model, for each extracted entity, whether it really belongs to the label. The aim is to remove over-confident false positives [P3].
- Self-Refine (generate, critique, revise with one model) reports about 20% absolute average gain on seven tasks [P4]. None of the seven is span extraction (not confirmed from the abstract).

Failure modes:
- Intrinsic self-correction on reasoning tasks often fails. Performance sometimes drops after the model revises its own answer [P5].
- LLM judges show position, verbosity and self-enhancement bias [P6].
- LLM evaluators can recognise their own text. Self-recognition correlates linearly with self-preference after fine-tuning [P7].
- G-Eval also warns that LLM evaluators may favour LLM-written text [P33].

Implication (hypothesis): a separate verify-and-prune pass is the best-evidenced way to trade a little recall for precision. Use a different model family from the extractor, and show each candidate with its span and transcript, one question per item. Expect some recall loss; [P1] shows it can be large. Cost: +1 send per clip (all candidates in one prompt) or +1 send per candidate (factored).

## 2. Self-consistency and agreement voting

Evidence:
- Self-consistency samples several reasoning paths and keeps the most frequent final answer [P8].
- Gains are for reasoning QA, for example GSM8K +17.9% and StrategyQA +6.4% over chain-of-thought [P8].
- For zero-shot NER, Xie et al. vote in two stages over 5 samples. A mention survives if more than half of the samples return it (at least 3 of 5) [P9].
- The F1 change from voting was small and mixed: from -0.12 to +1.00 points on five test sets [P9]. The paper reports F1 only, so the precision effect is not confirmed [P9].
- More samples (up to 30) generally helped in that study [P9].
- Cross-model voting: a majority vote over top systems (LLMs and supervised models) raised lesion-level macro-F1 from 0.79 to 0.90 in one radiology study [P10]. This is classification of tagged findings, not free span extraction.
- Evidence on cross-model voting for span extraction with LLMs: not confirmed.

Implication (hypothesis): k-of-n voting on the todo pass may remove one-off false additions. The published extraction gains are small. It also keeps any false addition that the model makes every time. Item matching across samples needs a span-overlap rule (section 4). Cost: n sends per clip for same-model voting (n = 3 to 5 in [P9]); one send per model for cross-model voting.

## 3. Few-shot prompts, synthetic examples, negative examples, order

Evidence:
- Few-shot GPT-3 accuracy swings from near chance to strong with prompt format, example choice and example order [P11].
- The model leans to answers that are frequent in the prompt, appear near the end, or are common in pre-training [P11].
- Contextual calibration (score a content-free input such as "N/A") gave up to 30.0 points accuracy gain [P11]. It needs label probabilities, so it fits classification, not free JSON (not confirmed for extraction).
- Example order alone can move results from near state of the art to near random. A good order for one model often does not transfer to another [P12].
- Gold labels in demonstrations mattered little in [P13]. The label space, the input distribution and the format mattered more [P13]. This was tested on classification and multiple choice.
- Self-generated pseudo-examples beat zero-shot on 23 BIG-Bench Hard tasks. With zero-shot chain-of-thought they were close to real examples [P14].
- Contrastive in-context learning shows positive and negative examples and asks the model to reason about the difference. It beat standard few-shot prompting on style and preference tasks [P15].
- LangExtract warns that a model can copy content from few-shot examples into its output [P18].
- Direct evidence that "this is NOT a todo" examples cut false additions in extraction: not confirmed.

Implication (hypothesis): made-up Finnish examples are reasonable, because format and label space carry most of the effect [P13]. Add near-miss negatives: wishes, past actions, reported speech, plans already done. Keep positives and negatives balanced and rotate order, because order and recency bias are real [P11][P12]. Use invented names and topics so that copying is detectable [P18]. Cost: 0 extra sends; more input tokens.

## 4. Schema, spans and scoring

Span design:
- LangExtract asks for verbatim extraction text and maps each extraction to a character interval in the source. Items that it cannot locate get no interval, so they can be dropped [P18].
- LangExtract offers several extraction passes to raise recall [P18]. More passes are the same trade-off as the omission step in [P2].
- Asking for a quoted span plus a code-side substring check is the pattern in [P18]. Comparison with model-returned offsets or sentence ids: not confirmed by any source read today.
- Strict JSON format constraints lowered reasoning performance, and stricter formats lowered it more [P19]. The effect on extraction: not confirmed.

Boundary and scoring conventions:
- The SemEval-2013 Task 9.1 schemas, as implemented in nervaluate, are: strict (boundary and type), exact (boundary only), partial (overlap), type (overlap and type) [P17].
- In partial scoring a partial match counts 0.5 [P17].
  - Precision = (COR + 0.5 x PAR) / ACT. Recall = (COR + 0.5 x PAR) / POS [P17].
- Outcome classes are correct, incorrect, partial, missing and spurious [P17]. "Spurious" is the false-addition class.
- Han et al. found GPT spans often contain, or are contained in, the gold span. Their examples add qualifiers ("super fast" for "fast") [P16].
- Their soft match counts a hit when one span contains the other and difflib similarity exceeds 0.5. F1 rose by up to 16.50 points [P16].
- In the same study, "unannotated spans" (plausible spans absent from gold) were 11.65% to 48.46% of errors. The authors question gold label quality [P16].
- Direction note: [P16] saw model spans longer than gold. Here model spans are shorter. The containment rule covers both directions; the 0.5 similarity cut-off may fail on short spans (not tested).

Action-item benchmarks:
- ICSI action items: a maximum-entropy detector reached F 31.92%. The authors report high class imbalance and low inter-annotator agreement [P20].
- Action-item labels are scarce and small. AMI serves as the English corpus, and a Chinese corpus was built [P36].
- Unit and metric for these tasks (utterance or sentence classification, F1): not confirmed from pages read today. Exact kappa values for ICSI: not confirmed.
- Whether MeetingBank or QMSum include action-item labels: not read, not confirmed.

Implication (hypothesis): report two numbers, strict and overlap (containment or partial-0.5). Fix the overlap rule before the next run, with owner approval, so it is not tuned on results. Add a code-side check that each span is a literal substring. With low published agreement on action items [P20] and unannotated-span errors [P16], some false additions may be labeller misses. A blinded owner adjudication of a small sample can test this. Cost: 0 sends.

## 5. Finnish, code-switching and ASR noise

Finnish benchmarks and models:
- EuroEval Finnish leaderboard (rank, lower is better; a general-language aggregate, not an IE score): `gemma-4-31B-it` 1.33 is first [P21].
- Next are Gemini 3 Pro 1.36 and Gemini 3 Flash (thinking) 1.37 [P21].
- `Llama-Poro-2-70B-SFT` 1.67; `gemma-4-26B-A4B-it` 1.59 [P21].
- Which Finnish datasets and tasks feed the rank (for example NER): not confirmed today. The docs pages did not render.
- Poro 34B: trained on 1 trillion tokens of Finnish, English and code; it reports clear gains over earlier models on Finnish [P22].
- Llama-Poro-2-8B-Instruct (Llama 3.1 8B base, 8,192 context) vs Llama 3.1 8B Instruct: IFEval Finnish 66.54 vs 47.31; MT-Bench Finnish 6.75 vs 4.10 [P23].
- Viking-7B is a base model ("needs further fine tuning"), with 4,096 context [P24].
- FIN-bench is TurkuNLP's repo for evaluating Finnish generative models [P25]. Its task list: not confirmed from the page.
- Finnish information-extraction results for any LLM in the hosted list: not confirmed.

Code-switching and ASR noise:
- Multilingual LLMs with zero or few shots trailed much smaller fine-tuned models on code-switched text [P26]. Tasks were sentiment, translation, summarisation and language identification. Finnish was not confirmed as a test language.
- Fine-tuned GPT-2 and T5 dialogue models were "not robust to spoken noise by default" on simulated ASR errors [P27]. Results for current large models: not confirmed.

Implication (hypothesis): among the allowed hosted models, only Gemma 4 31B has a strong primary Finnish rank. Claude Opus 5.5, GPT-6.1 and GLM-5.3 are not listed (see also docs/research/zdr-llm-2026-12-11.md). Expect English words inside Finnish speech and ASR slips to cause false additions. Add such cases to the negative examples. Cost: 0 sends.

## 6. Evaluating summary lines and gists

Faithfulness metrics:
- QAGS asks questions about the summary and compares answers from the summary and the source. It correlated better with human judgements than earlier metrics [P29].
- SummaC splits the source into sentences and aggregates NLI scores. It reached 74.4% balanced accuracy on its benchmark [P30].
- AlignScore (355M parameters, 4.7M training examples) matched or beat ChatGPT- and GPT-4-based metrics on 22 datasets [P31]. Finnish support: not confirmed.
- FActScore splits text into atomic facts and scores the share supported by a source. Its automatic estimator has under 2% error [P32].
- G-Eval with GPT-4 reached Spearman 0.514 with human summary scores [P33].
- Entity and number hallucination checks for Finnish or code-switched text: no primary source read today.

Topic lists:
- Keyphrase evaluation mostly uses exact match to references, which misses semantic equivalents [P34].
- KPEval scores reference agreement, faithfulness, diversity and utility with semantic metrics. It found LLMs were underestimated by older metrics [P34].

Human evaluation size:
- Typical human-rating studies are underpowered to detect small model differences [P35].
- Arithmetic, not from a source: take a 95% normal-approximation interval on a rate near 0.5.
  - The half-width is about 0.18 at n = 30, 0.14 at n = 50 and 0.10 at n = 100.
- Low agreement is documented for action items [P20]. A second rater on a subset gives an agreement check (method choice not confirmed by a source read today).

Implication (hypothesis): an FActScore-style check fits one-line English summaries: one or two atomic claims, each checked against the transcript. Use a judge from another family [P6][P7]. Score gists against the transcript for faithfulness and coverage, not by exact match [P34]. Cost: +1 send per clip for the judge, or 0 sends for an owner-only sample.

## 7. Local second-pass options (12 GB VRAM, about 7 GB RAM)

Values below are from the EuroEval Finnish CSV [P21]. "Context" is the column value in that file, not the model maximum.

| Model | Finnish rank [P21] | Params (CSV) | Context (CSV) | Notes |
|---|---|---|---|---|
| `Ministral-3-14B-Instruct-2512` | 1.90 | 12.2B | 8192 | tied best small-model rank found |
| `gemma-3-12b-it` | 1.90 | 12.2B | 8192 | report says at least 128K context [P28] |
| `gemma-4-E4B-it` | 2.07 | 8.0B | 8192 | |
| `Ministral-3-8B-Instruct-2512` | 2.10 | 7.4B | 8192 | |
| `Qwen3-8B` (no thinking) | 2.14 | 8.2B | 40960 | |
| `gpt-oss-20b` (medium) | 2.20 | 10.2B (as listed) | 131072 | |
| `gemma-4-26B-A4B-it` | 1.59 | 25.8B | 8192 | fit in 12 GB VRAM + 7 GB RAM: not confirmed, likely too large |
| `Llama-Poro-2-8B-Instruct` | not listed | 8B | 8,192 [P23] | strong Finnish chat gains [P23] |

- Fit at any given quantisation, and quality loss from quantisation on Finnish: not confirmed by any source read today.
- Viking-7B is a base model, so it is not a zero-shot verifier [P24].

Implication (hypothesis): a 12B-class model could act as a cheap yes/no verifier or as one vote. Its Finnish ranks (1.90 and worse) sit well below Gemma 4 31B (1.33). So a local verifier may wrongly drop true todos. Cost: 0 hosted sends; local runtime only.

## Summary table

| Method | Precision effect (source) | Recall effect (source) | Extra sends per clip | Evidence for extraction |
|---|---|---|---|---|
| Verify-and-prune pass | up: 0.17 to 0.36 [P1]; +0.02 [P2] | down: 0.59 to 0.38 correct entities [P1]; -0.012 [P2] | +1, or +1 per item | medium |
| Omission / extra passes | down: -0.048 [P2] | up: +0.018 [P2] | +1 to +5 [P2] | medium |
| Same-model k-of-n vote | not reported [P9] | not reported [P9] | n (3 to 5) | weak: F1 -0.12 to +1.00 [P9] |
| Cross-model vote | not reported | not reported | 1 per model | classification only [P10] |
| Negative / contrastive examples | not confirmed | not confirmed | 0 | none for IE [P15] |
| Span grounding check | removes ungroundable items [P18] | none expected | 0 | tool design only |
| Overlap scoring | scores rise, F1 up to +16.50 [P16] | scores rise [P16] | 0 | strong (metric change, not a model change) |

## Ranked implications for this use case (hypotheses)

1. **Pre-register overlap scoring next to strict scoring** [P16][P17]. Expected effect: part of the false additions and misses become partial matches, because spans are shorter than the labeller's. Cost: 0 sends. Needs owner approval before the next run.
2. **Blinded owner adjudication of a small false-addition sample** [P16][P20]. Expected effect: shows how many "false" todos are labeller misses. Cost: 0 sends; owner time for about 30 to 50 items.
3. **Cross-family verify-and-prune pass on todo candidates** [P1][P2][P3][P7]. Expected effect: fewer false additions with some recall loss; size unknown here. Cost: +1 send per clip, or +1 per candidate if factored.
4. **Literal-substring grounding check in code** [P18]. Expected effect: drops invented or paraphrased spans. Cost: 0 sends.
5. **Near-miss negative examples, balanced and order-rotated, with invented content** [P11][P12][P13][P15]. Expected effect: uncertain; may cut wish, past-action and reported-speech todos. Cost: 0 sends; more tokens.
6. **k-of-n voting on the todo pass** [P8][P9]. Expected effect: small; removes one-off additions only. Cost: n sends per clip (3 to 5).
7. **Atomic-claim check of summary lines and gist faithfulness by another-family judge** [P32][P33][P34]. Expected effect: measures summary errors that span scores miss. Cost: +1 send per clip.
8. **Local 12B-class verifier as a cost saver** [P21][P23]. Expected effect: weaker than a hosted verifier on Finnish. Cost: 0 hosted sends.

## Gaps

- No primary evidence read today on todo or action-item extraction by current LLMs with span-level precision and recall.
- No Finnish, Czech or code-switched information-extraction result for any allowed model.
- Claude Opus 5.5, GPT-6.1 and GLM-5.3 have no EuroEval Finnish row [P21].
- EuroEval Finnish task list and metrics: not confirmed (docs did not render).
- Robustness of current large LLMs to Whisper errors in Finnish: not confirmed.
- Negative-example effect on extraction false positives: not confirmed.
- Quoted span vs offsets vs sentence ids: no head-to-head study found.
- Action-item agreement values (kappa) and scoring units for AMI and ICSI: not confirmed; MeetingBank and QMSum not read.
- Quantised fit and quality of local models within 12 GB VRAM / 7 GB RAM: not confirmed.

## Sources (all read 2026-12-11)

- [P1] Dhuliawala et al., Chain-of-Verification Reduces Hallucination in Large Language Models (2023). https://arxiv.org/abs/2309.11495 (HTML: https://arxiv.org/html/2309.11495)
- [P2] Gero et al., Self-Verification Improves Few-Shot Clinical Information Extraction (IMLH 2023). https://arxiv.org/abs/2306.00024 (HTML: https://arxiv.org/html/2306.00024)
- [P3] Wang et al., GPT-NER: Named Entity Recognition via Large Language Models (2023). https://arxiv.org/abs/2304.10428
- [P4] Madaan et al., Self-Refine: Iterative Refinement with Self-Feedback (2023). https://arxiv.org/abs/2303.17651
- [P5] Huang et al., Large Language Models Cannot Self-Correct Reasoning Yet (ICLR 2024). https://arxiv.org/abs/2310.01798
- [P6] Zheng et al., Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena (2023). https://arxiv.org/abs/2306.05685
- [P7] Panickssery, Bowman, Feng, LLM Evaluators Recognize and Favor Their Own Generations (2024). https://arxiv.org/abs/2404.13076
- [P8] Wang et al., Self-Consistency Improves Chain of Thought Reasoning in Language Models (ICLR 2023). https://arxiv.org/abs/2203.11171
- [P9] Xie et al., Empirical Study of Zero-Shot NER with ChatGPT (EMNLP 2023). https://arxiv.org/abs/2310.10035 (HTML: https://arxiv.org/html/2310.10035)
- [P10] Park et al., Automated Identification of Incidentalomas Requiring Follow-Up (2025). https://arxiv.org/abs/2512.05537
- [P11] Zhao et al., Calibrate Before Use: Improving Few-Shot Performance of Language Models (ICML 2021). https://arxiv.org/abs/2102.09690
- [P12] Lu et al., Fantastically Ordered Prompts and Where to Find Them (ACL 2022). https://arxiv.org/abs/2104.08786
- [P13] Min et al., Rethinking the Role of Demonstrations (EMNLP 2022). https://arxiv.org/abs/2202.12837
- [P14] Chen et al., Self-ICL: Zero-Shot In-Context Learning with Self-Generated Demonstrations (EMNLP 2023). https://arxiv.org/abs/2305.15035
- [P15] Gao, Das, Customizing Language Model Responses with Contrastive In-Context Learning (AAAI 2024). https://arxiv.org/abs/2401.17390
- [P16] Han et al., An Empirical Study on Information Extraction using Large Language Models (v1: "Is Information Extraction Solved by ChatGPT?"). https://arxiv.org/abs/2305.14450 (HTML: https://arxiv.org/html/2305.14450v2)
- [P17] nervaluate (SemEval-2013 Task 9.1 NER evaluation schemas), README. https://github.com/MantisAI/nervaluate
- [P18] LangExtract, README. https://github.com/google/langextract
- [P19] Tam et al., Let Me Speak Freely? A Study on the Impact of Format Restrictions on Performance of LLMs (2024). https://arxiv.org/abs/2408.02442
- [P20] Morgan et al., Automatically Detecting Action Items in Audio Meeting Recordings (SIGdial 2006). https://research.google/pubs/automatically-detecting-action-items-in-audio-meeting-recordings
- [P21] EuroEval leaderboards, Finnish simplified CSV. https://raw.githubusercontent.com/EuroEval/leaderboards/main/leaderboards/finnish_all_simplified.csv
- [P22] Luukkonen et al., Poro 34B and the Blessing of Multilinguality (2024). https://arxiv.org/abs/2404.01856
- [P23] LumiOpen, Llama-Poro-2-8B-Instruct model card. https://huggingface.co/LumiOpen/Llama-Poro-2-8B-Instruct
- [P24] LumiOpen, Viking-7B model card. https://huggingface.co/LumiOpen/Viking-7B
- [P25] TurkuNLP, FIN-bench repository. https://github.com/TurkuNLP/FIN-bench
- [P26] Zhang et al., Multilingual Large Language Models Are Not (Yet) Code-Switchers (EMNLP 2023). https://arxiv.org/abs/2305.14235
- [P27] Mousavi et al., Are LLMs Robust for Spoken Dialogues? (2024). https://arxiv.org/abs/2401.02297
- [P28] Gemma Team, Gemma 3 Technical Report (2025). https://arxiv.org/abs/2503.19786
- [P29] Wang, Cho, Lewis, Asking and Answering Questions to Evaluate the Factual Consistency of Summaries (ACL 2020). https://arxiv.org/abs/2004.04228
- [P30] Laban et al., SummaC: Re-Visiting NLI-based Models for Inconsistency Detection in Summarization (TACL). https://arxiv.org/abs/2111.09525
- [P31] Zha et al., AlignScore: Evaluating Factual Consistency with a Unified Alignment Function (ACL 2023). https://arxiv.org/abs/2305.16739
- [P32] Min et al., FActScore: Fine-grained Atomic Evaluation of Factual Precision (EMNLP 2023). https://arxiv.org/abs/2305.14251
- [P33] Liu et al., G-Eval: NLG Evaluation using GPT-4 with Better Human Alignment (2023). https://arxiv.org/abs/2303.16634
- [P34] Wu, Yin, Chang, KPEval: Towards Fine-Grained Semantic-Based Keyphrase Evaluation (Findings of ACL 2024). https://arxiv.org/abs/2303.15422
- [P35] Card et al., With Little Power Comes Great Responsibility (EMNLP 2020). https://arxiv.org/abs/2010.06595
- [P36] Liu et al., Meeting Action Item Detection with Regularized Context Modeling (ICASSP 2023). https://arxiv.org/abs/2303.16763
