# M4 end review

Date: 2026-12-13. Fresh session, Opus 5.5, as AGENTS.md asks at the end of a milestone. Scope: what M4 delivered on main at `ceeeb6f` (merge of PR #33). Compared with docs/02 M4 (close rule and Q7 and Q8 findings of 2026-12-13), ADR 0005 (u) Q7-Q8, ADR 0006, ADR 0007, ADR 0008 with its 2026-12-13 amendment, docs/03, GLOSSARY.md and AGENTS.md. Code read: `items.py`, `todo_pass.py`, `due.py`, `scoring_dates.py`, `scoring.py`, `cloud.py`, `local.py`, `records.py` (schema 4), the `items` and `score` parts of `cli.py`, and the `lags` command in `scripts/todo_pass_trial.py`. No code changed in this review.

## Verdict

**No finding blocks closing M4.** I found no path that loses an Item or a decision. I found no path that sends text with a switch off, from a labelled clip, from an `items_local` Record, from a Correction, or with a Record id. No path shows a false OK at the gate. Two safety rules hold in the code but no test covers them (F2, F3). One Deliver line is only partly met: a deadline that passed before import gets no marker when a clock change lies between the Recorded time and the deadline (F1). The M4 gate itself still waits for the owner steps that docs/02 lists (the Holdout lag measurement and the re-score of the saved (ak) runs). This review did not do them.

**The AGENTS.md mutant rule is not met.** Every mutant must fail a test. F2, F3 and `lags-private-folder-off` (F7) survive and are not equivalent. The milestone mutant check is complete only when these tests exist. The owner decides whether this holds up the close; docs/02 says M4 closes on its gate alone.

## Tests

- Command (worktree, venv of the main checkout, Archive root unset, State root in scratch): `env -u VOICE_ARCHIVE_ROOT VOICE_ARCHIVE_STATE=<scratch>/state-suite VOICE_ARCHIVE_SKIP_REAL_ASR=1 VOICE_ARCHIVE_TEST_MODEL_DIR=<scratch>/nomodel TMPDIR=/dev/shm/va-review-m4 PYTHONPATH=src /home/arttu/code/voice-archive/.venv/bin/python -m unittest discover -s tests -t .`
- Result: **1254 tests in 48 s; 4 failures, 11 skipped.** The 4 failures are the known `tests/test_va.py` launcher tests (no `.venv` in a worktree). Skipped: 10 real-ASR tests (by the flag, see Method) and 1 launcher test ("no .venv with voice-archive"). The 5 real-restic tests ran.

## Method

- Code, tests and synthetic data only. Temporary Archive and State roots under `/dev/shm` and the session scratchpad. I did not read, list or run anything on the real Archive or the real State root. No cloud call, no model call, no `va` command on the real Archive.
- The shell of this session had `VOICE_ARCHIVE_ROOT` set to the real Archive. Every command that ran project code unset it and `VOICE_ARCHIVE_STATE`.
- **Disclosure.** My first test run did not set `VOICE_ARCHIVE_SKIP_REAL_ASR`. `tests/test_asr_real.py` takes its model folder by default from `~/.local/state/voice-archive/models`, inside the forbidden State root. I stopped that run part way, and its log was overwritten. It may have loaded model files from that folder. It read no Record, key, log or Label. All later runs set the skip flag and pointed the model folder at an empty scratch path.
- **Disclosure.** Two earlier full runs unset `VOICE_ARCHIVE_STATE` and set no other value. `backup_log.state_root()` then falls back to `~/.local/state/voice-archive`, the real State root, for any test that does not set the variable itself (`tests/base.py` sets it for `ArchiveTestCase` only). To see what those runs could write, I ran the suite once more with the variable unset and `HOME` set to an empty scratch folder. Afterwards that folder held only an empty `.config/rclone/`; nothing under `.local/state`. So the earlier runs wrote nothing to the real State root. A read leaves no trace, so I cannot rule out reads. The run under Tests set the State root to scratch. The mutant runs always set it.
- Mutants: a scratch driver copied the tree (without `.git`, `.venv`, `node_modules`) to `/dev/shm/m4mut`, applied one exact replacement per copy (the pattern must occur exactly once), and ran the M4 test modules (`test_items`, `test_todo_pass`, `test_todo_rerun`, `test_todo_pass_trial`, `test_cloud`, `test_due`, `test_scoring`, `test_review`, `test_local`, `test_verify_cli`, `test_time`, `test_summary_trial`, `test_name_list`, `test_labels`, `test_sampling`), 3 in parallel. Every survivor and 4 kills (`merge-drops-baseline`, `pass-reads-correction`, `due-carry-offset-across-change`, `lags-no-manifest-check`) ran again on the full suite; the result was the same. A mutant counts as killed only by a FAIL or ERROR that is not an import or syntax error; no kill was of that kind.
- Safety rule definition for mutants: a bug that loses data, sends what must not be sent (switches off, labelled clips, decided Items, `items_local` Records, Correction text, Record ids), or shows a false OK.

## Findings (most severe first)

### F1 — should fix: "window passed before import" is silent across a clock change

`due.py:37-45` `_passed_before_import` returns False whenever the cutoff lies after the next time change (`first < cutoff < last`). The comment says the checked offset must not be carried across a change. But the doubt is only one hour. The code drops the marker at any margin, also months after the cutoff.

Demo (synthetic, `event_time_line` with a checked clock):
- Recorded 2026-10-20 10:00+03:00, "huomenna", imported 2026-12-01: `(2026-10-21, computed from Recorded time) (window passed before import)`. Correct.
- Recorded 2026-10-24 10:00+03:00, "huomenna", imported 2026-12-01: `(2026-10-25, computed from Recorded time)`. No marker, five weeks after the window.
- Recorded 2026-10-22 10:00+03:00, "by Monday", imported 2027-02-01: `(2026-10-26, computed from Recorded time)`. No marker, three months after.

Every Todo whose window ends after the next change misses the marker: about one week before each change, twice a year, for weekday windows. docs/02 M4 asks to "mark ambiguous and missed-before-import deadlines". The known limits in docs/02 name only the unchecked clock (limit 4), not this. The day shown is right, so the gate rule "no silent wrong due dates" holds.
Test `tests/test_due.py:60` (`test_offset_at_a_clock_change_is_uncertain`) and mutant `due-carry-offset-across-change` (`scripts/mutation_check.py:214`) fix the present behaviour in place. They check a case one hour from the cutoff, where the doubt is real.
Fix proposal: mark the window as passed when the import is after the cutoff under both offsets (the standard one and the summer one). Show "(window may have passed before import)" only inside the one-hour band. Change the test and the mutant with it. Trade-off: none worth naming. Alternative: add it to the docs/02 known limits.

### F2 — should fix (test gap): the pass-only retry has no test for a labelled clip

Mutant `blocker-ignores-labelled` survives the full suite: `items.py:1002` without `or record["id"] in pass_skip`. The code is right today. But the only guard for this path has no test:
- `select_pending` (`items.py:707-709`) picks a marked `done` Record with `pass_only_blocker(record)`, without `pass_skip`.
- `_pass_only` then relies on `pass_only_blocker(record, run.pass_skip)` alone.
A Record gets the mark only while it is in scope, so it is not labelled then. It can become labelled later: the owner adds a read Record to `labels/excluded.txt`. With the mutant, the next `va items --pending` with both switches on sends its text in the Todo pass. ADR 0008 Q13 forbids that.
Fix proposal: a test with a marked `done` Record whose id is in `excluded.txt` (and one in `sample.jsonl`): `va items --pending` sends nothing and prints the "not in the Todo pass" skip. Optionally pass `pass_skip` into `select_pending`, so the Record is not listed at all.

### F3 — should fix (test gap): after a run-wide cloud failure, a marked Record would still send

Mutant `pass-only-ignores-cloud-down` survives the full suite: the `if run.cloud_down:` check in `_pass_only` (`items.py:1050`) is set to False. Then, in one `va items --pending` run, an attestation failure on Record A does not stop the pass-only retry of a marked Record B. B's text goes to the helper again after a failed attestation. T1 grilling Q5 says a failed attestation is not retried. `_ask_cloud` itself does not check `cloud_down`, so this line is the only guard on this path.
Fix proposal: a test with two Records in one run: a pending Record whose `notes2` send fails with exit 4 (attestation), then a marked `done` Record. Expect one send-log line, and the marked Record `pending` with "cloud down in this run; retry mark kept".

### F4 — should fix: `scripts/mutation_check.py` cannot run, and the Todo-pass mutants are not in it

- 5 of its 261 patterns are stale, so the script stops with "BAD MUTANT pattern(s), nothing was run": `log-any-root` and `log-any-repo` (found 2 times in `backup_log.py`), `tr-write-without-lock` (0 in `transcribe.py`), `items-local-flag-ignored` and `items-record-id-in-messages` (0 in `items.py`; the code now builds `try_cloud` and `messages` before the send). The two `items-*` rules are M4 send rules. I rewrote both for the present code (`local-flag-ignored`, `notes2-id-in-payload` below); both are killed. I did not check the three non-M4 rules again.
- The 23 T1 hand mutants (LOG 2026-12-11) and the T2 mutants are in LOG only, as M2 F8 found for `benchmark.py`. The next milestone run will not repeat them.
Fix proposal: fix the 5 patterns. Add the Todo-pass, re-run and lags mutants of this review (list below) to the script, with the three equivalent survivors marked as expected. Optionally make the script report a stale pattern and go on, so one stale line does not stop the whole check.

### F5 — note: `va score` cannot judge the 19-clip Holdout, and exits 0 then

`scoring.py:19` `GATE_CLIPS = 20`. `_extraction_mark` (`scoring.py:163`) returns `pass: null` for any other count; the Round 2 Holdout has 19 clips. `cmd_score` (`cli.py:684`) then exits 0 when there is no date flag. This is not a false OK: the report says `null`, and the ADR 0008 evidence comes from `scripts/todo_pass_trial.py lines`, not from `va score`. Do not read exit 0 of `va score` on Round 2 as a pass.

### F6 — note: what the planned re-score of the (ak) runs can show

`replay` and `lines` in `scripts/todo_pass_trial.py` score the saved Items as stored: `due` and the Summary line come from the code of the (ak) run. The soft-word rule acts only at build and display time (`due.py:52` compares with `spoken_window` again). A stored `due` stays in the re-score. So the re-score tests the noon rule through the scorer (`references`), but not the soft-word rule. The soft-word rule only removes Event times, so it cannot add a date flag. A 0 result is still valid evidence for the amendment. Write the limit in the LOG line of the re-score.

### F7 — note: smaller points

- `_todo_pass_skip` (`cli.py:412`) reads a missing labels folder or file as "no labelled clips". This is by design (docstring). If `labels/` were moved again (as for `labels/round-1/`), the labelled clips would come back into scope. The excluded-list copy of the 30 round-1 ids covers the present state.
- `cmd_items` exits 0 when the Todo pass "waits" (a local `notes2` fallback set the mark). The line says "todo pass not run: retry mark set", and the summary line does not count it. This matches the ADR 0006 local fallback, which also exits 0.
- `cloud-sends.jsonl` tells a `notes2` send from a pass send only by `model`. If the owner sets `cloud_model = "glm-5.3"`, the two lines look the same. A `chat` key would remove the doubt.
- The `lags` "imported to Items" lag uses the saved trial run's `created_at` (docs/02 Q8 says so). It measures the trial's timing, not the product's time from import to `va items`. Say so with the number.
- `lags-private-folder-off` survives: no test checks that `lags` refuses a trial folder that is not mode 700. The check is a privacy guard on input, not a send or data-loss rule.

## Mutant report

Counts: **173 mutants** in all. **New hand-listed mutants: 64, 58 killed, 6 survived.** Of the survivors, 3 are gaps (F2, F3, and `lags-private-folder-off` in F7) and 3 are equivalent (below). **Existing M4 mutants in `scripts/mutation_check.py`** (ids starting `items-`, `review-`, `show-`, `due-`, `cli-decide`): **109; 107 killed, 2 stale** (rewritten as new mutants and killed). No kill was by an import or syntax error. Every new mutant compiles.

Equivalent survivors, with the reason:
- `pending-marked-held-test`: `held_test` (the sample test ids, only with `--keep-unread-before`) is a subset of `pass_skip` whenever the pass is on. `_pass_only` then skips the Record with "not in the Todo pass". No send.
- `blocker-ignores-local`: a marked Record cannot be `items_local`. `records.py:223` refuses the pair, `local.py` drops the mark, `rerun_group` sorts `items_local` first, and `_pass_only` checks the group again under the lock.
- `scope-ignores-local`: `try_cloud` is False for an `items_local` Record, so `where` is local and no pass is sent. With an empty text the pass result is empty and nothing is sent. T1 found the same (LOG 2026-12-11).

### New mutants (applied diff, killing test)

`⏎` marks a line break; indentation after it is left out. "full suite" means the result was confirmed on the full suite.

- **cli-pass-ignores-switch** (cli.py): `todo_pass_on = route is not None and config.todo_pass` → `todo_pass_on = route is not None`. killed: test_cloud.CloudCliTests.test_a_cloud_run_prints_counts_and_never_text_or_key. Import or syntax: no.
- **cli-rerun-ignores-pass-switch** (cli.py): `    if not (config.cloud and config.todo_pass):` → `    if not config.cloud:`. killed: test_todo_rerun.RerunCliTests.test_the_run_needs_both_switches. Import or syntax: no.
- **cli-rerun-dry-run-off** (cli.py): `    if args.dry_run:⏎print("Todo-pass re-run, dry run` → `    if False:⏎print("Todo-pass re-run, dry run`. killed: test_todo_rerun.RerunCliTests.test_the_dry_run_lists_a_labelled_clip_as_labelled. Import or syntax: no.
- **cloud-todo-pass-default-on** (cloud.py): `    todo_pass: bool = False  #` → `    todo_pass: bool = True  #`. killed: test_cloud.CloudCliTests.test_a_cloud_run_prints_counts_and_never_text_or_key. Import or syntax: no.
- **skip-no-excluded** (cli.py): `        skip.update(sampling.read_excluded(archive))` → `        pass`. killed: test_todo_pass.PassCliTests.test_a_record_in_the_labels_sample_or_excluded_list_gets_no_pass. Import or syntax: no.
- **skip-no-sample** (cli.py): `            skip.update(ids)` → `            pass`. killed: test_todo_pass.PassCliTests.test_a_record_in_the_labels_sample_or_excluded_list_gets_no_pass. Import or syntax: no.
- **scope-ignores-labelled** (items.py): `if processing.get("items_local") or record["id"] in run.pass_skip:` → `if processing.get("items_local"):`. killed: test_todo_pass.PassScopeTests.test_a_labelled_clip_gets_no_pass_and_no_mark. Import or syntax: no.
- **rerun-ignores-labelled** (items.py): `    if record["id"] in pass_skip:⏎return "labelled"` → `    if False:⏎return "labelled"`. killed: test_todo_rerun.GroupTests.test_each_record_is_in_one_group_by_the_first_matching_rule. Import or syntax: no.
- **blocker-ignores-labelled** (items.py): `if record["processing"].get("items_local") or record["id"] in pass_skip:` → `if record["processing"].get("items_local"):`. SURVIVED; full suite: -. Import or syntax: no.
- **pending-marked-held-test** (items.py): `and processing.get("todo_pass") == "retry" and record["id"] not in held_test \` → `and processing.get("todo_pass") == "retry" \`. SURVIVED; full suite: -. Import or syntax: no.
- **pending-held-test** (items.py): `            if record["id"] in held_test:⏎continue` → `            if False:⏎continue`. killed: test_items.CliTests.test_batch_keeps_a_new_explicitly_sampled_test_record. Import or syntax: no.
- **cloud-only-test-sample** (cli.py): `        if args.ids[0] in _items_test_sample(archive):` → `        if False:`. killed: test_cloud.CloudCliTests.test_cloud_only_refuses_a_record_in_the_test_sample. Import or syntax: no.
- **blocker-ignores-decided** (items.py): `    if _decided(record):⏎return "an Item has a decision; Items kept"⏎if record["processing"]` → `    if False:⏎return "an Item has a decision; Items kept"⏎if record["processing"]`. killed: test_todo_pass.PassRetryTests.test_pending_leaves_out_a_marked_record_with_a_decided_item_or_a_newer_transcription. Import or syntax: no.
- **blocker-ignores-local** (items.py): `if record["processing"].get("items_local") or record["id"] in pass_skip:` → `if record["id"] in pass_skip:`. SURVIVED; full suite: -. Import or syntax: no.
- **blocker-ignores-where** (items.py): `    if run.get("where") != "cloud" and not no_model:` → `    if False:`. killed: test_todo_rerun.AddOnlyTests.test_the_pass_only_blocker_lets_an_empty_run_through_only_with_an_empty_text. Import or syntax: no.
- **blocker-ignores-transcription** (items.py): `    if run.get("transcription_id") != entry["id"]:⏎return "a newer Transcription; run --again` → `    if False:⏎return "a newer Transcription; run --again`. killed: test_todo_pass.PassRetryTests.test_pending_leaves_out_a_marked_record_with_a_decided_item_or_a_newer_transcription. Import or syntax: no.
- **rerun-ignores-decided** (items.py): `    if _decided(record):⏎return "decided"` → `    if False:⏎return "decided"`. killed: test_todo_rerun.AddOnlyTests.test_a_record_that_changed_after_the_plan_is_not_sent. Import or syntax: no.
- **rerun-ignores-local** (items.py): `    if processing.get("items_local"):⏎return "items_local"` → `    if False:⏎return "items_local"`. killed: test_todo_rerun.GroupTests.test_each_record_is_in_one_group_by_the_first_matching_rule. Import or syntax: no.
- **pass-after-local-answer** (items.py): `        elif where == "cloud":  # never after a local answer` → `        else:  # never after a local answer`. killed: test_todo_pass.PassRunTests.test_a_local_answer_gets_no_pass_and_the_mark. Import or syntax: no.
- **scope-ignores-local** (items.py): `if processing.get("items_local") or record["id"] in run.pass_skip:` → `if record["id"] in run.pass_skip:`. SURVIVED; full suite: -. Import or syntax: no.
- **local-keeps-retry-mark** (local.py): `                processing.pop("todo_pass", None)  # a local` → `                pass  # a local`. killed: test_todo_pass.MarkRecordTests.test_va_local_clears_the_mark. Import or syntax: no.
- **scope-every-done-record** (items.py): `    return run.pass_route is not None and (processing.get("items") == "pending" or run.rerun)` → `    return run.pass_route is not None`. killed: test_todo_pass.PassScopeTests.test_a_retry_cloud_record_from_before_the_switch_gets_notes2_only. Import or syntax: no.
- **run-items-no-prompt-check** (items.py): `        todo_pass_mod.check_prompt()  # before the first Record` → `        pass  # before the first Record`. killed: test_todo_pass.PassCliTests.test_a_changed_prompt_is_exit_2_with_no_send. Import or syntax: no.
- **rerun-no-prompt-check** (items.py): `    todo_pass_mod.check_prompt()  # before the first send` → `    pass`. killed: test_todo_rerun.RerunCliTests.test_a_changed_prompt_stops_the_run_before_any_send. Import or syntax: no.
- **prompt-check-any-sha** (todo_pass.py): `if prompt is None or prompt_sha256(prompt) != PROMPT_SHA256:` → `if prompt is None:`. killed: test_todo_pass.PassCliTests.test_a_changed_prompt_is_exit_2_with_no_send. Import or syntax: no.
- **pass-only-id-in-payload** (items.py): `        reply = _ask_cloud(run, rec_id, pass_messages(text, entries), run.pass_route, "Todo-pass")⏎if reply is None and not add_only:` → `        reply = _ask_cloud(run, rec_id, pass_messages(text + " " + rec_id, entries), run.pass_route, "Todo-pass")⏎if reply is None and not add_only:`. killed: test_todo_rerun.AddOnlyTests.test_the_pass_payload_holds_no_id_date_time_or_correction. Import or syntax: no.
- **one-pass-id-in-payload** (items.py): `            reply = _ask_cloud(run, rec_id, pass_messages(text, entries), run.pass_route, "Todo-pass")⏎if reply is None:⏎pass_failed` → `            reply = _ask_cloud(run, rec_id, pass_messages(text + " " + rec_id, entries), run.pass_route, "Todo-pass")⏎if reply is None:⏎pass_failed`. killed: test_todo_pass.PassRunTests.test_the_pass_payload_is_glm_5_3_low_and_holds_no_id_date_time_or_correction. Import or syntax: no.
- **notes2-id-in-payload (rewrite of items-record-id-in-messages)** (items.py): `            messages = build_messages(text, entries)` → `            messages = build_messages(text + " " + rec_id, entries)`. killed: test_cloud.CloudRunTests.test_the_messages_hold_no_record_id_date_time_file_name_correction_or_key. Import or syntax: no.
- **local-flag-ignored (rewrite of items-local-flag-ignored)** (items.py): `    try_cloud = cloud_on and not record["processing"].get("items_local")` → `    try_cloud = cloud_on`. killed: test_cloud.CloudRunTests.test_a_local_record_never_goes_to_the_cloud_and_is_done. Import or syntax: no.
- **pass-reads-correction** (items.py): `    return record["transcriptions"][-1] if record["transcriptions"] else None` → `    return (record["corrections"] or record["transcriptions"])[-1] if record["transcriptions"] else None`. killed; full suite: test_cloud.CloudRunTests.test_the_messages_hold_no_record_id_date_time_file_name_correction_or_key. Import or syntax: no.
- **pass-failure-not-run-wide** (items.py): `            run.cloud_down = True` → `            pass`. killed: test_todo_rerun.RerunCliTests.test_a_failure_is_exit_1. Import or syntax: no.
- **pass-only-ignores-cloud-down** (items.py): `    if run.cloud_down:⏎return Outcome(rec_id, "pending", "cloud down in this run; retry mark kept")` → `    if False:⏎return Outcome(rec_id, "pending", "cloud down in this run; retry mark kept")`. SURVIVED; full suite: -. Import or syntax: no.
- **rerun-ignores-cloud-down** (items.py): `    if run.cloud_down:⏎return Outcome(rec_id, "not sent"` → `    if False:⏎return Outcome(rec_id, "not sent"`. killed: test_todo_rerun.RerunCliTests.test_a_failure_is_exit_1. Import or syntax: no.
- **pass-uses-notes2-model** (cloud.py): `    return replace(notes_route, model=todo_pass.MODEL, reasoning=todo_pass.REASONING)` → `    return notes_route`. killed: test_todo_rerun.FullRerunTests.test_a_cloud_notes_record_gets_notes2_and_then_the_pass. Import or syntax: no.
- **rerun-local-fallback-guard-off** (items.py): `            if run.rerun:  # no local fallback` → `            if False:  # no local fallback`. killed: test_todo_rerun.FullRerunTests.test_a_failed_notes2_chat_keeps_the_record_byte_for_byte_and_never_asks_ollama. Import or syntax: no.
- **send-log-skipped** (cloud.py): `            append_send(self.log_path, line)` → `            pass`. killed: test_cloud.CloudRunTests.test_a_bad_answer_sends_only_this_record_local. Import or syntax: no.
- **merge-drops-baseline** (todo_pass.py): `    merged = list(baseline)` → `    merged = []`. killed; full suite: test_todo_rerun.FullRerunTests.test_a_cloud_notes_record_gets_notes2_and_then_the_pass. Import or syntax: no.
- **merge-compares-all-types** (todo_pass.py): `for item in merged if item["type"] == "todo"}` → `for item in merged}`. killed: test_todo_rerun.FullRerunTests.test_a_cloud_notes_record_gets_notes2_and_then_the_pass. Import or syntax: no.
- **merge-no-dedupe** (todo_pass.py): `        if key in seen:⏎continue` → `        if False:⏎continue`. killed: test_todo_rerun.FullRerunTests.test_a_cloud_notes_record_gets_notes2_and_then_the_pass. Import or syntax: no.
- **merge-id-restarts** (todo_pass.py): `    next_id = max((int(item["id"].removeprefix("it-")) for item in merged), default=0) + 1` → `    next_id = 1`. killed: test_todo_rerun.FullRerunTests.test_a_cloud_notes_record_gets_notes2_and_then_the_pass. Import or syntax: no.
- **keep-todos-not-literal** (todo_pass.py): `item["span"].strip() and item["span"] in text]` → `item["span"].strip()]`. killed: test_todo_rerun.FullRerunTests.test_a_cloud_notes_record_gets_notes2_and_then_the_pass. Import or syntax: no.
- **keep-todos-any-type** (todo_pass.py): `if item["type"] == "todo" and item["span"].strip()` → `if item["span"].strip()`. killed: test_todo_rerun.FullRerunTests.test_a_cloud_notes_record_gets_notes2_and_then_the_pass. Import or syntax: no.
- **add-only-failure-no-mark** (items.py): `            failed = True` → `            return Outcome(rec_id, "pending", "Items kept", todo_pass="failed")`. killed: test_todo_rerun.AddOnlyTests.test_a_failed_pass_keeps_the_items_and_sets_the_mark_for_va_items_pending. Import or syntax: no.
- **pass-only-no-run-recheck** (items.py): `        if why is None and (not same or current.get("items_run") != record.get("items_run")):` → `        if False:`. killed: test_todo_rerun.AddOnlyTests.test_a_change_during_the_send_drops_the_answer. Import or syntax: no.
- **pass-only-no-recheck** (items.py): `        if why:⏎return Outcome(rec_id, "pending", f"{why} (changed meanwhile)")` → `        if False:⏎return Outcome(rec_id, "pending", f"{why} (changed meanwhile)")`. killed: test_todo_rerun.AddOnlyTests.test_a_change_during_the_send_drops_the_answer. Import or syntax: no.
- **rerun-group-not-rechecked** (items.py): `    if now != group:` → `    if False:`. killed: test_todo_rerun.AddOnlyTests.test_a_record_that_changed_after_the_plan_is_not_sent. Import or syntax: no.
- **rerun-other-prompt-full** (items.py): `    return "other prompt"` → `    return RERUN_FULL`. killed: test_todo_rerun.GroupTests.test_each_record_is_in_one_group_by_the_first_matching_rule. Import or syntax: no.
- **retry-mark-never-set** (items.py): `        mark = in_scope and pass_info is None and not current["processing"].get("items_local")` → `        mark = False`. killed: test_todo_pass.PassRunTests.test_a_cloud_retry_of_a_local_answer_runs_both_chats_and_clears_the_mark. Import or syntax: no.
- **rerun-no-lock-recheck** (items.py): `        if (run.cloud_only or run.rerun) and (current["processing"].get("items_local")` → `        if False and (current["processing"].get("items_local")`. killed: test_todo_rerun.FullRerunTests.test_a_changed_items_run_during_the_send_drops_both_answers. Import or syntax: no.
- **rerun-no-pre-send-check** (items.py): `            if run.cloud_only or run.rerun:⏎# Check changes` → `            if False:⏎# Check changes`. killed: test_todo_rerun.FullRerunTests.test_a_record_set_local_before_the_notes2_send_is_not_sent. Import or syntax: no.
- **rerun-unclear-replaces-good** (items.py): `and (run.cloud_only or run.rerun or current_local)):` → `and (run.cloud_only or current_local)):`. killed: test_todo_rerun.FullRerunTests.test_an_unclear_notes2_answer_keeps_good_old_items_and_sends_no_pass. Import or syntax: no.
- **event-time-on-dismissed** (due.py): ` or item.get("decision") == "dismissed"` → (removed). killed: test_due.EventTimeTests.test_no_display_for_wrong_type_dismissal_uncertainty_or_invented_phrase. Import or syntax: no.
- **score-dates-exit-zero** (cli.py): `    return int(mark is False or (args.engine == "cloud" and report["unsupported_date_fields"] > 0))` → `    return int(mark is False)`. killed: test_scoring.Scoring.test_date_support_uses_only_item_span_and_covered_due_phrases. Import or syntax: no.
- **score-recall-60** (scoring.py): `passed = 10 * recall["typed_hits"] >= 7 * recall["labels"] and 2 * hits >= items` → `passed = 10 * recall["typed_hits"] >= 6 * recall["labels"] and 2 * hits >= items`. killed: test_scoring.Scoring.test_q17_uses_all_todos_when_explicit_todos_are_below_ten. Import or syntax: no.
- **score-no-precision** (scoring.py): `passed = 10 * recall["typed_hits"] >= 7 * recall["labels"] and 2 * hits >= items` → `passed = 10 * recall["typed_hits"] >= 7 * recall["labels"]`. killed: test_scoring.Scoring.test_wrong_type_and_low_precision_fail_independently. Import or syntax: no.
- **score-explicit-always** (scoring.py): `    explicit_only = explicit["labels"] >= 10` → `    explicit_only = True`. killed: test_scoring.Scoring.test_q17_uses_all_todos_when_explicit_todos_are_below_ten. Import or syntax: no.
- **score-stale-run-ok** (scoring.py): `    if run.get("transcription_id") != entry["id"]:⏎raise ScoringError("stale_items_run"` → `    if False:⏎raise ScoringError("stale_items_run"`. killed: test_scoring.Scoring.test_corrupt_missing_stale_or_wrong_run_never_returns_metrics. Import or syntax: no.
- **score-wrong-run-ok** (scoring.py): `        raise ScoringError("wrong_items_run", [rec_id])` → `        pass`. killed: test_scoring.Scoring.test_corrupt_missing_stale_or_wrong_run_never_returns_metrics. Import or syntax: no.
- **lags-trust-unchecked-clock** (scoring.py): `if (candidate is not None and time.get("recorded_at_status") == "clock-checked"` → `if (candidate is not None`. killed: test_scoring.Scoring.test_clock_offset_trust_conflicts_and_lag_aggregates. Import or syntax: no.
- **lags-last-import** (scoring.py): `    imported = _timestamp(record["sources"][0]["imported_at"])` → `    imported = _timestamp(record["sources"][-1]["imported_at"])`. killed: test_todo_pass_trial.ImportLags.test_cli_measures_only_test_records_using_the_saved_run. Import or syntax: no.
- **lags-no-manifest-check** (todo_pass_trial.py): `    manifest = _lag_input(folder / "manifest.json")⏎test_ids = labels.read_sample(store)["test"]⏎if test_ids != manifest["groups"]["test"]:` → `    manifest = _lag_input(folder / "manifest.json")⏎test_ids = labels.read_sample(store)["test"]⏎if False:`. killed; full suite: test_todo_pass_trial.ImportLags.test_refuses_a_mismatched_sample_or_incomplete_run. Import or syntax: no.
- **lags-no-pin-check** (todo_pass_trial.py): `        if (record["id"] != rec_id or run["transcription_id"]` → `        if False and (record["id"] != rec_id or run["transcription_id"]`. killed: test_todo_pass_trial.ImportLags.test_refuses_bad_run_metadata_without_echoing_it. Import or syntax: no.
- **lags-private-folder-off** (todo_pass_trial.py): `    _private_folder(folder)⏎manifest = _lag_input` → `    manifest = _lag_input`. SURVIVED; full suite: -. Import or syntax: no.
- **due-passed-flag-off** (due.py): `    if start and imported and _passed_before_import(day, phrase, start, imported):` → `    if False:`. killed: test_due.EventTimeTests.test_before_a_day_ends_at_its_start. Import or syntax: no.

### Existing mutants in scripts/mutation_check.py (diffs are in the script)

- items-cloud-default-on: killed, test_items.CliTests.test_a_record_that_stays_pending_gives_exit_1
- items-local-flag-ignored: STALE (0)
- items-local-flag-retry: killed, test_cloud.CloudRunTests.test_a_local_record_never_goes_to_the_cloud_and_is_done
- items-text-in-send-log: killed, test_todo_pass.PassRunTests.test_each_send_has_one_log_line_with_its_own_model_and_no_text
- items-record-id-in-messages: STALE (0)
- items-rerun-over-decided: killed, test_cloud.RetryCloudTests.test_a_retry_cloud_record_with_a_decided_item_is_skipped
- review-ignore-run: killed, test_review.StaleTests.test_a_new_items_run_makes_the_decision_stale
- review-ignore-type-span: killed, test_review.StaleTests.test_a_new_item_under_the_same_id_and_run_time_is_refused
- review-decide-twice: killed, test_review.StaleTests.test_a_decided_item_is_refused
- review-model-values-lost: killed, test_review.AgentTests.test_an_agent_decision_is_stored_logged_and_shown_as_the_agents
- review-by-always-owner: killed, test_review.DecideCliTests.test_accept_edit_dismiss_and_reopen_print_ids_and_no_text
- review-agent-reopens-owner: killed, test_review.AgentTests.test_an_agent_decision_is_stored_logged_and_shown_as_the_agents
- review-reopen-ignore-run: killed, test_review.AgentTests.test_reopen_refuses_an_open_item_and_an_old_run
- review-reopen-keeps-edit: killed, test_review.AgentTests.test_the_agent_reopens_its_own_decision_with_the_models_values
- review-undo-any-decided-at: killed, test_review.UndoTests.test_undo_of_the_same_decision_made_again_later_is_refused
- review-no-change-log: killed, test_review.ChangeLogTests.test_each_decision_adds_one_line_with_ids_and_no_text
- cli-decide-refusal-ok: killed, test_review.DecideCliTests.test_a_missing_item_is_refused
- show-agent-as-owner: killed, test_review.AgentTests.test_an_agent_decision_is_stored_logged_and_shown_as_the_agents
- due-take-model-value: killed, test_due.EventTimeBuildTests.test_model_due_field_cannot_replace_the_spoken_phrase
- due-allow-unsure: killed, test_due.EventTimeBuildTests.test_vague_or_uncertain_todo_has_no_due_field
- due-allow-non-todo: killed, test_due.EventTimeBuildTests.test_vague_or_uncertain_todo_has_no_due_field
- due-skip-summary-reference-check: killed, test_due.NoonFractionTests.test_a_fraction_of_noon_or_midnight_is_its_own_time
- due-allow-changed-phrase: killed, test_due.EventTimeTests.test_no_display_for_wrong_type_dismissal_uncertainty_or_invented_phrase
- due-allow-unchecked-clock: killed, test_due.EventTimeTests.test_computed_friday_requires_a_checked_clock_with_an_offset
- due-allow-conflicting-clock: killed, test_due.EventTimeTests.test_computed_friday_requires_a_checked_clock_with_an_offset
- due-allow-offset-free-clock: killed, test_due.EventTimeTests.test_computed_friday_requires_a_checked_clock_with_an_offset
- due-use-imported-time: killed, test_due.EventTimeTests.test_before_a_day_ends_at_its_start
- due-omit-computed-basis: killed, test_due.EventTimeTests.test_computed_friday_requires_a_checked_clock_with_an_offset
- due-resolve-same-weekday: killed, test_due.EventTimeTests.test_same_weekday_and_long_window_stay_as_said
- due-resolve-on-weekday: killed, test_due.EventTimeTests.test_same_weekday_and_long_window_stay_as_said
- due-resolve-slash-date: killed, test_due.EventTimeTests.test_same_weekday_and_long_window_stay_as_said
- due-end-before-at-midnight-next-day: killed, test_due.EventTimeTests.test_before_a_day_ends_at_its_start
- due-end-by-at-midnight-same-day: killed, test_due.EventTimeTests.test_late_check_respects_offset_and_full_day
- due-use-import-offset: killed, test_due.EventTimeTests.test_late_check_respects_offset_and_full_day
- due-carry-offset-across-change: killed, test_due.EventTimeTests.test_offset_at_a_clock_change_is_uncertain
- due-invent-window-for-vague-span: killed, test_todo_pass_trial.RunAndReplay.test_lines_count_each_rule_and_class_by_hand
- due-allow-conditional-span: killed, test_due.EventTimeTests.test_phrase_must_describe_a_single_fixed_window
- due-allow-approximate-span: killed, test_due.EventTimeTests.test_phrase_must_describe_a_single_fixed_window
- due-score-ignore-relation: killed, test_scoring.DateFaults.test_counts_summary_and_due_independently
- due-score-join-separate-date-and-time: killed, test_due.EventTimeBuildTests.test_date_faults_drop_the_summary_and_keep_the_todo
- due-score-ignore-summary: killed, test_scoring.DateFaults.test_counts_summary_and_due_independently
- due-score-ignore-field: killed, test_scoring.DateFaults.test_counts_summary_and_due_independently
- due-score-accept-unrecognized-field: killed, test_scoring.DateFaults.test_counts_summary_and_due_independently
- due-allow-soft-wording: killed, test_due.SoftWordTests.test_only_a_time_makes_by_english_beside_a_czech_participle
- due-soft-no-nfc: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-unsure-no-nfc: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-might: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-could: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-should: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-would: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-probably: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-oughta: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-d: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-ought-to: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-hope-to: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-may: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-capital-may: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-block-month-may: killed, test_due.SoftWordTests.test_firm_wording_keeps_its_event_time
- due-soft-allow-pitaisi: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-short-pitas: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-block-pitaa: killed, test_due.SoftWordTests.test_firm_wording_keeps_its_event_time
- due-soft-allow-voisi: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-block-voissa: killed, test_due.SoftWordTests.test_firm_wording_keeps_its_event_time
- due-soft-allow-short-saattas: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-haluaisi: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-haluis: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-kannattaisi: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-block-kannattaa: killed, test_due.SoftWordTests.test_firm_wording_keeps_its_event_time
- due-soft-allow-tahtoisin: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-taitaisi: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-front-harmony: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-spoken-1pl: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-voisiksa: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-no-clitics: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-passive-conditional: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-short-passive: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-saattaa: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-saattoi: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-saattanut: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-taitaa: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-taisi: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-varmaan: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-short-varmaa: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-block-varmasti: killed, test_due.SoftWordTests.test_firm_wording_keeps_its_event_time
- due-soft-allow-luultavasti: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-vaikka: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-kai: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-block-name-kai: killed, test_due.SoftWordTests.test_firm_wording_keeps_its_event_time
- due-soft-allow-ehka-clitics: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-olisi-hyva: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-ois-hyva: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-czech-bych: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-bylo-by-dobre: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-snad: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-asi: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-nejspis: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-czech: killed, test_due.SoftWordTests.test_only_a_time_makes_by_english_beside_a_czech_participle
- due-soft-czech-one-part-enough: killed, test_due.SoftWordTests.test_firm_wording_keeps_its_event_time
- due-soft-allow-mohl: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-mel: killed, test_due.SoftWordTests.test_only_a_time_makes_by_english_beside_a_czech_participle
- due-soft-allow-chtel: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-rad: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-allow-kdyby: killed, test_due.SoftWordTests.test_soft_wording_has_no_event_time
- due-soft-block-english-by: killed, test_due.SoftWordTests.test_firm_wording_keeps_its_event_time
- due-soft-english-by-anywhere: killed, test_due.SoftWordTests.test_only_a_time_makes_by_english_beside_a_czech_participle
- due-noon-fraction-is-noon: killed, test_due.NoonFractionTests.test_a_fraction_of_noon_or_midnight_is_its_own_time
- due-noon-hyphen-is-noon: killed, test_due.NoonFractionTests.test_a_fraction_of_noon_or_midnight_is_its_own_time
- due-midnight-to-is-noon-to: killed, test_due.NoonFractionTests.test_noon_and_midnight_fractions_have_their_clock_values
- due-midnight-is-hour-twelve: killed, test_due.NoonFractionTests.test_noon_and_midnight_fractions_have_their_clock_values

## Checked, no finding

- **Switches.** The Todo pass needs `cloud = true` and `todo_pass = true` (`cli.py:458`, `items.py:896`, `cli.py:541`). No flag turns either on. With the cloud off there is no route, so `_one` and `_pass_only` send nothing. The dry run of `--todo-rerun` sends and writes nothing.
- **Labelled clips.** `_todo_pass_skip` joins `labels/sample.jsonl` and `labels/excluded.txt`. `_in_scope`, `rerun_group` and `pass_only_blocker` each refuse them. `--cloud-only` refuses a test-sample Record. (Gap F2 is a test gap only.)
- **Decided Items and lost Items.** A re-run, a retry and the add-only pass refuse a Record with a decided Item, before the send and again under the lock. `merge_todos` keeps every baseline Item and gives added Todos new ids after the highest one. A failed pass keeps the `notes2` Items and sets the mark; the re-run sets the mark on an add-only failure. Writes are atomic under the lock after a fresh read.
- **What is sent.** `pass_messages` holds the frozen prompt, the Name list block and the newest Transcription only: no Record id, date, file name or Correction. The prompt SHA-256 guard runs before the first send in `va items` and in the re-run, and also in the dry run. The pass route keeps the key, helper and send log and changes only model and reasoning. Each attempt writes one send-log line, also on failure or interrupt.
- **Local and retry Records.** No pass after a local answer (H6) and none on an `items_local` Record; `va local` drops the mark; the re-run has no local fallback (two guards).
- **Event time.** Only an open, sure Todo shows an Event time. The phrase is compared with `spoken_window` of the Span each time, so stored values from before the soft-word fix stay hidden. A computed day needs a checked clock with an offset and no conflict. The noon and midnight fraction rule holds in build and score. The planted-fault tests in `tests/test_due.py` and `tests/test_scoring.py` cover each rule; the mutants above kill on them.
- **`va score`.** A stale, wrong or reviewed run gives an error and no metrics. Date flags give exit 1 for the cloud engine. The mark needs 70% typed recall and 50% precision, with the all-Todo fallback below 10 explicit Labels.
- **`lags`.** It checks the test ids against the trial's `manifest.json`, the pins of each saved run, and uses the first Import occurrence and only a checked, non-conflicting Recorded time. Output holds counts, median and maximum only; errors are fixed texts.
- **Docs.** AGENTS.md names the Todo pass as the second allowed remote call. README and docs/03 describe the switch, the mark and the provenance key. No drift found in the parts read.

## Could not check

- The Node helper `node/privatemode/send_one.mjs`, Privatemode attestation and the real send path. Tests use fakes of the helper.
- Real data: the Holdout lag measurement, the re-score of the (ak) runs, the T2 dry-run counts and the state of the real `labels/` folder. These need the owner's approval and are not part of this review.
- The real-ASR tests (skipped on purpose, see Method). Windows (lock, paths) and the GUI script.
- ADR 0005 in full (147 kB): I read the (u) Q7-Q8 and second-holdout parts that M4 uses, not every amendment.
- The three non-M4 stale mutants in F4, and the existing non-M4 mutants of `scripts/mutation_check.py`.
- The `run`, `replay`, `vote` and `lines` trial commands beyond what F6 says.
- Deliver items that the close rule of 2026-12-13 moves to after the pilot review (`tasks.md` export as a product, `.ics`, `sync`, handoff states).
