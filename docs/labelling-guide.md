# Labelling guide (one page)

For the labelled test in ADR 0005 (amendment 2026-11-21). You label 30 clips. Use `va label` (not built yet). All examples here are made up.

**Status: draft for the owner's review.** The rules marked (draft) are my wording, not yet confirmed by the owner.

**Since ADR 0005 (t) and (u) (2026-12-04), the owner does not label.** The agent labels from text: see "Text labels by the agent" below. The audio sections after it are parked.

## Text labels by the agent (ADR 0005 (u))

**Status: APPROVED by the owner on 2026-12-04 ("Yes"), with the four agent choices in LOG 2026-12-04.** Each reading run still needs its own approval. Written from GLOSSARY.md and this guide only, never from real text. All examples are made up.

**ADR 0005 (w) is a DRAFT (2026-12-07).** Each rule marked "(draft, (w))" is not approved yet. Do not label with these rules before the owner approves (w).

### Before a reading run

- The owner approves each reading run in chat (AGENTS.md). Text stays in the session. It never goes into the repo, LOG, HANDOFF, memory, chat narration or another LLM. Chat names ids and counts only.
- Read the latest Transcription of the Record: the text `va items` reads (ADR 0006). Do not read a Correction, the audio, an Item, an `items_run` or the `notes2` prompt for these Records.
- Label each clip completely before you go to the next one. Do not come back to change a label after the next clip: a change needs a LOG line.
- After the freeze (SHA-256 in LOG), a change to a test label needs the owner's approval and a LOG line.

### Per clip

- **no items**: the text holds no Memory, Todo or Memo. Singing, play talk and noise are "no items".
- **skipped**: the count of places where you cannot tell what was said (misheard or broken words). Such a place gets no label. A clip that is wholly garbled is "no items" with skipped 1 or more.

### Per label

| Field | What to write |
|---|---|
| **type** | `memory`, `todo` or `memo` (GLOSSARY) |
| **span** | The exact Transcription text: copy it, do not fix it. The shortest piece that holds the whole item, usually one or two sentences. |
| **due** | Todo only: the words for when, exactly as in the text ("huomenna"). Never a computed date. Empty when no time is said; "joskus" (sometime) is not a time. The due phrase can stand outside the span (draft, (w) Q12). |
| **explicit** | Todo only: `explicit` or `vague` (below). |

### Rules

- **Memory**: a short account of something that happened. One account is one Memory, however many sentences it has. A child note is a Memory.
- **Todo**: something the speaker intends or must do later. A request to the speaker is a Todo. A present action ("now I put the cup here") or a wish of the moment is not a Todo.
- **Memo**: a thought, an idea or a note the speaker wants to keep.
- **explicit**: a clear commitment or request ("I will call", "please buy"). **vague**: an intention without a commitment ("I should sometime ...").
- One clip can hold several labels, of different types. One thing said twice is one label: use the clearest statement. Two different things are two labels.
- A list is several things: "buy milk, bread and socks" is three Todos, one label each (ADR 0005 (v) Q16).
- Talk the speaker marks as not to keep ("never mind, I don't want to remember this") gets no label: a Memo is a note the speaker wants to keep (ADR 0005 (v) Q19).
- (draft, (w) Q10) A plan for the family or the child that the speaker will carry out is a Todo ("I take the child to swimming tomorrow").
- (draft, (w) Q11) An appointment of the speaker is a Todo. Its time words are the due phrase.
- Label what the text says. Do not repair a misheard word in your head to make an item. When you are not sure the words mean an item, give no label.
- (draft, (w) Q2) A place with a garbled word is readable when the item still holds with that word treated as unknown. Then label it; the span keeps the garbled word. When the item does not hold without the word, the place is skipped and gets no label.
- (draft, (w) Q14) A misspelt word that is clearly the same word is not a repair: label it, and copy the span as it is. To read a different word in its place is a repair: no label.

### Explicit or vague, by the verb (ADR 0005 (v) Q21, (w) Q1, Q9, Q13)

(draft, (w) Q1) A Todo is `explicit` only when it has a signal from the explicit row and no softener. Every other Todo is `vague`. A verb that is in neither row is vague (draft, (w) Q9).

| Words (made up) | Value |
|---|---|
| "pitää / täytyy / on pakko / joutua" + verb (must; "joutua" is draft, (w) Q9), "muista ..." (remember to), "aion / ostan / soitan" (will), "haluan" + verb (I want to), a request ("voitko ...") | explicit |
| "pitäisi / pitäis / kannattaisi" (should), "haluaisin" (would like), "voisi" (could), "ehkä" (maybe), a list of nouns with no verb | vague |

(draft, (w) Q1) In a Todo, a first-person present verb ("soitan", "vien") is "will", so explicit. This rule sets the value only. It does not make a present action a Todo: "nyt laitan kupin tähän" is still no label. A plain imperative ("osta", "soita") is a request, so explicit.

(draft, (w) Q13) Softeners, a closed list: "vaikka", "ehkä", "varmaan / varmaankin", "jos haluat / jos ehdit", "ajattelin että / mietin että", and a question form. A softener makes the Todo vague, also next to a must-verb. Degree words and time words ("vähän", "ainakin", "nopeasti") are not softeners.

**Open question for the owner ((w), not decided).** A request in question form ("voitko ostaa maitoa?") is in the explicit row above, but a question form is also a softener (Q13). Reading A: a request in question form stays explicit; the question-form softener covers other questions ("pitäiskö ostaa maitoa?"). Reading B: each question form is vague, also "voitko ...". Until the owner decides, the explicit row stays as approved in (v).

### Due phrase (ADR 0005 (v) Q22)

A due phrase is any words that fix a time window: a day, a date or a clock time ("huomenna", "perjantaina", "kolmelta"), or a week, a month, a season or a year ("ensi viikolla", "joulukuussa", "ennen joulua", "tänä vuonna"). Words with no fixed window are no due phrase: "joskus", "jossain vaiheessa", "pian", "myöhemmin".

(draft, (w) Q12) The due phrase can stand outside the span. Use the nearest time words that fix the window of this Todo.

### When unsure

Choose `vague` over `explicit`. Choose `memo` over `todo` when no later action is said. Choose no label over a guess, and count it under skipped when the cause is garbled text. (draft, (w) Q2) A garbled word alone does not make a place skipped: first test if the item holds with the word as unknown.

### Examples (made up)

| Text | type | span | due | explicit |
|---|---|---|---|---|
| "muista ostaa maitoa huomenna" | todo | muista ostaa maitoa huomenna | huomenna | explicit |
| "pitäis joskus soittaa mummolle" | todo | pitäis joskus soittaa mummolle | | vague |
| "tänään puistossa se kiipes ekan kerran ylös asti" | memory | the whole sentence | | |
| "idea: kirjahylly eteiseen" | memo | idea: kirjahylly eteiseen | | |
| "nyt laitan kupin tähän" | (no label: present action) | | | |
| "osta maitoa, leipää" | todo + todo | osta maitoa / leipää | | explicit |
| "huom huom kalppa sotki" | (no label: garbled; skipped 1) | | | |
| (draft, (w)) "joudun viemään auton huoltoon" | todo | joudun viemään auton huoltoon | | explicit |
| (draft, (w)) "ajattelin että soitan mummolle huomenna" | todo | ajattelin että soitan mummolle huomenna | huomenna | vague (softener) |
| (draft, (w)) "pitää nopeasti käydä kaupassa" | todo | pitää nopeasti käydä kaupassa | | explicit ("nopeasti" is no softener) |
| (draft, (w)) "vien lapsen huomenna uimaan" | todo | vien lapsen huomenna uimaan | huomenna | explicit |
| (draft, (w)) "pitää mennä hammaslääkäriin torstaina" | todo | pitää mennä hammaslääkäriin torstaina | torstaina | explicit |
| (draft, (w)) "perjantaina on synttärit. muista ostaa kakku" | todo | muista ostaa kakku | perjantaina | explicit |
| (draft, (w)) "muista soittaa kalppa mummolle" | todo | muista soittaa kalppa mummolle | | explicit (item holds without "kalppa") |
| (draft, (w)) "muista ostaa kalppa huomenna" | (no label: what to buy is unknown; skipped 1) | | | |
| (draft, (w)) "muista ostaa maitpa" | todo | muista ostaa maitpa | | explicit (misspelt "maitoa") |

## Audio labels by the owner (parked)

### Before you start

- Label from the **audio**. Do not read the transcript first. The transcript is what the tools are tested against.
- Work in short sessions. The page shows the next clip and remembers where you stopped. Each Save is permanent; you can reopen a clip and change or delete a Label later.
- Do not guess a date. Write only what you hear.

### Per clip (four fields)

1. **scene**: `solo` if only you speak. `family` if someone else speaks, a child included.
2. **language**: the language really spoken: `fi`, `cs` or `mixed`.
3. **no items**: tick it when the clip holds no task, thought or child note. Baby talk, singing and noise are "no items".
4. **cannot judge**: tick it, with a reason, when you cannot tell what was said. The clip leaves the scores. The page counts these clips.

### Per Label

| Field | What to write |
|---|---|
| **type** | `task`, `thought` or `child note` |
| **who** | `me`, `other` or `unclear`: who said it |
| **start, end** | Use "mark time". Not needed on a clip up to 15 s: the whole clip counts. |
| **Event time** | The words for when, as said: "huomenna", "ensi viikolla". Never write a computed date. Empty if none was said. |
| **explicit or vague** | explicit: a clear commitment or request. vague: an idea. |
| **key words** | 1 or 2 content words, as said, 5 letters or more. No names, no numbers. |
| **tag** | child notes only: food, sleep, mood, kindergarten, health, words and skills, funny, other. Tick "milestone" for a first. |

### Rules

- **Task**: an explicit commitment or request. "I will call", "please buy". A request from someone else to you is a task with `who=other`.
- **Thought**: a vague idea or wish, with no commitment. A thought is not a weaker task. You may promote it later.
- **Child note**: an adult says something about the child, or repeats the child's words. Raw child speech that nobody comments on gets no Label.
- One clip can hold several Labels, of different types.
- (draft) One thing said twice is one Label. Two different things are two Labels.
- Key word: pick the word that you would search for. Use the form you hear ("maitoa", not "maito"). The tool compares the first 5 letters.

### Examples (made up)

| You hear | type | who | Event time | explicit or vague | key words | tag |
|---|---|---|---|---|---|---|
| "Muista ostaa maitoa huomenna." | task | me | huomenna | explicit | maitoa | |
| "Pitäisi joskus miettiä uusi sohva." | thought | me | | vague | sohva | |
| "Musím zítra zavolat doktorovi." | task | me | zítra | explicit | zavolat, doktorovi | |
| Wife: "Voitko hakea lapsen kolmelta?" | task | other | kolmelta | explicit | hakea | |
| "Tänään hän sanoi ensimmäisen kerran koira." | child note | me | | | koira | words and skills, milestone |
| You sing and the child babbles. | no items | | | | | |

### When unsure

(draft) Choose `thought` over `task`, and `unclear` over a guess for `who`. The scores report `unclear` separately. Do not stop to decide the perfect rule.
