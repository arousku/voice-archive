# Labelling guide (one page)

For the labelled test in ADR 0005 (amendment 2026-11-21). You label 30 clips. Use `va label` (not built yet). All examples here are made up.

**Status: draft for the owner's review.** The rules marked (draft) are my wording, not yet confirmed by the owner.

## Before you start

- Label from the **audio**. Do not read the transcript first. The transcript is what the tools are tested against.
- Work in short sessions. The page shows the next clip and remembers where you stopped. Each Save is permanent; you can reopen a clip and change or delete a Label later.
- Do not guess a date. Write only what you hear.

## Per clip (four fields)

1. **scene**: `solo` if only you speak. `family` if someone else speaks, a child included.
2. **language**: the language really spoken: `fi`, `cs` or `mixed`.
3. **no items**: tick it when the clip holds no task, thought or child note. Baby talk, singing and noise are "no items".
4. **cannot judge**: tick it, with a reason, when you cannot tell what was said. The clip leaves the scores. The page counts these clips.

## Per Label

| Field | What to write |
|---|---|
| **type** | `task`, `thought` or `child note` |
| **who** | `me`, `other` or `unclear`: who said it |
| **start, end** | Use "mark time". Not needed on a clip up to 15 s: the whole clip counts. |
| **Event time** | The words for when, as said: "huomenna", "ensi viikolla". Never write a computed date. Empty if none was said. |
| **explicit or vague** | explicit: a clear commitment or request. vague: an idea. |
| **key words** | 1 or 2 content words, as said, 5 letters or more. No names, no numbers. |
| **tag** | child notes only: food, sleep, mood, kindergarten, health, words and skills, funny, other. Tick "milestone" for a first. |

## Rules

- **Task**: an explicit commitment or request. "I will call", "please buy". A request from someone else to you is a task with `who=other`.
- **Thought**: a vague idea or wish, with no commitment. A thought is not a weaker task. You may promote it later.
- **Child note**: an adult says something about the child, or repeats the child's words. Raw child speech that nobody comments on gets no Label.
- One clip can hold several Labels, of different types.
- (draft) One thing said twice is one Label. Two different things are two Labels.
- Key word: pick the word that you would search for. Use the form you hear ("maitoa", not "maito"). The tool compares the first 5 letters.

## Examples (made up)

| You hear | type | who | Event time | explicit or vague | key words | tag |
|---|---|---|---|---|---|---|
| "Muista ostaa maitoa huomenna." | task | me | huomenna | explicit | maitoa | |
| "Pitäisi joskus miettiä uusi sohva." | thought | me | | vague | sohva | |
| "Musím zítra zavolat doktorovi." | task | me | zítra | explicit | zavolat, doktorovi | |
| Wife: "Voitko hakea lapsen kolmelta?" | task | other | kolmelta | explicit | hakea | |
| "Tänään hän sanoi ensimmäisen kerran koira." | child note | me | | | koira | words and skills, milestone |
| You sing and the child babbles. | no items | | | | | |

## When unsure

(draft) Choose `thought` over `task`, and `unclear` over a guess for `who`. The scores report `unclear` separately. Do not stop to decide the perfect rule.
