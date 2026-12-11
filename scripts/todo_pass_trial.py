"""M4 separate Todo pass: one more cloud chat per tuning clip that asks only for explicit Todos (LOG 2026-12-05).

Rebuilt as committed code from the Codex session of 2026-12-05 (LLM trial round plan, step 0b). A trial script, not
a product feature. It never writes into the Archive root. Each clip's result is one mode-600 file in a mode-700 trial
folder in the State root: for a test clip, the stored notes2 Items with the new Todos appended.

    # one attested chat per tuning clip; needs the owner's approval and cloud = true in items.toml
    PYTHONPATH=src .venv/bin/python scripts/todo_pass_trial.py --archive A run --name-list-sha256 H [--folder NAME]
    # --test-only: send and save the 20 test clips only (step 0d); a replay needs only these.
    # On a test-only sample (Round 2, ADR 0005 (ak): 0 + 19 clips), --test-only is required.
    # options per arm: --prompt m4-todo-only --model glm-5.3-flash --reasoning none (the defaults)
    # offline replay of a saved trial folder on one Labels file: no send, counts and ids only
    PYTHONPATH=src .venv/bin/python scripts/todo_pass_trial.py --archive A replay NAME LABELS_FILE LABELS_SHA256
    # offline secondary lines (Todo prompt round plan 2026-12-11): counts only, no text, no Record ids
    PYTHONPATH=src .venv/bin/python scripts/todo_pass_trial.py --archive A lines LABELS_FILE LABELS_SHA256 NAME... [--pairs]

The pipeline (the same for every arm; only the prompt, the model and the reasoning setting change):
- the prompt (PROMPTS; SHA-256 of the template), the notes2 schema and the Name list block;
- keep only Items of type todo whose Span occurs literally in the newest Transcription (case and spaces as written);
- then the notes2 Items checks (items.build_result): Span check, question Todos, duplicates, Summary guard;
- append them to the stored notes2 Items of a test clip; a development clip has no baseline and starts empty;
- skip an added Todo whose Span equals a baseline Todo Span or an earlier added Span after whitespace squash and
  case folding. Different Spans for the same action both stay: the merge infers nothing;
- a chat that is offline or times out after a good attestation, on a test clip, keeps the baseline Items;
- an attestation failure stops before chat; the run verifies again (no chat) and resumes, at most 4 times.
"""
from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import os
import stat
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path
from statistics import median, quantiles

from voice_archive import archive, backup_log, cloud, items, labels, name_list, sampling, scoring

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
SCHEMA = items.SCHEMAS["notes2"]
# A model here is only sent after its ADR 0006 amendment is APPROVED (glm-5.3 and OPENROUTER: ADR 0005 (ah)).
PRIVATEMODE_MODELS = ("glm-5.3-flash", "glm-5.3")
# OpenRouter, strict zero retention (plan "After step 0d" Q13): one pinned endpoint per model. `served_by` is the
# top-level "provider" of the answer; `temperature` only where the endpoint lists it (require_parameters is on).
OPENROUTER = {
    "google/gemma-4-31b-it": {"tag": "amazon-bedrock/us-east-2", "served_by": "Amazon Bedrock", "temperature": True},
    "anthropic/claude-opus-5.5": {"tag": "google-vertex/global", "served_by": "Google", "temperature": False},
    "openai/gpt-6.1-sol": {"tag": "azure", "served_by": "Azure", "temperature": False},
}
MODELS = PRIVATEMODE_MODELS + tuple(OPENROUTER)
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_KEY = "openrouter.key"
OPENROUTER_TIMEOUT = 300
ATTESTATION_RETRIES = 4
ADDED_KEYS = ("non_todo_or_inexact", "chat_failed", "already_present")
# The child-place proxy of the `lines` command (Todo prompt round plan 2026-12-11, "Inputs"): the added Todos of the
# step 0 trial that the owner classed "model" (mostly a present action or play with a child).
PLACES_FOLDER = "m4-todo-only-hmk5miv0"
PLACES_FILE = "step0-classes.tsv"
DROP_KEYS = ("non_todo_or_inexact", "todo_questions")
VERIFY_PROBE = """
import fs from 'node:fs';
import { PrivatemodeAI } from 'privatemode-ai';
const client = new PrivatemodeAI({
  apiKey: fs.readFileSync(process.argv[1], 'utf8').trim(),
  enableWasmLogging: false,
  openAIOptions: {maxRetries: 0, timeout: 15000},
});
try { await client.verify(); process.exit(0); }
catch { process.exit(1); }
"""


class TrialError(Exception):
    """A fixed message, without text from a Record or an answer."""


def prompt_sha256(prompt: str) -> str:
    return hashlib.sha256(prompt.encode("utf-8")).hexdigest()


def messages(text: str, entries, prompt: str) -> list[dict]:
    """The chat messages, built as items.build_messages builds them for a stored prompt."""
    system = prompt.format(schema=json.dumps(SCHEMA))
    if entries:  # inserted after format(): a note may hold braces
        block = items.NAME_BLOCK.format(entries="\n".join(f"- {e.word}: {e.note}" for e in entries))
        system = system.replace(items._ANSWER_LINE, "\n" + block + items._ANSWER_LINE)
    return [{"role": "system", "content": system}, {"role": "user", "content": text}]


def keep_todos(returned: list[dict], text: str) -> list[dict]:
    """The literal-Span rule: only Todos whose Span is in the text exactly as written."""
    return [item for item in returned if item["type"] == "todo" and item["span"].strip() and item["span"] in text]


def _span_key(span: str) -> str:
    return labels.squash(span).casefold()


def merge_todos(baseline: list[dict], additions: list[dict]) -> list[dict]:
    """Append the additions to the baseline Items, with new ids after the highest baseline id."""
    merged = list(baseline)
    seen = {_span_key(item["span"]) for item in merged if item["type"] == "todo"}
    next_id = max((int(item["id"].removeprefix("it-")) for item in merged), default=0) + 1
    for item in additions:
        key = _span_key(item["span"])
        if key in seen:
            continue
        merged.append(dict(item, id=f"it-{next_id}"))
        seen.add(key)
        next_id += 1
    return merged


def run_clip(route, record: dict, names, variant: str, *, test_clip: bool, now=items._now) -> dict:
    """One clip: the chat, the literal-Span rule, the Items checks and the merge. Raises cloud.CloudError."""
    entry = record["transcriptions"][-1]
    text = entry["text"]
    baseline = record["derived_items"] if test_clip else []
    failed = False
    if text.strip():
        chat = messages(text, name_list.matching_entries(text, names), PROMPTS[variant])
        try:
            data, _ = route.call(record["id"], chat, SCHEMA, items.parse_answer)
        except cloud.CloudError as error:
            if not (test_clip and error.kind in ("offline", "timeout") and error.attestation == "ok"):
                raise
            failed = True
            data = {"text_quality": record["items_run"]["text_quality"], "gist": "", "items": []}
    else:
        data = {"text_quality": "empty", "gist": "", "items": []}
    returned = data["items"]
    candidates = keep_todos(returned, text)
    stored, _, dropped = items.build_result(dict(data, items=candidates), entry, names.words())
    merged = merge_todos(baseline, stored)
    quality = data["text_quality"]
    if test_clip and record["items_run"]["text_quality"] == "good":
        quality = "good"
    dropped["non_todo_or_inexact"] = len(returned) - len(candidates)
    dropped["chat_failed"] = int(failed)
    dropped["already_present"] = len(baseline) + len(stored) - len(merged)
    run = {"created_at": now(), "transcription_id": entry["id"], "where": "cloud", "model": route.model,
           "reasoning": route.reasoning, "prompt": variant, "name_list_sha256": names.sha256,
           "text_quality": quality, "dropped": dropped}
    return {"items_run": run, "derived_items": merged}


def attestation_check() -> bool:
    """Privatemode attestation only, with no chat request."""
    try:
        result = subprocess.run(["node", "--input-type=module", "-e", VERIFY_PROBE, str(cloud.check_key())],
                                cwd=cloud.HELPER.parent, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                timeout=23)
    except subprocess.TimeoutExpired:
        return False
    return result.returncode == 0


def openrouter_body(payload: dict) -> dict:
    """The OpenRouter request for one CloudRoute payload: the same messages and schema, ZDR and the pinned endpoint."""
    spec = OPENROUTER[payload["model"]]
    body = {"model": payload["model"], "messages": payload["messages"], "response_format": payload["response_format"],
            "reasoning": {"effort": payload["reasoning_effort"]},
            "provider": {"order": [spec["tag"]], "only": [spec["tag"]], "allow_fallbacks": False,
                         "require_parameters": True, "zdr": True, "data_collection": "deny"}}
    if spec["temperature"]:
        body["temperature"] = payload["temperature"]
    return body


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _read_by(response, deadline: float, clock) -> bytes:
    """The whole answer body, or TimeoutError after the deadline. OpenRouter can keep a slow request open with
    keep-alive bytes, which reset the socket timeout on every read (arm 2 run 1 hung 14 minutes, LOG 2026-12-11)."""
    chunks = []
    while True:
        if clock() > deadline:
            raise TimeoutError
        chunk = response.read1(65536)
        if not chunk:
            return b"".join(chunks)
        chunks.append(chunk)


def _post(key: str, body: dict, *, open_url=None, clock=time.monotonic) -> dict:
    """One POST, no redirects, no retry, at most OPENROUTER_TIMEOUT seconds in all. Raises CloudError with a kind
    word only (never the answer body)."""
    request = urllib.request.Request(OPENROUTER_URL, data=json.dumps(body).encode("utf-8"), method="POST",
                                     headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    open_url = open_url or urllib.request.build_opener(_NoRedirect).open
    deadline = clock() + OPENROUTER_TIMEOUT
    try:
        with open_url(request, timeout=OPENROUTER_TIMEOUT) as response:
            return json.loads(_read_by(response, deadline, clock))
    except urllib.error.HTTPError:
        raise cloud.CloudError("api", "none") from None
    except (socket.timeout, TimeoutError):
        raise cloud.CloudError("timeout", "none") from None
    except urllib.error.URLError as error:
        kind = "timeout" if isinstance(error.reason, (socket.timeout, TimeoutError)) else "offline"
        raise cloud.CloudError(kind, "none") from None
    except ValueError:
        raise cloud.CloudError("bad_answer", "none") from None


def openrouter_sender(key: str, post=_post):
    """A CloudRoute sender for OpenRouter. No attestation exists here: attestation is "none", so a failed chat
    stops the run (run_clip keeps a baseline only after a good attestation). An answer from another provider
    than the pinned one stops the run too."""
    def send(payload: dict) -> cloud.SendResult:
        spec = OPENROUTER[payload["model"]]
        answer = post(key, openrouter_body(payload))
        if not isinstance(answer, dict) or answer.get("provider") != spec["served_by"]:
            raise cloud.CloudError("wrong_provider", "none")
        try:
            choice = answer["choices"][0]
            content, finish = choice["message"].get("content"), choice.get("finish_reason")
        except (KeyError, IndexError, TypeError, AttributeError):
            raise cloud.CloudError("bad_answer", "none") from None
        usage = answer.get("usage") if isinstance(answer.get("usage"), dict) else {}
        return cloud.SendResult(content if isinstance(content, str) else None,
                                finish if isinstance(finish, str) else None,
                                cloud._int_or_none(usage.get("prompt_tokens")),
                                cloud._int_or_none(usage.get("completion_tokens")), "none")
    return send


def _private_folder(folder: Path) -> None:
    if folder.is_symlink() or not folder.is_dir() or stat.S_IMODE(folder.stat().st_mode) != 0o700:
        raise TrialError("The trial folder is not a private folder (mode 700).")


def _state(store) -> Path:
    state = archive.check_location(backup_log.state_root(), "State root")
    if state == store.root or store.root in state.parents or labels.labels_folder(store).is_symlink():
        raise TrialError("The State root or the Labels folder is not eligible.")
    return state


def _baseline_ok(record: dict, names_sha256: str) -> bool:
    """A test clip's stored Items: an unreviewed default cloud run on the newest Transcription."""
    run = record.get("items_run") or {}
    return (record["processing"].get("items") == "done" and not items._decided(record)
            and run.get("transcription_id") == record["transcriptions"][-1]["id"]
            and (run.get("where"), run.get("model"), run.get("prompt"), run.get("reasoning"))
            == ("cloud", scoring.MODELS["cloud"], scoring.PROMPT, "none")
            and run.get("name_list_sha256") == names_sha256)


def run(store, variant: str, model: str, reasoning: str, names_sha256: str, folder_name: str | None, *,
        test_only: bool = False, zdr_confirmed: bool = False, route=None, verify=None, notice=print) -> int:
    """Exit 0 when every clip is saved, 3 on attestation failures, 4 on another chat failure.

    With test_only, only the 20 test clips are sent and saved; the development clips get no chat and no file.
    The sample holds the Round 1 Tuning clips (10 + 20) or the Round 2 Holdout, a test-only sample (0 + 19,
    test_only only).
    An OpenRouter model needs zdr_confirmed: the owner has switched on "ZDR only" for both model groups."""
    umask = os.umask(0o077)  # every trial file is mode 600
    try:
        return _run(store, variant, model, reasoning, names_sha256, folder_name, test_only, zdr_confirmed, route,
                    verify, notice)
    finally:
        os.umask(umask)


def _run(store, variant, model, reasoning, names_sha256, folder_name, test_only, zdr_confirmed, route, verify,
         notice) -> int:
    if variant not in PROMPTS or model not in MODELS or reasoning not in cloud.REASONING_LEVELS:
        raise TrialError("The prompt, model or reasoning setting is not an approved one.")
    remote = model in OPENROUTER
    if remote and not zdr_confirmed:
        raise TrialError("An OpenRouter arm needs the owner's ZDR-only confirmation (--owner-confirmed-zdr-only).")
    if remote:
        verify = lambda: True  # OpenRouter has no attestation; ZDR is enforced per request instead
    elif verify is None:
        verify = attestation_check
    state = _state(store)
    if route is None and remote:
        route = cloud.CloudRoute(model, reasoning,
                                 openrouter_sender(cloud.check_key(state / OPENROUTER_KEY).read_text().strip()),
                                 cloud.check_send_log())
    if route is None:
        config = cloud.load_config()
        if not config.cloud:
            raise TrialError("The cloud switch is off in items.toml.")
        route = cloud.route(config)
    route = dataclasses.replace(route, model=model, reasoning=reasoning)
    groups = labels.read_sample(store)
    sizes = (len(groups["development"]), len(groups["test"]))
    if sizes == (0, sum(test for _, test in sampling.TEST_ONLY_QUOTAS.values())):
        if not test_only:
            raise TrialError("A test-only sample (Round 2) needs --test-only.")
    elif sizes != (10, 20):
        raise TrialError("The sample does not have the approved size (Tuning clips 10 + 20, Holdout 0 + 19).")
    names = name_list.load(store.root, notice=lambda _: None)
    if names is None or names.sha256 != names_sha256:
        raise TrialError("The Name list differs from the approved one.")
    test_ids = set(groups["test"])
    records = {}
    for rec_id in groups["test"] if test_only else groups["development"] + groups["test"]:
        record, _ = labels._load_record(store, rec_id)
        if record is None or record["processing"].get("items_local"):
            raise TrialError("A tuning Record is missing or cannot use the cloud route.")
        if rec_id in test_ids and not _baseline_ok(record, names_sha256):
            raise TrialError("A test clip has no unreviewed default cloud Items on its newest Transcription.")
        records[rec_id] = record
    manifest = {"variant": variant, "prompt_sha256": prompt_sha256(PROMPTS[variant]), "model": model,
                "reasoning": reasoning, "name_list_sha256": names.sha256, "groups": groups,
                "transcriptions": {rec_id: record["transcriptions"][-1]["id"] for rec_id, record in records.items()}}
    if test_only:  # the key exists only here, so a full-run manifest stays as before and resumes
        manifest["clips"] = "test"
    if remote:
        manifest["openrouter_endpoint"] = OPENROUTER[model]["tag"]
    if folder_name:
        folder = state / folder_name
        _private_folder(folder)
        if json.loads((folder / "manifest.json").read_bytes()) != manifest:
            raise TrialError("The saved trial pins differ from the current input.")
    else:
        folder = Path(tempfile.mkdtemp(prefix=f"{variant}-", dir=state))
        archive.atomic_write_bytes(folder / "manifest.json", archive.dumps_json(manifest))
    notice(f"Trial folder {folder.name}. Prompt SHA-256 {manifest['prompt_sha256']}.")
    pending = [rec_id for rec_id in records if not (folder / f"{rec_id}.json").is_file()]
    notice(f"{len(records) - len(pending)} saved, {len(pending)} pending.")
    if pending and not verify():
        notice("Attestation-only check failed. Nothing sent.")
        return 3
    retries, last_failed, index = 0, None, 0
    while index < len(pending):
        rec_id = pending[index]
        try:
            result = run_clip(route, records[rec_id], names, variant, test_clip=rec_id in test_ids)
        except cloud.CloudError as error:
            notice(f"Trial stopped at {rec_id}: {error.kind}, attestation {error.attestation}.")
            if error.kind != "attestation":
                return 4
            if retries == ATTESTATION_RETRIES or rec_id == last_failed or not verify():
                return 3
            retries, last_failed = retries + 1, rec_id
            notice("Attestation-only check passed. Resuming.")
            continue
        archive.atomic_write_bytes(folder / f"{rec_id}.json", archive.dumps_json(result))
        added = len(result["derived_items"]) - (len(records[rec_id]["derived_items"]) if rec_id in test_ids else 0)
        if result["items_run"]["dropped"]["chat_failed"]:
            notice(f"Kept the baseline for {rec_id}: the chat failed after attestation.")
        notice(f"Saved {rec_id}: {added} additional Todos.")
        index += 1
    notice("All clips saved. Score them with the replay command.")
    return 0


def load_labels(store, path: Path, expected_sha256: str, expected: list[str]) -> dict:
    """One test Labels file, with the checks of labels.check_group, from any path (a draft too)."""
    if path.is_symlink() or not path.is_file() or stat.S_IMODE(path.stat().st_mode) & 0o077:
        raise TrialError("The Labels file is not a private regular file.")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected_sha256:
        raise TrialError("The Labels file SHA-256 differs from the freeze.")
    report = labels.GroupReport("test", expected, present=True)
    clips = {}
    for number, raw in enumerate(data.decode("utf-8").splitlines(), start=1):
        clip = labels._check_line(store, report, number, raw)
        if clip is not None:
            clips[clip.record["id"]] = clip
    if report.problems or report.missing:
        raise TrialError(f"The Labels file has {len(report.problems)} problems "
                         f"and {len(report.missing)} missing clips.")
    return clips


def _added(record: dict, trial: dict) -> list[dict]:
    """The appended Todos of a test clip, after checks of the append and dedup rules on the saved file."""
    baseline, saved = record["derived_items"], trial["derived_items"]
    added = saved[len(baseline):]
    seen = {_span_key(item["span"]) for item in baseline if item["type"] == "todo"}
    keys = [_span_key(item["span"]) for item in added]
    if (saved[:len(baseline)] != baseline or any(item["type"] != "todo" for item in added)
            or len(set(keys)) != len(keys) or seen & set(keys)):
        raise TrialError(f"The saved Items of {record['id']} break the append or dedup rule.")
    return added


def _load_trial(store, folder: Path, labels_path: Path, labels_sha256: str) -> dict:
    """Check one saved trial folder against its pins and the Labels. Reads only."""
    _private_folder(folder)
    manifest = json.loads((folder / "manifest.json").read_bytes())
    variant = manifest["variant"]
    if variant not in PROMPTS or prompt_sha256(PROMPTS[variant]) != manifest["prompt_sha256"]:
        raise TrialError("The trial prompt differs from the committed prompt.")
    test_ids = labels.read_sample(store)["test"]
    if test_ids != manifest["groups"]["test"]:
        raise TrialError("The test clips differ from the trial's.")
    clips = load_labels(store, labels_path, labels_sha256, test_ids)
    saved, added, failed, arms = {}, {}, [], set()
    for rec_id in test_ids:
        record = clips[rec_id].record
        trial = json.loads((folder / f"{rec_id}.json").read_bytes())
        run_info = trial["items_run"]
        if (run_info["transcription_id"] != record["transcriptions"][-1]["id"]
                or run_info["transcription_id"] != manifest["transcriptions"][rec_id]
                or run_info["prompt"] != variant or run_info["where"] != "cloud"
                or run_info["name_list_sha256"] != manifest["name_list_sha256"]):
            raise TrialError(f"The saved run of {rec_id} differs from the trial pins or the newest Transcription.")
        arms.add((run_info["model"], run_info["reasoning"]))
        saved[rec_id], added[rec_id] = trial, _added(record, trial)
        if run_info["dropped"].get("chat_failed", 0):  # files saved before the 2026-12-05 resume lack the key
            failed.append(rec_id)
    if len(arms) != 1 or ("model" in manifest and arms != {(manifest["model"], manifest["reasoning"])}):
        raise TrialError("The saved runs do not share one model and reasoning setting.")
    [(model, reasoning)] = arms
    return {"name": folder.name, "manifest": manifest, "variant": variant, "model": model, "reasoning": reasoning,
            "test_ids": test_ids, "clips": clips, "saved": saved, "added": added, "chat_failed_clips": failed}


def _count(loaded: dict, added: dict, covers=None) -> tuple[dict, list[dict]]:
    """The scorer's report for the baseline plus the given added Todos per clip, and the added Todo ids.
    `covers` is another match rule for the secondary lines; None is the gate rule."""
    kinds = (*labels.TYPES, "explicit_todo")
    report = {"recall": {kind: Counter(labels=0, span_hits=0, typed_hits=0) for kind in kinds},
              "items": 0, "false_positive_ids": [], "unsupported_date_fields": 0, "unsupported_date_item_ids": []}
    added_ids = []
    for rec_id in loaded["test_ids"]:
        clip = loaded["clips"][rec_id]
        record, run_info = clip.record, loaded["saved"][rec_id]["items_run"]
        added_ids += [{"record_id": rec_id, "item_id": item["id"]} for item in added[rec_id]]
        # The scorer checks the default run's pins; the trial's own pins were checked on load.
        normal = dict(run_info, prompt=scoring.PROMPT, model=scoring.MODELS["cloud"], reasoning="none")
        scored = dict(record, items_run=normal, derived_items=record["derived_items"] + added[rec_id],
                      processing=dict(record["processing"], items="done"))
        scoring._count_clip(labels.ValidatedClip(scored, clip.labels), "cloud", report, {}, [], [], None,
                            covers=covers)
    return report, added_ids


def _score(loaded: dict, added: dict, covers=None) -> dict:
    """Score the baseline plus the given added Todos per clip with the scorer's own match code."""
    report, added_ids = _count(loaded, added, covers)
    no_label = [entry for entry in added_ids if entry in report["false_positive_ids"]]
    false_positives = len(report["false_positive_ids"])
    return {"recall": {kind: dict(report["recall"][kind]) for kind in ("explicit_todo", "todo")},
            "precision": {"hits": report["items"] - false_positives, "items": report["items"]},
            "added_todos": len(added_ids), "added_todos_no_label": len(no_label), "added_no_label_ids": no_label,
            "unsupported_date_fields": report["unsupported_date_fields"]}


def replay(store, folder: Path, labels_path: Path, labels_sha256: str) -> dict:
    """Score the saved test clips with the scorer's own match code. Reads only; counts and ids only."""
    loaded = _load_trial(store, folder, labels_path, labels_sha256)
    return {"variant": loaded["variant"], "model": loaded["model"], "reasoning": loaded["reasoning"],
            "labels_sha256": labels_sha256, "clips": len(loaded["test_ids"]), "recorded_seconds": _seconds(loaded),
            **_score(loaded, loaded["added"]), "chat_failed_clips": loaded["chat_failed_clips"]}


def _range(loaded: dict, rec_id: str, item: dict) -> tuple[int, int]:
    text = labels.squash(loaded["clips"][rec_id].record["transcriptions"][-1]["text"])
    return scoring._position(text, item["span"], ignore_case=True)


def _paired_runs(store, folders: list[Path], labels_path: Path, labels_sha256: str) -> list[dict]:
    """The saved runs of a vote: an even number of different folders, one set-up, in time order."""
    if not folders or len(folders) % 2 or len({folder.name for folder in folders}) != len(folders):
        raise TrialError("The vote needs an even number of different trial folders.")
    runs = [_load_trial(store, folder, labels_path, labels_sha256) for folder in folders]
    if any(run["manifest"] != runs[0]["manifest"] or run["model"] != runs[0]["model"] for run in runs):
        raise TrialError("The trial folders are not all the same set-up.")
    times = [sorted(scoring._timestamp(run["saved"][rec_id]["items_run"]["created_at"]) for rec_id in run["test_ids"])
             for run in runs]
    # A run starts before the next one; a failed clip re-sent later (ADR 0005 (af)) does not change its run's start.
    if any(earlier[0] >= later[0] for earlier, later in zip(times, times[1:])):
        raise TrialError("The trial folders are not in time order: each run must start before the next one.")
    return runs


def _vote_kept(first: dict, second: dict) -> dict:
    """The added Todos of the first run that the second run supports in the same clip (one shared character)."""
    kept = {}
    for rec_id in first["test_ids"]:
        others = [_range(second, rec_id, item) for item in second["added"][rec_id]]
        kept[rec_id] = [item for item in first["added"][rec_id]
                        if any(min(end, other[1]) > max(start, other[0])
                               for start, end in [_range(first, rec_id, item)] for other in others)]
    return kept


def vote(store, folders: list[Path], labels_path: Path, labels_sha256: str) -> dict:
    """ADR 0005 (ai): 2-of-2 vote within pairs of saved runs, given in time order: (1, 2), (3, 4), ...

    An added Todo of the first run of a pair is kept when the second run has an added Todo in the same clip
    whose Span shares at least one character with it. Each voted set is scored as replay scores a run.
    Reads only; counts and ids only."""
    runs = _paired_runs(store, folders, labels_path, labels_sha256)
    pairs = []
    for first, second in zip(runs[::2], runs[1::2]):
        pairs.append({"first": first["name"], "second": second["name"], **_score(first, _vote_kept(first, second))})
    count = len(pairs)
    return {"variant": runs[0]["variant"], "model": runs[0]["model"], "reasoning": runs[0]["reasoning"],
            "labels_sha256": labels_sha256, "clips": len(runs[0]["test_ids"]), "pairs": pairs,
            "mean": {"todo_typed_hits": sum(pair["recall"]["todo"]["typed_hits"] for pair in pairs) / count,
                     "explicit_todo_typed_hits": sum(pair["recall"]["explicit_todo"]["typed_hits"]
                                                     for pair in pairs) / count,
                     "precision": {"hits": sum(pair["precision"]["hits"] for pair in pairs),
                                   "items": sum(pair["precision"]["items"] for pair in pairs)},
                     "added_todos_no_label": sum(pair["added_todos_no_label"] for pair in pairs) / count,
                     "unsupported_date_fields": sum(pair["unsupported_date_fields"] for pair in pairs)},
            "chat_failed_clips": {run["name"]: run["chat_failed_clips"] for run in runs}}



# Secondary lines (Todo prompt round plan 2026-12-11, slice 1). They never change a verdict: the gate is _score.
def _overlap(first: tuple[int, int], second: tuple[int, int]) -> int:
    return min(first[1], second[1]) - max(first[0], second[0])


def _covers_relaxed(item_range: tuple[int, int], label_range: tuple[int, int]) -> bool:
    """Relaxed rule: the overlap is at least 50% of the shorter Span."""
    overlap = _overlap(item_range, label_range)
    return overlap > 0 and 2 * overlap >= min(item_range[1] - item_range[0], label_range[1] - label_range[0])


def _covers_strict(item_range: tuple[int, int], label_range: tuple[int, int]) -> bool:
    """Strict rule (the width flag): the overlap is at least 50% of the longer Span."""
    overlap = _overlap(item_range, label_range)
    return overlap > 0 and 2 * overlap >= max(item_range[1] - item_range[0], label_range[1] - label_range[0])


def _seconds(loaded: dict) -> float:
    """Recorded seconds of the test clips: the end of the last Whisper segment of the newest Transcription, summed
    (ADR 0005 (ak)). Not rounded: the holdout mark 0.129 false additions per minute is checked on this value."""
    return sum((segments[-1]["end"] if segments else 0.0)
               for segments in (loaded["clips"][rec_id].record["transcriptions"][-1]["segments"]
                                for rec_id in loaded["test_ids"]))


def _minutes(loaded: dict) -> float:
    return _seconds(loaded) / 60


def _places(store, folder: Path, labels_path: Path, labels_sha256: str, test_ids: list[str]) -> dict | None:
    """The child places per test clip: the Span ranges of the added Todos that the class file marks "model".

    None (absent) when the class folder pins other test clips than the runs: the place file is tuning-only
    (ADR 0005 (ak)). The clips are compared from the folder's pins before any load; any other fault still stops."""
    _private_folder(folder)
    if json.loads((folder / "manifest.json").read_bytes())["groups"]["test"] != test_ids:
        return None
    loaded = _load_trial(store, folder, labels_path, labels_sha256)
    wanted = set()
    for raw in (folder / PLACES_FILE).read_text(encoding="utf-8").splitlines():
        fields = raw.split("\t")
        if fields[0] == "add" and len(fields) >= 4 and fields[3] == "model":
            wanted.add((fields[1], fields[2]))
    places = {rec_id: [_range(loaded, rec_id, item) for item in loaded["added"][rec_id]
                       if (rec_id, item["id"]) in wanted] for rec_id in loaded["test_ids"]}
    if not wanted or sum(len(found) for found in places.values()) != len(wanted):
        raise TrialError("The class file names no place, or a place that is not an added Todo of its trial folder.")
    return places


def _rule_lines(scored: dict) -> dict:
    return {"recall": scored["recall"]["todo"]["typed_hits"], "span_recall": scored["recall"]["todo"]["span_hits"],
            "precision": scored["precision"], "false_additions": scored["added_todos_no_label"]}


def _set_lines(loaded: dict, added: dict, minutes: float, places: dict | None) -> dict:
    """All secondary lines of one set (a run, a voted pair or the baseline alone). Counts only.
    With places None the child-place class is absent (null), and those false additions count as isolated."""
    gate = _score(loaded, added)
    report, _ = _count(loaded, added)
    relaxed, strict = _score(loaded, added, _covers_relaxed), _score(loaded, added, _covers_strict)
    shown = shown_no_label = multi = child = isolated = other = 0
    fragments, misses = Counter(on_covered_label=0, on_uncovered_label=0), Counter()
    duplicates = {"gate": Counter(labels=0, extra=0), "relaxed": Counter(labels=0, extra=0)}
    added_spans, false_spans, label_spans = [], [], []
    for rec_id in loaded["test_ids"]:
        clip = loaded["clips"][rec_id]
        text = labels.squash(clip.record["transcriptions"][-1]["text"])
        all_labels = [scoring._position(text, label["span"]) for label in clip.labels]
        todo_labels = [span for span, label in zip(all_labels, clip.labels) if label["type"] == "todo"]
        label_spans += [end - start for start, end in todo_labels]
        new = [_range(loaded, rec_id, item) for item in added[rec_id]]
        found = [(item["type"], _range(loaded, rec_id, item)) for item in scoring._model_items(clip.record)]
        baseline = [span for _, span in found]
        found += [("todo", span) for span in new]
        todos = [span for kind, span in found if kind == "todo"]
        shown += len(todos)
        shown_no_label += sum(not any(scoring._covers(span, label) for label in todo_labels) for span in todos)
        covered = [any(scoring._covers(span, label) for span in todos) for label in todo_labels]
        for rule, covers in (("gate", scoring._covers), ("relaxed", _covers_relaxed)):
            for label in todo_labels:
                count = sum(covers(span, label) for span in todos)
                if count >= 2:
                    duplicates[rule]["labels"] += 1
                    duplicates[rule]["extra"] += count - 1
        for label, is_covered in zip(todo_labels, covered):
            if is_covered:
                continue
            if any(_overlap(span, label) > 0 for span in todos):
                misses["todo_overlaps_under_half"] += 1
            elif any(scoring._covers(span, label) for _, span in found):
                misses["non_todo_item_covers"] += 1
            elif any(_overlap(span, label) > 0 for _, span in found):
                misses["non_todo_item_overlaps"] += 1
            else:
                misses["no_item_near"] += 1
        for span in new:
            added_spans.append(span[1] - span[0])
            multi += sum(scoring._covers(span, label) for label in todo_labels) >= 2
            if any(scoring._covers(span, label) for label in all_labels):
                continue  # not a false addition
            false_spans.append(span[1] - span[0])
            touched = [number for number, label in enumerate(todo_labels) if _overlap(span, label) > 0]
            near_label = any(_overlap(span, label) > 0 for label in all_labels)
            if touched:
                fragments["on_covered_label" if any(covered[n] for n in touched) else "on_uncovered_label"] += 1
            elif not near_label and places is not None and any(_overlap(span, place) > 0
                                                               for place in places[rec_id]):
                child += 1
            elif not near_label and not any(_overlap(span, item) > 0 for item in baseline):
                isolated += 1
            else:
                other += 1  # touches a non-Todo Label or a notes2 Item, no Todo Label
    todo_recall = report["recall"]["todo"]
    lost = todo_recall["labels"] - gate["recall"]["todo"]["typed_hits"] - sum(misses.values())
    return {
        "gate": {**_rule_lines(gate), "added_todos": gate["added_todos"],
                 "date_flags": gate["unsupported_date_fields"]},
        "relaxed": _rule_lines(relaxed),
        "strict": _rule_lines(strict),
        "gate_minus_strict_recall": gate["recall"]["todo"]["typed_hits"] - strict["recall"]["todo"]["typed_hits"],
        "duplicates": {rule: dict(counts) for rule, counts in duplicates.items()},
        "false_additions_per_minute": round(gate["added_todos_no_label"] / minutes, 3) if minutes else None,
        "todos_shown": shown, "todos_shown_no_todo_label": shown_no_label,
        "fragments": {"all": sum(fragments.values()), **fragments},
        "memory_typed": {key: report["recall"]["memory"][key] for key in ("typed_hits", "labels")},
        "memo_typed": {key: report["recall"]["memo"][key] for key in ("typed_hits", "labels")},
        "spans": {"added_median": median(added_spans) if added_spans else None,
                  "added_p90": quantiles(added_spans, n=10)[8] if len(added_spans) >= 2 else None,
                  "false_addition_median": median(false_spans) if false_spans else None,
                  "todo_label_median": median(label_spans) if label_spans else None},
        "added_covering_2_todo_labels": multi,
        "false_addition_classes": {"fragments": sum(fragments.values()),
                                   "child_places": child if places is not None else None,
                                   "isolated": isolated, "other": other},
        "misses": {"todo_labels": todo_recall["labels"], "missed": todo_recall["labels"] - gate["recall"]["todo"][
            "typed_hits"], "missed_by_class": sum(misses.values()), "covered_but_lost_in_one_to_one_match": lost,
                   **{key: misses[key] for key in ("todo_overlaps_under_half", "non_todo_item_covers",
                                                   "non_todo_item_overlaps", "no_item_near")}},
    }


def _drops(run: dict) -> dict:
    """The Todos a run's checks dropped, summed over the test clips (older files lack some keys)."""
    return {key: sum(run["saved"][rec_id]["items_run"]["dropped"].get(key, 0) for rec_id in run["test_ids"])
            for key in DROP_KEYS}


def lines(store, folders: list[Path], labels_path: Path, labels_sha256: str, *, pairs: bool = False) -> dict:
    """Secondary lines of saved runs (Todo prompt round plan 2026-12-11): the baseline alone, each run and, with
    pairs, each voted pair (1, 2), (3, 4) by the vote rule. Reads only; counts only, no text, no Record ids.

    The gate rule matches as _score does: an Item covers a Label when they overlap by 50% of the Label Span. The
    relaxed rule asks 50% of the shorter Span, the strict rule 50% of the longer Span. A false addition is an added
    Todo that covers no Label (gate); each falls in one class, in this order: a fragment overlaps a Todo Label; a
    child place touches no Label and overlaps a place of PLACES_FOLDER; an isolated one touches no Label and no
    notes2 Item; any other touches a non-Todo Label or a notes2 Item. A miss is a Todo Label with no typed hit
    (gate); missed_by_class leaves out the Labels a Todo covers but the one-to-one match gives to another Label.
    The child places exist for the Tuning clips only: on other clips (the Round 2 Holdout) child_places is null
    and isolated also holds what the proxy would call a child place, so it is not comparable with tuning values."""
    if not folders:
        raise TrialError("The lines need at least one trial folder.")
    if pairs:
        runs = _paired_runs(store, folders, labels_path, labels_sha256)
    else:
        runs = [_load_trial(store, folder, labels_path, labels_sha256) for folder in folders]
    places = _places(store, _state(store) / PLACES_FOLDER, labels_path, labels_sha256, runs[0]["test_ids"])
    minutes = _minutes(runs[0])
    empty = {rec_id: [] for rec_id in runs[0]["test_ids"]}
    sets = [{"set": "notes2 alone", **_set_lines(runs[0], empty, minutes, places)}]
    sets += [{"set": run["name"], "chat_failed_clips": len(run["chat_failed_clips"]), "drops": _drops(run),
              **_set_lines(run, run["added"], minutes, places)} for run in runs]
    if pairs:
        sets += [{"set": "vote", "first": first["name"], "second": second["name"],
                  **_set_lines(first, _vote_kept(first, second), minutes, places)}
                 for first, second in zip(runs[::2], runs[1::2])]
    return {"labels_sha256": labels_sha256, "clips": len(runs[0]["test_ids"]), "minutes": round(minutes, 2),
            "recorded_seconds": _seconds(runs[0]), "sets": sets}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="M4 separate Todo pass (trial).")
    parser.add_argument("--archive", default=os.environ.get("VOICE_ARCHIVE_ROOT"))
    commands = parser.add_subparsers(dest="command", required=True)
    send = commands.add_parser("run", help="one attested chat per tuning clip")
    send.add_argument("--name-list-sha256", required=True)
    send.add_argument("--folder", help="a trial folder in the State root, to resume")
    send.add_argument("--prompt", default="m4-todo-only", choices=sorted(PROMPTS))
    send.add_argument("--model", default=MODELS[0])
    send.add_argument("--reasoning", default="none")
    send.add_argument("--test-only", action="store_true", help="send and save the 20 test clips only")
    send.add_argument("--owner-confirmed-zdr-only", action="store_true",
                      help="OpenRouter arms: the owner has switched on ZDR only for both model groups")
    again = commands.add_parser("replay", help="score a saved trial folder offline")
    again.add_argument("folder", help="the trial folder name in the State root")
    again.add_argument("labels_file", type=Path)
    again.add_argument("labels_sha256")
    pairs = commands.add_parser("vote", help="ADR 0005 (ai): 2-of-2 vote within pairs of saved trial folders")
    pairs.add_argument("labels_file", type=Path)
    pairs.add_argument("labels_sha256")
    pairs.add_argument("folders", nargs="+", help="trial folder names in time order: pairs (1, 2), (3, 4), ...")
    counts = commands.add_parser("lines", help="secondary lines of saved trial folders (counts only)")
    counts.add_argument("labels_file", type=Path)
    counts.add_argument("labels_sha256")
    counts.add_argument("folders", nargs="+", help="trial folder names (in time order with --pairs)")
    counts.add_argument("--pairs", action="store_true", help="also each voted pair (1, 2), (3, 4), ...")
    args = parser.parse_args(argv)
    try:
        if not args.archive:
            raise TrialError("No Archive root: use --archive or VOICE_ARCHIVE_ROOT.")
        store = archive.open_archive(Path(args.archive))
        if args.command == "run":
            return run(store, args.prompt, args.model, args.reasoning, args.name_list_sha256, args.folder,
                       test_only=args.test_only, zdr_confirmed=args.owner_confirmed_zdr_only)
        if args.command == "lines":
            print(json.dumps(lines(store, [_state(store) / name for name in args.folders], args.labels_file,
                                   args.labels_sha256, pairs=args.pairs), indent=2))
            return 0
        if args.command == "vote":
            print(json.dumps(vote(store, [_state(store) / name for name in args.folders], args.labels_file,
                                  args.labels_sha256), indent=2))
            return 0
        print(json.dumps(replay(store, _state(store) / args.folder, args.labels_file, args.labels_sha256), indent=2))
        return 0
    except (TrialError, archive.ArchiveError) as error:
        print(error, file=sys.stderr)
        return 2
    except scoring.ScoringError as error:
        print(f"The scorer refused a saved run: {error}.", file=sys.stderr)
        return 2
    except (OSError, KeyError, TypeError, ValueError) as error:
        print(f"The trial stopped during validation or I/O ({type(error).__name__}).", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
