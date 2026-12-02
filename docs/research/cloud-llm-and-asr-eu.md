# Cloud LLM and cloud ASR with EU processing

Date read: 2026-12-01 (all sources). Scope: cloud APIs for (1) items and short English summary lines from Finnish transcript text, (2) Finnish ASR.
Baseline: local faster-whisper large-v3 + local qwen3:14b. Summary lines on Whisper text: 16 of 21 true.
Privacy needs: EU processing, zero or minimal retention, no training on customer data, GDPR DPA for an individual.
Sources are primary only (official docs, pricing pages, terms). "Not verified" means no primary page was read for the claim.
"Snippet" means the fact came from a web-search summary of an official page, and the page itself was not read. Treat it as Not verified.
No audio, no transcript and no personal detail left this machine for this research. Nothing was installed.
Prices and terms change often. Check them again before a paid run.

## LLM comparison (text in, text out)

| Option | EU processing | Retention default | ZDR for an individual | Training | Price per 1M in/out (USD) | DPA |
|---|---|---|---|---|---|---|
| Anthropic API (direct) | No [L1] | 30 d [L2] | Sales only [L2] | No [L3] | Sonnet 5.5: 2 / 10 [L4] | In terms [L3] |
| Claude on AWS Bedrock | EU geo profile [L5] | Per model [L6] | Self-set `none` [L6] | Not shared with provider [L6]; AWS use Not verified | List +10 % [L4] | Not verified [L7] |
| Claude on Vertex AI | EU multi-region [L8] | Not verified [L9] | Not verified | No [L9] | List +10 % [L8] | Accept CDPA [L10] |
| OpenAI API | Sales gate [L11] | 30 d [L12] | Approval [L12] | No [L12] | gpt-5.4-mini: 0.75 / 4.50 [L13] | Form [L14] |
| Azure OpenAI (Foundry) | EU Data Zone [L15] | Flagged only [L15] | Limited Access [L16] | No [L15] | Not verified | MS DPA [L15] |
| Gemini on Vertex AI | EU / europe-north1 [L17] | 24 h cache [L9] | Partly self-set [L9] | No [L9] | 3.8 Flash: 0.825 / 4.125 (snippet) [L18] | Accept CDPA [L10] |
| Mistral API | EU endpoint [L19] | 30 d (snippet) [L20] | Approval [L21] | Opt-out toggle [L22] | Large: 0.50 / 1.50 [L23] | Not verified |

Notes:
- L1. Anthropic `inference_geo` has only `"global"` and `"us"`. Workspace geo (data at rest) is only `"us"`. https://platform.claude.com/docs/en/manage-claude/data-residency
- L2. The privacy article says API inputs and outputs are deleted "within 30 days". The API retention page says "Conversation content (your prompts and Claude's outputs) is not retained by default; the exception is Covered Models". The two pages do not agree. Flagged content can stay up to 2 years. Legacy ZDR: "contact the Anthropic sales team". Fable 5.x and Mythos 5.x are "Covered Models" with a 30-day retention requirement. Do not use them here. https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data and https://platform.claude.com/docs/en/manage-claude/api-and-data-retention
- L3. Commercial Terms: "Anthropic may not train models on Customer Content from Services." The DPA "is incorporated into these Terms by reference." https://www.anthropic.com/legal/commercial-terms
- L4. Sonnet 5.5 $2/$10, Opus 5.5 $4/$20, Haiku 5.5 $0.10/$0.50 per MTok. Bedrock and Vertex regional or multi-region endpoints "include a 10 percent premium over global endpoints". https://platform.claude.com/docs/en/about-claude/pricing
- L5. `eu.anthropic.claude-sonnet-5-5` called from eu-north-1 (Stockholm) routes to Frankfurt, Stockholm, Milan, Spain, Ireland and Paris. Called from eu-west-2 it also routes to London, and from eu-central-2 to Zurich. Use eu-north-1 as the source Region. No In-Region option exists for this model. https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-sonnet-5-5.html
  Caveat: a cross-Region profile can route to opt-in Regions that the account did not enable, and "Your input prompts and output results may be stored in the opt-in Regions for abuse detection purposes." https://docs.aws.amazon.com/bedrock/latest/userguide/inference-profiles-support.html . Milan (eu-south-1) and Spain (eu-south-2) are opt-in Regions. https://docs.aws.amazon.com/accounts/latest/reference/manage-acct-regions.html . All six Regions are in the EU, so residency holds. The zero-retention claim is weaker.
- L6. Bedrock has a per-Region `data_retention_mode`. `none` means "No request or response data is written to durable storage by AWS or shared with the model provider." Claude Opus 4.8 allows `none`. Claude Fable 5.x requires `aws_review` (30 days, human review). The docs do not list the modes for Sonnet 5.5. Bedrock gives model providers no access to prompts. None of these three pages says whether AWS itself trains on prompts (Not verified). There is no console UI; set the mode with the API. https://docs.aws.amazon.com/bedrock/latest/userguide/data-retention.html , https://docs.aws.amazon.com/bedrock/latest/userguide/data-protection.html , https://docs.aws.amazon.com/bedrock/latest/userguide/abuse-detection.html
- L7. The AWS GDPR page says the Service Terms "include the SCCs" and that "The few customers that have signed an AWS DPA can continue to rely on" it. I did not read the Service Terms. https://aws.amazon.com/compliance/gdpr-center/
- L8. Vertex has `"eu"` multi-region for Claude (host `aiplatform.eu.rep.googleapis.com`). Regional endpoints serve only Sonnet 4.6 and older. Google's residency page lists newer Claude models (for example Opus 4.8) only for the EU multi-region. https://platform.claude.com/docs/en/build-with-claude/claude-models-on-google-cloud/google-managed and https://docs.cloud.google.com/vertex-ai/generative-ai/docs/learn/data-residency
- L9. Google: "Google won't use your data to train or fine-tune any AI/ML models without your prior permission". Gemini in-memory cache keeps data up to 24 h; an admin can set `disableCache`. Google "may log prompts for abuse detection"; the page shows no self-service opt-out. The page covers OpenAI partner models but does not mention Claude. https://docs.cloud.google.com/vertex-ai/generative-ai/docs/data-governance
- L10. The Cloud Data Processing Addendum "is incorporated into the Agreement(s)". It takes effect on the date the customer accepts it. https://cloud.google.com/terms/data-processing-addendum
- L11. EU region `eu.api.openai.com` gives in-region processing. Eligibility: "Contact sales to discuss your data residency needs and become eligible." There is a 10 % uplift for models released on or after 2026-03-05. https://developers.openai.com/api/docs/guides/data-residency
- L12. "abuse monitoring logs ... retained for up to 30 days". API data "is not used to train or improve OpenAI models" by default. ZDR is "subject to prior approval by OpenAI". https://developers.openai.com/api/docs/guides/your-data
- L13. gpt-5.4-mini $0.75/$4.50, gpt-6.2-astra $8/$40 per 1M. https://developers.openai.com/api/docs/pricing
- L14. OpenAI says it signs a DPA for API customers through a form. I read only the search summary of this page. https://openai.com/policies/data-processing-addendum/
- L15. DataZone in an EU resource: prompts "may be processed in that or any other European Union Member Nation". Content flagged by abuse monitoring is stored for human review, by EEA staff for EEA resources. The page does not give the storage time. Prompts "are not used to train". The Microsoft Products and Services DPA governs processing. https://learn.microsoft.com/en-us/azure/foundry/responsible-ai/openai/data-privacy
- L16. Modified abuse monitoring needs "additional Limited Access eligibility criteria". It "will no longer be available" for models released on or after 2026-11-01. Whether an individual qualifies: Not verified. https://learn.microsoft.com/en-us/azure/ai-foundry/openai/concepts/abuse-monitoring
- L17. EU multi-region "strictly covers data residency within EU member states". Global endpoints "don't provide any data residency guarantees". The locations page lists europe-north1 (Finland), but per-model checkmarks did not render. https://docs.cloud.google.com/vertex-ai/generative-ai/docs/learn/data-residency and https://docs.cloud.google.com/vertex-ai/generative-ai/docs/learn/locations
- L18. Snippet: Gemini 3.8 Flash $0.75/$3.75 global, +10 % in regions, introductory price until 2026-12-31, then $1.50/$7.50. https://cloud.google.com/vertex-ai/generative-ai/pricing
- L19. `api.eu.mistral.ai` gives "inference processing within the European Union". The global endpoint `api.mistral.ai` makes no location commitment. Billed at "1.1× standard list pricing". The help center says data is hosted in the EEA by default. https://docs.mistral.ai/inference/regional-inference and https://help.mistral.ai/en/articles/347629-where-do-you-store-my-data-or-my-organization-s-data
- L20. Snippet: the privacy policy keeps API inputs and outputs "for thirty rolling days" for abuse monitoring unless ZDR is on. My fetch of the policy came back truncated. Not verified. https://legal.mistral.ai/terms/privacy-policy/
- L21. ZDR is "available on pay-as-you-go for supported stateless API calls". "We review each request and may approve or deny it." https://docs.mistral.ai/admin/monitor-comply/zero-data-retention
- L22. Admin panel > Privacy: "disable the toggle to prevent API calls and related data from being used to improve Mistral's services." The default per plan: Not verified. https://help.mistral.ai/en/articles/455207-can-i-opt-out-of-my-input-or-output-data-being-used-for-training
- L23. "Mistral Large costs $0.5 /M tokens in and $1.5 /M tokens out." https://mistral.ai/pricing

Finnish quality: I read no vendor benchmark for colloquial Finnish for any LLM. Not verified for all rows. Only the test can answer it.

## ASR comparison (audio in, text out)

| Service | Finnish | EU processing | Retention | Training default | Custom vocabulary | Price per audio hour (USD) | Self-serve privacy terms |
|---|---|---|---|---|---|---|---|
| Speechmatics | Yes [A1] | eu1 endpoint [A2] | Batch 7 d, delete API; RT none [A3] | Off [A4] | `additional_vocab` [A5] | 0.45 std / 0.75 enh [A4] | Yes, DPA Not verified |
| ElevenLabs Scribe | Yes [A6] | Enterprise only [A7] | ZRM, eligibility unclear [A7] | On, opt-out (snippet) [A8] | Keyterms, 1000 [A6] | 0.20 (snippet) [A9] | No for EU |
| Azure AI Speech | fi-FI (snippet) [A10] | Resource region [A11] | Fast/RT: none [A11] | Not verified | Phrase list (snippet) [A10] | Not verified | MS DPA |
| Google STT Chirp 3 | fi-FI in `eu` (snippet) [A12] | `eu` multi-region [A13] | Not verified | Data logging opt-in (snippet) [A14] | PhraseSet, 1000 [A13] | ~0.96 (snippet) [A14] | Accept CDPA [L10] |
| OpenAI transcription | Not verified [A15] | Sales gate [L11] | No abuse log [A16] | No [L12] | `keywords`, `prompt` [A15] | ~0.27 gpt-transcribe [L13] | Form [L14] |
| Deepgram Nova-3 | Yes [A17] | EU endpoint [A18] | ZDR with opt-out [A18] | On (MIP) [A18] | Not verified | ~0.29 (snippet) [A19] | Not verified |
| Soniox | Yes [A20] | EU on request [A21] | Not verified | Never [A21] | Context terms [A22] | 0.10 (snippet) [A23] | Console request [A21] |

Notes:
- A1. Finnish (`fi`) is in the transcription language table. https://docs.speechmatics.com/speech-to-text/languages
- A2. Batch EU1 `eu1.asr.api.speechmatics.com` is for "all customers". EU2 is enterprise only. Realtime EU1 is `eu.rt.speechmatics.com`. https://docs.speechmatics.com/get-started/authentication
- A3. Batch: "Audio files, transcripts, and job configuration are stored for 7 days, then deleted automatically." Earlier deletion with the API is possible. Realtime: audio "is never recorded or stored". https://docs.speechmatics.com/administration/security-and-compliance
- A4. Model-training opt-in is "Off by default on your account". Pay-as-you-go is self-serve. $100 free credits. https://www.speechmatics.com/pricing
- A5. Up to 1000 words or phrases per job recommended, with optional `sounds_like`. Realtime support for it: Not verified. https://docs.speechmatics.com/speech-to-text/features/custom-dictionary
- A6. Finnish is in the "Excellent (≤ 5% WER)" band (Scribe v2 figure, vendor-reported). Batch keyterms: "up to 1000 keyterms (50 characters each)". https://elevenlabs.io/docs/overview/capabilities/speech-to-text
- A7. "Data residency is an Enterprise feature." Zero Retention Mode "can be enabled separately"; plan eligibility is not stated. https://elevenlabs.io/docs/overview/administration/data-residency
- A8. Snippet: non-Enterprise data can be used for training; opt-out in Terms and privacy > Data use. https://elevenlabs.io/docs/help-center/legal/is-my-data-used-to-improve-eleven-labs-ai-models
- A9. Snippet: $0.20/h batch, keyterms +$0.05/h, changelog 2026-11-17. https://elevenlabs.io/docs/changelog/2026/11/17
- A10. Snippet: fi-FI is listed for real-time, fast, batch and custom speech. Phrase lists work for real-time and fast transcription, not batch. https://learn.microsoft.com/en-us/azure/ai-services/speech-service/language-support and https://learn.microsoft.com/en-us/azure/ai-services/speech-service/improve-accuracy-phrase-list
- A11. Fast transcription "doesn't store audio input or transcription output after it returns the response. Processing stays in the Speech resource's region or data zone." Real-time: "no data is stored at rest". https://learn.microsoft.com/en-us/azure/ai-foundry/responsible-ai/speech-service/speech-to-text/data-privacy-security
- A12. Snippet: fi-FI with `chirp_3` in `eu` and `us`, with model adaptation. https://docs.cloud.google.com/speech-to-text/docs/speech-to-text-supported-languages
- A13. `chirp_3` "requires a regional or multi-regional API endpoint". PhraseSet adaptation, up to 1,000 phrases. https://docs.cloud.google.com/speech-to-text/docs/models/chirp-3
- A14. Snippet: V2 standard $0.016/min. The V1 data-logging program lets Google use logged data in exchange for a discount; it is opt-in. https://cloud.google.com/speech-to-text/pricing and https://docs.cloud.google.com/speech-to-text/docs/v1/data-logging
- A15. `gpt-transcribe` is recommended. `gpt-4o-transcribe` and `whisper-1` shut down on 2027-02-26. `keywords` are "hints, not required output". The page does not name Finnish. https://developers.openai.com/api/docs/guides/speech-to-text
- A16. `/v1/audio/transcriptions` shows abuse-monitoring retention "None" and is ZDR eligible. https://developers.openai.com/api/docs/guides/your-data
- A17. Nova-3 monolingual lists "Finnish: `fi`". https://developers.deepgram.com/docs/models-languages-overview
- A18. "Requests participate in the Model Improvement Program (MIP) by default". With `mip_opt_out=true`: "Opting out gives you zero data retention." `api.eu.deepgram.com` is fully in-region "only when the request is also opted out". Price effect of opt-out: Not verified. https://developers.deepgram.com/trust-security/your-data
- A19. Snippet: Nova-3 monolingual $0.0048/min pay-as-you-go. https://deepgram.com/pricing
- A20. "| Finnish | fi |", real-time and async. https://docs.soniox.com/stt/concepts/supported-languages
- A21. EU region per project: Console > Security & compliance > Region access > "Request access"; pending until approved. Content "is never used to train or improve our models." https://docs.soniox.com/stt/data-residency
- A22. `terms` lists names and special words; context max 8,000 tokens. https://docs.soniox.com/stt/concepts/context
- A23. Snippet: $0.10/h async, token-billed custom context. https://soniox.com/pricing

## Recommendation for a small test

The test uses the same 9 clips (about 4 min audio) and the same 21 summary lines. Set the pass rule before the run: at least 17 of 21 true (80 %), as in the earlier test.
Cost is not a factor. The text of 9 clips is a few thousand tokens. Any model above costs cents. 4 min of audio costs under $0.05 at every listed ASR price.

Option A first: cloud LLM on the existing Whisper text. No audio leaves the machine.
1. Use Claude on AWS Bedrock, source Region eu-north-1, profile `eu.anthropic.claude-sonnet-5-5` [L5]. Data then stays in six EU Regions.
2. Before the first request, set `data_retention_mode` to `none` for eu-north-1 with the API [L6]. Then call `GET /v1/models/{id}` and check that the effective mode is `none` and that `allowed_modes` includes `none`. If Sonnet 5.5 does not allow `none`, use Claude Opus 4.8, which does [L6]. Its `eu.` profile: Not verified. Check its model card first.
3. Do not use Fable or Mythos models. They require 30-day retention [L2][L6].
4. Test the strongest allowed model first. The result then shows if the colloquial-Finnish mistranslations go away. Try a smaller model later.
5. Limit: Option A fixes only the LLM errors. The slang word, the garbled word and the garbled name come from ASR. Option A cannot fix them, so its best case is below 21 of 21.

Fallbacks for Option A: Mistral `api.eu.mistral.ai` after ZDR approval and the training toggle off [L19][L21][L22]. Gemini on Vertex `eu` with caching off [L9][L17], but the abuse-logging opt-out is unclear.
Do not use the direct Anthropic API or the direct OpenAI API for this test. Neither gives EU processing to an individual without sales contact [L1][L11].

Option B second: cloud ASR, then the same LLM as Option A.
1. Use Speechmatics. It is self-serve, has an EU endpoint for all customers, training is off by default, Finnish is listed, and `additional_vocab` takes family names [A1]-[A5].
2. Prefer the EU realtime endpoint `eu.rt.speechmatics.com`, where audio "is never recorded or stored" [A3]. First check that `additional_vocab` works on realtime, because one ASR error is a name. If it does not, use batch on `eu1` and delete each job with the API right after you fetch the transcript.
3. Second choice: Azure AI Speech fast transcription in an EU resource. It has no data trace and phrase lists [A10][A11]. Price and EU region list: Not verified.
4. Third choice: Soniox EU after the region request is approved. It never trains and has `terms` context [A21][A22]. Retention: Not verified.
5. Compare the new ASR text against the Whisper text on the three known ASR errors before you score the summary lines.

## Uncertainties

- Bedrock retention for Sonnet 5.5: the docs name `allowed_modes` only for Opus 4.8 and Fable 5.x. The mode is set per Region. The docs do not say if the source-Region setting also covers the destination Regions of an EU geo profile. AWS may store prompts and outputs for abuse detection in opt-in Regions (Milan, Spain) of the profile [L5].
- Finnish quality: no primary benchmark for colloquial Finnish was read for any LLM or ASR. ElevenLabs gives only a vendor WER band. Only the test answers this.
- Individual access to privacy terms: OpenAI EU residency needs sales. OpenAI and Mistral ZDR need approval. Azure modified abuse monitoring needs Limited Access and ends for new models. The Speechmatics, Deepgram, Soniox and AWS DPA texts were not read.
- Vertex: Google's data-governance page does not cover Claude. The Gemini abuse-logging opt-out is not described. Per-model EU availability did not render on the locations page.
- Child's voice: the archive includes a young child's speech. I did not check if any vendor treats voice as special-category or biometric data. Option A avoids the question, because no audio leaves.
- Many prices and two Mistral facts come from search snippets only (marked). Check those pages before a paid run.

## Sources (all read 2026-12-01 unless marked snippet)

- Anthropic: https://platform.claude.com/docs/en/manage-claude/data-residency , https://platform.claude.com/docs/en/manage-claude/api-and-data-retention , https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data , https://www.anthropic.com/legal/commercial-terms , https://platform.claude.com/docs/en/about-claude/pricing , https://platform.claude.com/docs/en/build-with-claude/claude-models-on-google-cloud/google-managed
- AWS: https://docs.aws.amazon.com/bedrock/latest/userguide/data-retention.html , https://docs.aws.amazon.com/bedrock/latest/userguide/data-protection.html , https://docs.aws.amazon.com/bedrock/latest/userguide/abuse-detection.html , https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-sonnet-5-5.html , https://docs.aws.amazon.com/bedrock/latest/userguide/inference-profiles-support.html , https://docs.aws.amazon.com/accounts/latest/reference/manage-acct-regions.html , https://aws.amazon.com/compliance/gdpr-center/
- Google: https://docs.cloud.google.com/vertex-ai/generative-ai/docs/data-governance , https://docs.cloud.google.com/vertex-ai/generative-ai/docs/learn/data-residency , https://docs.cloud.google.com/vertex-ai/generative-ai/docs/learn/locations , https://cloud.google.com/terms/data-processing-addendum , https://docs.cloud.google.com/speech-to-text/docs/models/chirp-3 ; snippet: https://cloud.google.com/vertex-ai/generative-ai/pricing , https://cloud.google.com/speech-to-text/pricing , https://docs.cloud.google.com/speech-to-text/docs/speech-to-text-supported-languages
- OpenAI: https://developers.openai.com/api/docs/guides/your-data , https://developers.openai.com/api/docs/guides/data-residency , https://developers.openai.com/api/docs/pricing , https://developers.openai.com/api/docs/guides/speech-to-text ; snippet: https://openai.com/policies/data-processing-addendum/
- Microsoft: https://learn.microsoft.com/en-us/azure/foundry/responsible-ai/openai/data-privacy , https://learn.microsoft.com/en-us/azure/ai-foundry/openai/concepts/abuse-monitoring , https://learn.microsoft.com/en-us/azure/ai-foundry/responsible-ai/speech-service/speech-to-text/data-privacy-security ; snippet: https://learn.microsoft.com/en-us/azure/ai-services/speech-service/language-support
- Mistral: https://docs.mistral.ai/inference/regional-inference , https://docs.mistral.ai/admin/monitor-comply/zero-data-retention , https://docs.mistral.ai/admin/monitor-comply/privacy-data-controls , https://help.mistral.ai/en/articles/455207-can-i-opt-out-of-my-input-or-output-data-being-used-for-training , https://help.mistral.ai/en/articles/347629-where-do-you-store-my-data-or-my-organization-s-data , https://mistral.ai/pricing ; snippet: https://legal.mistral.ai/terms/privacy-policy/
- Speechmatics: https://docs.speechmatics.com/get-started/authentication , https://docs.speechmatics.com/administration/security-and-compliance , https://www.speechmatics.com/pricing , https://docs.speechmatics.com/speech-to-text/languages , https://docs.speechmatics.com/speech-to-text/features/custom-dictionary
- ElevenLabs: https://elevenlabs.io/docs/overview/capabilities/speech-to-text , https://elevenlabs.io/docs/overview/administration/data-residency ; snippet: https://elevenlabs.io/docs/help-center/legal/is-my-data-used-to-improve-eleven-labs-ai-models , https://elevenlabs.io/docs/changelog/2026/11/17
- Deepgram: https://developers.deepgram.com/docs/models-languages-overview , https://developers.deepgram.com/trust-security/your-data , https://developers.deepgram.com/docs/the-deepgram-model-improvement-partnership-program ; snippet: https://deepgram.com/pricing
- Soniox: https://docs.soniox.com/stt/data-residency , https://docs.soniox.com/stt/concepts/supported-languages , https://docs.soniox.com/stt/concepts/context ; snippet: https://soniox.com/pricing
