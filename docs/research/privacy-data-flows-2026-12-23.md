# Where a voice clip goes

**Workstream B · #57 · 23 December 2026 · main at `01e6e56`**

A local flag controls future Items requests. The same Record can still appear in search, be played aloud, have several readable copies and enter an encrypted Snapshot. A local fallback can also follow an attempted cloud send. **The displayed model alone cannot tell the owner who received text.**

On fictional data, both switches and the per-Record flag worked when set before the run. Two exceptions matter before relying on this boundary. A system HTTP proxy can receive the local model request, and the Todo pass can still start after a local flag changes mid-run. These are reproduced conditions. There is no evidence here about exposure on the owner's PC.

## Decisions and scope

Reviewed the pilot CLI, Windows launcher, model helper and backup against [ADR 0003](../adr/0003-slim-restic-backup-to-pcloud.md), [ADR 0006](../adr/0006-items-from-machine-text-privatemode.md) and [ADR 0008](../adr/0008-separate-todo-pass-in-items.md). The defaults below are for a fresh installation. The pilot handoff records both switches on. No live settings, family material, real keys, remote storage or inference services were accessed. No changes to the pilot, permissions or policy.

The owner initiates each operation. The software does not obtain separate consent from a speaker or a person mentioned. Trial-only approvals do not extend to other product routes.

## From recorder to recovery

| Step and authority | Fields and destination | What persists and what can go wrong |
| --- | --- | --- |
| Owner selects an import folder | Audio bytes go to a hash-addressed Original. The Sidecar holds the hash, relative path, device, size, duration when known, file mtime, import time and separate time estimates. | The recorder keeps its bytes. Identical audio can add another Import occurrence. Skips and errors can print relative paths. A failed Sidecar write can leave an Original to reconcile. |
| Timeline after import by default unless disabled | Playable audio copies and time-based names in a separate folder. Its marker tracks the files the app made. | Copies persist between runs. A blocked path or failed update can leave the Timeline behind the Archive. Other files are left alone. |
| Owner starts Transcription | Local Whisper reads the hash-checked Original and can use Name list words. Text, segment times and confidence measures, language when known, model, settings and runtime provenance stay in the Record. | Re-runs append history. Missing or changed audio stops processing. A first backend failure stores an error, a failed re-run preserves older text. No automatic Items call. |
| Owner adds a Correction or reviews an Item | Replacement text, optional note and version link stay in the Sidecar. Review stores who decided, when and the decision. An edited Item keeps prior model fields. | History remains. Editor or rescue files can survive in the State root under `tmp/`. Dismissal changes visibility. A Correction cannot redact a later model request. |
| Owner runs Items | Newest machine Transcription and matching Name list words **with their notes** go to the selected model. Route details follow below. | The Sidecar holds Items, Spans, Summary lines, Gist, model, prompt, quality, counts, flags and any Todo pass provenance. Eligible re-runs replace derived data. Older Snapshots can retain prior versions. |
| Owner opens views or playback | CLI, GUI and player expose IDs, topics, dates, text and potentially whole audio. Reading pages put HTML, an index and playable audio under State root `reading/` with private modes. | Readable files survive closing the window until cleaned or rebuilt. Browser or player history is outside app control. An error opening the player does not revoke file access. Private evaluation reports can also contain text. |
| Owner runs backup separately | restic encrypts the Archive root except `.staging/` and `.lock` for the configured repository, normally rclone to pCloud EU. Includes local Records, Originals, Corrections, Name list, Labels and history. | No automatic expiry or pruning. State root and Timeline stay out by location. Password file is checked separately. Incomplete runs fail. A Snapshot can exist even if the local log write fails. |
| Owner tests recovery | Latest Snapshot for the selected root in that repository is restored in a private temporary directory. Plaintext audio and text are present there. Recovery kit belongs separately in Bitwarden. | Checks include Original hashes, Record comparison and Name list state. Cleanup is attempted even after failure. An interruption or failed cleanup can leave plaintext. A pass refers to that Snapshot only. |

Trace in [importer](../../src/voice_archive/importer.py), [CLI](../../src/voice_archive/cli.py), [Timeline](../../src/voice_archive/timeline.py), [Transcription](../../src/voice_archive/transcribe.py), [Correction](../../src/voice_archive/correct.py), [review](../../src/voice_archive/review.py), [reading pages](../../src/voice_archive/reading.py), [backup](../../src/voice_archive/backup.py) and [restore test](../../src/voice_archive/restore_test.py).

## Which requests can run

- **Default or local flag set before processing.** Both switches default to false in State root `items.toml`. With cloud off, even `todo_pass = true` creates no cloud route. With cloud on, `va local` excludes the Record from both chats and clears retry marks. Removing the flag permits future eligible runs. Local Items use qwen3:14b via Ollama at HTTP loopback by default. Redirects are blocked. Empty text needs no model. See finding 1.
- **Cloud enabled.** No additional per-text review under ADR 0006 Q1. The [launcher](../../scripts/voice-archive-gui.ps1) asks before the batch and warns of both chats. Only its explicit cloud rerun prompt mentions matching Name list entries. The CLI relies on configuration and command selection. The GUI's pilot cutoff and test sample exclusions are narrower than a blanket ban on ever processing those Records.
- **First chat.** Default `notes2` uses Privatemode `glm-5.3-flash` with reasoning `none`. The [Python route](../../src/voice_archive/cloud.py) checks key and send-log permissions before use. The [Node helper](../../node/privatemode/send_one.mjs) reads the key locally, verifies attestation before chat and disables SDK retries. The request carries model, messages, reasoning, temperature and schema. No separate audio, Record ID, file path, Recorded time, Correction or other clip is added. Names and dates spoken in the clip can still appear.
- **Second chat.** Both switches, an eligible Record and cloud `notes2` are required. The Todo pass sends the machine text and matches again with its own prompt to `glm-5.3` at low reasoning. The prompt digest is checked before the batch. Labelled and excluded clips stay out of this pass. Earlier runs outside scope need the dedicated rerun path. Its dry run sends nothing.
- **Failures and retries.** Bad configuration or key checks stop before sending. A malformed answer affects one Record. Attestation, offline and other run-wide failures stop further cloud attempts in that batch. A needed local fallback can leave `retry_cloud` for a later owner-started pending run. A usable existing local run is protected on failure. Explicit cloud-only replacement needs one eligible unreviewed local Record outside the test sample. A failed Todo pass keeps the first Items and marks only the pass for retry, with no local substitute. A decided Item blocks automatic replacement. See [selection and calls](../../src/voice_archive/items.py) and [local flags](../../src/voice_archive/local.py).

## Logs and retention

| Location | Scope and limits |
| --- | --- |
| Archive root `history/changes.jsonl` | Append-only operation metadata such as Record and version IDs, time, route, counts, flags and review decisions. Included in Snapshots. A change can be logged before a Sidecar write fails. |
| State root `cloud-sends.jsonl` | One line attempted per chat, including failures. Time, Record ID, model, reasoning, tokens, attestation and error kind. Created with mode 600. Helper stderr is discarded. The append happens after the attempt. A crash or log failure can leave a gap. A timeout does not establish whether the provider received text. |
| State root [backup and recovery logs](../../src/voice_archive/backup_log.py) | Root, repository, time and Snapshot ID, plus tool versions or restore counts and Name list state. No automatic expiry found for these logs or the send log. IDs and paths remain private. |
| Terminal, GUI and subprocess errors | Import lists paths. Backend failures can include text. Backup and restore can show the tail of tool stderr. Screen captures and shell history have separate lifetimes. Keep raw diagnostics private. |
| Provider | ADR 0006 Q10 records IP, API key, times and usage metadata for up to 90 days, with **permanent per-key usage accounting** for billing. The ADR cites the Trust page on training and flags gaps on training and screening in the DPA. Its annual terms and price review still matters. This audit cannot verify provider retention, deletion or runtime attestation. |

## Ranked gaps and proposed checks

Rank reflects the potential harm and when the exposure can occur. The following probes used temporary fixtures on Linux with Python 3.12. They describe the audited revision. They are separate from the passing regression tests. No network connection was made.

1. **High · Local text can reach an HTTP proxy.** In [`ollama_client`](../../src/voice_archive/items.py), the host check and redirect handler leave the default urllib proxy handler in place. Mark a fictional Record local, replace `http.client.HTTPConnection` with a mock that stops at `request`, and compare an empty environment with only `http_proxy=http://proxy.invalid:9191`. The destination changed from `127.0.0.1:11434` to `proxy.invalid:9191`. Both POST bodies contained the Transcription and matched note markers. **First engineering follow-up** — disable proxies for this client and assert the actual connection target with a proxy set and no bypass, including local fallback.
2. **High · A new send can follow a local flag change.** In `items._one`, wrap the fake sender so `local.set_local` completes after its first answer and before returning it to the caller. With both switches on, the capture still showed two calls and the Record ended with `items_local = true`. The pass used the earlier in-memory Record. The write lock comes later. Configuration is also read once per invocation. Define when revocation takes effect and check current eligibility at each send, including retries. Exercise the transition between chats. A request already handed off cannot be recalled.
3. **High · A misplaced key can enter a Snapshot.** In a disposable local restic 0.16.4 fixture set `VOICE_ARCHIVE_STATE` to a child of the Archive root. A nonempty mode-600 fictional key passed `cloud.check_key`. Backup succeeded and `restic ls latest` included that file. This exposes the key to anyone able to restore, even though the repository is encrypted. Check resolved locations for overlap before backup and cloud use, including links. The restic password already has a separate location check.
4. **Medium · A match can disclose an unrelated person's note.** [`name_list.present`](../../src/voice_archive/name_list.py) allows word prefixes for inflection. With only fictional `Rose` listed, `matching_entries` selected that note for “Rosemary grows here.” The batch prompt omits this possibility. Explain exactly what both chats receive and evaluate ambiguous matches before widening use.
5. **Medium · Diagnostic text can survive in the Archive.** Raise a fictional marker in a dummy backend on the first Transcription. [`_write_failure`](../../src/voice_archive/transcribe.py) placed it in the console and Sidecar, which can later reach backup. The 500-character cap only limits length. Prefer bounded error categories and test echoed text in ASR and backup failures.
6. **Medium · The approved model is a default.** Code review and [config tests](../../tests/test_cloud.py) show that `cloud._checked` accepts arbitrary nonblank model names for the first chat. The Todo model is pinned separately. Align accepted configurations with ADR 0006 and test refusal before calling the helper. No alternate product model use was observed.

## Repeatable evidence

The [route tests](../../tests/test_privacy_routes.py) use fictional data, a fake Ollama and a capturing local helper. The [backup test](../../tests/test_restic_real.py) uses a disposable local repository. With restic 0.16.4 on PATH and a private empty test directory outside the checkout, **108 tests passed** with the following command.

```bash
TMPDIR=/dev/shm/va-test PYTHONPATH=src VOICE_ARCHIVE_SKIP_REAL_ASR=1 .venv/bin/python -m unittest tests.test_privacy_routes tests.test_cloud tests.test_todo_pass tests.test_restic_real
```

| Fictional case | Observed |
| --- | --- |
| Only the Todo switch on | One local model call, no helper invocation or send log. |
| Mixed batch with a pre-marked local Record | Both cloud requests held only the eligible clip and its matching note. The other clip went to fake Ollama. Corrections, unrelated notes, IDs, file name, audio hash and key stayed out of the eligible payloads. |
| Malformed answer echoing private markers | Local fallback and `retry_cloud`. No markers in CLI output, send log or change log. Marking local before the next pending run prevented another attempt. |
| Failed Todo pass | Marking local before the next run cancelled the pass retry and left the two prior attempt lines intact. |
| Separate State root | Real restic listed the Original and returned the local flag from the stored Sidecar. The fictional key and send log were absent. |

The fake clients test request selection and diagnostic handling. Only the separate proxy probe checked the HTTP destination. These results do not certify a particular installation, SDK deployment, Windows account boundary or off-site backup.
