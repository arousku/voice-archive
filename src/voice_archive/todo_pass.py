"""The Todo pass of `va items` (ADR 0008, slice T1): the frozen prompt, its SHA-256 guard, the literal-Span rule and
the merge.

Moved from scripts/todo_pass_trial.py; the script imports them from here. The prompts are code with made-up examples
only. The set-up is frozen (ADR 0008 Q7, Q9): a change to the prompt, the model, the reasoning, the temperature, the
checks or the merge needs a new Holdout under its own ADR 0005 amendment.
"""

from __future__ import annotations

import hashlib
import re

from .archive import ArchiveError

# The 2026-12-05 prompt, byte for byte (SHA-256 a75c2813..., LOG 2026-12-05). Never edit it: add a new prompt.
TODO_ONLY = """Read one machine-made transcript of a voice recording. It can be in Finnish, in Czech or in both.
Read the whole text and return only explicit Todos. An explicit Todo is something someone clearly wants,
intends, undertakes, is obliged to do, or asks someone to do later. Look for an action and words that show
commitment, an obligation, an instruction or a request. Include an explicit later action even when it is
due soon or appears in the middle of a story. A short reminder to oneself can be an explicit Todo.
An idea, a conditional wish, an action already happening, or a vague possibility is not an explicit Todo.
A question that only asks for information is not a request to do something.
Return one Todo per distinct action. A list tied to an explicit action has one Todo for each entry.
For each Item, use type "todo" and other_name "". Copy one exact, continuous span from the transcript
that identifies the individual action or list entry. Use separate spans for separate entries. Shared
words in a list may be outside a later entry's span. Write a short English summary based on the span.
Do not add a name, date, number, time or deadline. Use "unsure" for uncertainty within a clear action.
Set gist to "". If some of the text is clear, set text_quality to "good" and use the clear parts.
If none of the text is clear, set text_quality to "unclear" and return no items.

Answer with JSON only. It must match this JSON schema:
{schema}
"""
# Step 0d of the LLM trial round (ADR 0005 (af)): one rule for child talk, made-up examples only.
_CHILD_ANCHOR = "An idea, a conditional wish, an action already happening, or a vague possibility is not an explicit Todo.\n"
_CHILD_RULE = """An action done now, with or for a child, is not an explicit Todo. This includes play and an instruction to
the child for this moment, such as "now we put your shoes on", "let's build a tower" or "give me the red block".
This rule does not cover a later plan with or for the child, also when its verb is in the present tense,
such as "tomorrow I take the child to the pool".
"""
if TODO_ONLY.count(_CHILD_ANCHOR) != 1:
    raise RuntimeError("The child-talk anchor is not in TODO_ONLY exactly once.")
TODO_ONLY_CHILD = TODO_ONLY.replace(_CHILD_ANCHOR, _CHILD_ANCHOR + _CHILD_RULE)
# After step 0d (plan "After step 0d", ADR 0005 (ag)): vague Todos too, by two exact replaces; made-up examples only.
_SCOPE_OLD = "return only explicit Todos."
_VAGUE_RULE = """An action already happening is not a Todo at all. A vague Todo is a later action said with a soft word, such
as should, would like, could or maybe (in Finnish for example "pitäisi", "voisi", "ehkä", "varmaan",
"ajattelin että"), or said as a question. A list of things to buy, bring or get, with no verb, is also vague:
one Todo per entry. Examples: "we should fix the gate", "maybe I'll call grandma next week", "should we buy
new boots?", "milk, bread, batteries". Return vague Todos as well. If no later action is said at all, it is
not a Todo. In the summary of a vague Todo, keep the soft word (for example "maybe").
"""
if TODO_ONLY.count(_SCOPE_OLD) != 1:
    raise RuntimeError("The scope sentence is not in TODO_ONLY exactly once.")
TODO_VAGUE = TODO_ONLY.replace(_SCOPE_OLD, "return explicit and vague Todos.").replace(
    _CHILD_ANCHOR, _CHILD_ANCHOR + _VAGUE_RULE)
# Todo prompt round (plan 2026-12-11, grilling Q5): rule S (Span length) and rule C (child-scene talk) on
# m4-todo-vague, by two exact replaces; made-up examples only. No Transcription text was read to write them.
_SPAN_OLD = "that identifies the individual action or list entry."
_SPAN_RULE = """that holds the whole Todo: the action, what or whom it is about, and any soft word. This is usually one
full sentence, sometimes two. Do not stop in the middle of a sentence. A list entry is the exception: its
span is the entry alone. Never join two different Todos in one span."""
_VAGUE_END = 'keep the soft word (for example "maybe").\n'
_SCENE_RULE = """An action done now, with or for a child, is not a Todo, also when it is said with a soft word. This includes
play, pretend play and an instruction to the child for this moment, such as "now we put your shoes on",
"let's build a tower", "maybe we build a tower now" or "give me the red block". A later plan with or for the
child stays a Todo, also when its verb is in the present tense, such as "tomorrow I take the child to the pool".
"""
if TODO_VAGUE.count(_SPAN_OLD) != 1 or TODO_VAGUE.count(_VAGUE_END) != 1:
    raise RuntimeError("The Span or the vague-rule anchor is not in TODO_VAGUE exactly once.")
TODO_SPAN_CHILD = TODO_VAGUE.replace(_SPAN_OLD, _SPAN_RULE).replace(_VAGUE_END, _VAGUE_END + _SCENE_RULE)
PROMPTS = {"m4-todo-only": TODO_ONLY, "m4-todo-only-child": TODO_ONLY_CHILD,
           "m4-todo-vague": TODO_VAGUE, "m4-todo-span-child": TODO_SPAN_CHILD}  # the name goes into items_run.prompt

# The product set-up (ADR 0008 Q7, ADR 0006 amendment 2026-12-11). Constants, not items.toml keys: it is frozen.
PROMPT_NAME = "m4-todo-span-child"
PROMPT_SHA256 = "70aaae555e79e62f5091bc84cbb1a2576e2a0e261ea7bbeb0ea8d3ea1542c8eb"
MODEL = "glm-5.3"
REASONING = "low"


def prompt_sha256(prompt: str) -> str:
    """SHA-256 of the prompt template (before str.format), as the trial computes it."""
    return hashlib.sha256(prompt.encode("utf-8")).hexdigest()


def check_prompt() -> str:
    """The product prompt, or ArchiveError when its SHA-256 is not the tested one. Called before any send."""
    prompt = PROMPTS.get(PROMPT_NAME)
    if prompt is None or prompt_sha256(prompt) != PROMPT_SHA256:
        raise ArchiveError(f"the Todo-pass prompt {PROMPT_NAME} differs from the tested one (SHA-256); "
                           "nothing was sent")
    return prompt


def keep_todos(returned: list[dict], text: str) -> list[dict]:
    """The literal-Span rule: only Todos whose Span is in the text exactly as written."""
    return [item for item in returned if item["type"] == "todo" and item["span"].strip() and item["span"] in text]


def span_key(span: str) -> str:
    """The merge key: white space squashed, case folded."""
    return re.sub(r"\s+", " ", span).strip().casefold()


def merge_todos(baseline: list[dict], additions: list[dict]) -> list[dict]:
    """Append the additions to the baseline Items, with new ids after the highest baseline id.

    An addition is skipped when its key equals the key of a baseline Todo or of an earlier addition. Memory, Memo
    and other Items are not compared (ADR 0008 Q7, H3).
    """
    merged = list(baseline)
    seen = {span_key(item["span"]) for item in merged if item["type"] == "todo"}
    next_id = max((int(item["id"].removeprefix("it-")) for item in merged), default=0) + 1
    for item in additions:
        key = span_key(item["span"])
        if key in seen:
            continue
        merged.append(dict(item, id=f"it-{next_id}"))
        seen.add(key)
        next_id += 1
    return merged
