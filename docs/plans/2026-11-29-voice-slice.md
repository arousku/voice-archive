# Plan: voice slice (ADR 0005 amendment 2026-11-29, voice)

Status: **approved by the owner on 2026-11-30**, with both points below ("Grandma" by meaning, proper-noun Q9 changed; the stems left out). Build model: Sonnet 5.5, medium effort.

## Files

| File | Change |
|---|---|
| `scripts/summary_trial.py` | prompt `notes`, family-word guard, two-prompt run, module docstring |
| `tests/test_summary_trial.py` | new tests, fictional text, expected values by hand |
| `docs/LOG.md`, `HANDOFF.md` | slice entry |

No new module. `GLOSSARY.md` and the ADR are already updated.

## Behaviour changes

1. **Prompt `notes`.** A new entry in `PROMPTS`: `grouped` with two `assert`ed replacements (text below). The default stays `a2b`; `a2b` and `grouped` do not change.
2. **Family-word guard.** An English family word in a summary or gist line needs a form of the same family member in the Span (gist: the text). If not: `family word wife is not in the span`, and the line is dropped. It applies to **every** prompt and to plain runs too, and it stays also if `notes` fails.
3. **This changes proper-noun Q9 (2026-11-28); approve it knowingly.** Q9 allowed a mapping to English forms "only if the model keeps translating". A capital family word ("Grandma") is now checked by meaning, not as a name. So "Grandma" passes when the text says `mummi`, and is still flagged when the text has no grandmother word. (In one agent run on fictional text, the model translated `mummi` in both arms.)
4. **Two-prompt run.** `--prompt grouped,notes`. Stdout: ids and counts only. Lines (dropped ones marked), Spans and guard messages go to a new mode-600 file in `<State root>/summary-trials/`. An Ollama error body is not printed. With `--name-list` or `--numbers` it is refused. A run with one prompt works as today.
5. **Counts per clip and prompt, and totals:** items by type, span not in text, summaries dropped, gist dropped, family words flagged, other names flagged, voice lines, unclear.
6. **Voice line:** a gist or summary line (dropped ones too) with the whole word `I`, or `we` or `the speaker` in any case. `my`, `our` and `us` do not count (the rule names only these three).

## Exact prompt text

Replacement 1 (gist). Old:

```
First write "gist": one line in English that says what the recording is about. Use only what the text says.
```

New:

```
First write "gist": one line in English that lists one to five topics of the recording, separated by commas. A topic
is a thing, a place, an activity or a person, in one to three words. Write the topics in lower case; a name keeps
its capital. Use only topics that the text mentions.
```

Replacement 2 (rule 2). Old:

```
2. "summary" is one line in English. It holds only facts that are in the span. Write names as they are in the
   span. Do not add a name, a date, a number, a time or a deadline that is not in the span.
```

New:

```
2. "summary" is one short note in English with no subject, like a diary entry: begin with the verb or the thing.
   When the text says that another person did something, begin with that person. Refer to a person with the text's
   own word for them: a name exactly as it is in the span, a family word in English. Where you would write "he" or
   "she", repeat that word. With no such word, leave the person out. Say who did something only when the text says
   who. Join a place or a reason to an event only when the text joins them. It holds only facts that are in the
   span. Write names as they are in the span. Do not add a name, a date, a number, a time or a deadline that is
   not in the span.
```

All other prompt text stays as in `grouped`. The last sentence keeps its old negative wording on purpose.

## Family words

English words match as whole words, any case. A source word matches when it starts with a stem (also after a leading `pikku` or `iso`). Short Czech words marked * match only as exact forms.

| English | Finnish stems | Czech |
|---|---|---|
| wife, wives | vaimo | manželk |
| husband(s) | aviomie | manžel |
| child, children, kid(s) | lapsi, lapse, lapsu, lasta, lasten, laps, muksu, tenav, penska, kakara, plus the son, daughter and baby words | dítě, dítět, dět |
| baby, babies | vauva | mimin |
| son(s), boy(s) | poika, poja, poiki, poji | syn*, kluk, klouč |
| daughter(s), girl(s) | tytär, tyttär, tytt, tytö, likka, likan | dcer, holk, holčič |
| mother(s), mom, mum, mommy | äiti, äidi, äite, mutsi, mami | máma*, mamin, matk, matce |
| father(s), dad, daddy | isä, isi, iskä, faija | táta*, tatín, otec, otc |
| parent(s) | vanhem, plus mother and father words | rodič |
| grandmother(s), grandma, granny | mummi, mummo, mumm, isoäi, isoäid, mamma | babič |
| grandfather(s), grandpa | vaari, ukki, ukin, pappa, papa, paappa, isois | děd |
| grandparent(s) | isovanhem, plus grandmother and grandfather words | prarodič |
| brother(s) | veli, velje, velji, broidi | bratr, brách |
| sister(s) | sisko, sisar, systeri | sestr, ségr |
| sibling(s) | sisaru, plus brother and sister words | sourozen |
| aunt(s) | täti, tädi | teta, tety, tetu, tetě |
| uncle(s) | setä, sedä, eno | strýc, strejd |
| cousin(s) | serkku, serku | bratranec, sestřenic |
| family, families | perhe | rodin |

A missing form drops a right line (the Span is shown). That is the safe direction. The owner can add forms (common words only, no names). Left out on purpose, because they also mean any man or woman: `mies`, `ukko`, `muija`, `eukko`, `žena`. So a right `wife` or `husband` line is dropped when the text uses one of them.

## Tests

One planted fault and one passing pair per family row. Also: an inflected form and a compound (`pikkuveli`) pass; "Grandma" with `mummi` passes; "Grandma" with no grandmother word in the text is flagged; voice words count; `weekend` and a name that starts with `I` do not count; `notes` differs from `grouped` only by the two blocks; the two-prompt run prints no line text, writes mode 600, does not write in the Archive root, keeps the report when the server dies, and refuses `--name-list`; a one-prompt run does not change. Hand mutants on a copy of the tree: guard off, gist not checked, voice count zero, text on stdout, report in the Archive root, HTTP body shown.

## Owner steps, in this order

1. **Before any new run**, count the list-off parts of the old report: untrue gists and untrue summary lines, per clip.

```bash
less ~/.local/state/voice-archive/summary-trials/summary-20261129-014000.md
```

2. After the build and the fast-forward, run once:

```bash
cd /home/arttu/code/voice-archive && VOICE_ARCHIVE_ROOT=/home/arttu/voice-archive-data .venv/bin/python scripts/summary_trial.py --prompt grouped,notes rec-10056c146610932a rec-2395563207abf5cb rec-7b49524ee1f75b8b rec-c5690ef004b062f9 rec-295756ad1464bf1e rec-a87a637765a84f79 rec-a6921f8b5eb07d72
```

3. Count untrue lines and keep-count per prompt. Apply the rule in the ADR.

## Limits

No code here catches the wrong-place link; only a prompt rule addresses it. The family check misses a swap between two members who are both in the text. `son` passes for any boy in the text, and `daughter` for any girl. It is unknown whether it would have caught the owner's wrong-person case.
