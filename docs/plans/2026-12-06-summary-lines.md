# Plan: Summary lines tab in the Windows app

Status: **APPROVED** 2026-12-06 (owner, grilling session Q1-Q15). One PR per slice. Push only on owner approval. Tests use fictional data.

| Slice | Content | Model |
|---|---|---|
| L1 | `va lines`: read-only, one call, tab-separated rows of all Items; Stale; tests | Opus 5.5, medium |
| L2 | "Summary lines" tab in `scripts/voice-archive-gui.ps1`; Windows smoke test | Opus 5.5, medium |

## Decisions

- Q1: open, accepted and edited Items show; dismissed Items are hidden unless "Show dismissed" is on. The decision is a column.
- Q2: one dated list with Todo, Memo and Memory checkboxes (all on), and a sortable Type column. No grouped sections.
- Q3: a second tab "Summary lines" next to "Recordings"; it reuses the right-hand detail pane.
- Q4: the date column is Recorded time (candidate), sorted with the stored UTC offsets like the library. Event time is out of v1.
- Q5: an Item of a Record with no Recorded time shows an empty date and sorts last in both directions.
- Q6: the detail pane shows the Summary line, Span, type, decision, flags and "Span at m:ss-m:ss". "Play" opens the whole clip (`va path`); the owner seeks by hand. A clip cut to the Span is out of v1.
- Q7: "Show Recording" switches to the Recordings tab and selects the source Record.
- Q8: the data comes from one new read-only command, `va lines`. It writes nothing.
- Q9: columns Summary line, Type, Recorded time, Decision, Flags. Flags: `unsure`, `scene`, `no line`, `stale`.
- Q10: an Item with `summary` null shows its Span in quotes in the Summary line column and `no line` in Flags.
- Q11: Stale (GLOSSARY): an open Item whose `items_run.transcription_id` is not the Record's newest text version. Accepted and edited Items are never Stale.
- Q12: search matches the Summary line, Span, type and the Record's topics, case-insensitive.
- Q13: the tab is read-only; no Accept, Edit or Dismiss. Decisions stay with `va decide`.
- Q14: an edited Item shows its current line and type; the detail pane shows the model's line as "Model's line: ...".

## L1

- Output: one header line, then one row per Item: Record id, Item id, type, Summary line, Span, start, end, Recorded time, decision, flags, topics, model's line (edited only). Tabs and newlines inside text are escaped so one Item is one row.
- Records without `items_run` give no rows. Unclear Records give no rows.
- Tests: dismissed Items are present and marked; `no line`; Stale for an open Item only; edited Item has the current line and the model's line; undated Record; escaping; `va lines` writes nothing (Archive files unchanged).
- The agent never runs `va lines` on the real Archive: the output holds Summary lines and Spans.

## L2

- Load with one `va lines` call when the tab opens and after an action that changes Items.
- Sort, filter and search in PowerShell, as in the library.
- Owner check on Windows with fictional Records: filters, dismissed toggle, sort both ways with undated rows last, search on Span, Play, Show Recording.
