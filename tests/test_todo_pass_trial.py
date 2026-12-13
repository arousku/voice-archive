"""scripts/todo_pass_trial.py: the M4 separate Todo pass (LOG 2026-12-05). Fictional text and a fake helper only.

Expected values are written by hand from the LOG entry. The prompt digest is the one in the 2026-12-05 manifest.
No test reaches a network or the real Privatemode helper (tests/base.py blocks both).
"""

from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import os
import stat

from voice_archive import cloud, items, name_list, records

from .base import REPO, ArchiveTestCase
from .test_labels import MARKER, LabelsBase, line, memory, todo

spec = importlib.util.spec_from_file_location("todo_pass_trial", REPO / "scripts" / "todo_pass_trial.py")
trial = importlib.util.module_from_spec(spec)
spec.loader.exec_module(trial)

PROMPT_SHA256 = "a75c2813c676c6c2ebbd9c6cfede87f00e3671d3d6495333fa01fad2a13b753b"  # LOG 2026-12-05
CHILD_SHA256 = "c773f71d0c6f550df598cac75a05c661da374b9d2dddf53522bae559090160d3"  # ADR 0005 (af)
VAGUE_SHA256 = "4f1d815647c939400a99e819dcb7ab60be4b06513ed5e122adc4dfcca4468964"  # ADR 0005 (ag)
NAME_FILE = f"{MARKER}: a neighbour\n".encode()
NAMES = name_list.NameList((name_list.Entry(MARKER, "a neighbour"),), hashlib.sha256(NAME_FILE).hexdigest())
RUN = "2026-03-05T12:05:00+02:00"


def said(span, kind="todo"):
    """One Item as the model returns it."""
    return {"type": kind, "other_name": "", "span": span, "summary": "Do it.", "unsure": False}


def saved(number, span, kind="todo"):
    """One stored Item, as build_result writes it."""
    return {"id": f"it-{number}", "type": kind, "other_name": "", "span": span, "summary": None, "unsure": False,
            "start": 0.0, "end": 1.0, "decision": "open", "scene": None}


def answer(*found, quality="good"):
    return {"text_quality": quality, "gist": "", "items": list(found)}


class FakeHelper:
    """Answers by the user message (the text). An exception in the table is raised once, then removed."""

    def __init__(self, answers=None, errors=None):
        self.answers, self.errors, self.payloads = answers or {}, errors or {}, []

    def __call__(self, payload):
        self.payloads.append(payload)
        text = payload["messages"][1]["content"]
        if text in self.errors:
            raise self.errors.pop(text)
        return cloud.SendResult(json.dumps(self.answers.get(text, answer())), "stop", 10, 5, "ok")


def fake_record(text, baseline=None, rec_id="rec-0000000000000001"):
    record = {"id": rec_id, "transcriptions": [{"id": "tr-1", "text": text, "segments": [
        {"start": 0.0, "end": 1.0, "text": text, "avg_logprob": -0.3, "no_speech_prob": 0.01}]}],
              "derived_items": baseline or []}
    if baseline is not None:
        record["items_run"] = {"text_quality": "good"}
    return record


class Pieces(ArchiveTestCase):
    def route(self, helper, model="glm-5.3-flash", reasoning="none"):
        return cloud.CloudRoute(model, reasoning, helper, self.tmp / "sends.jsonl", now=lambda: RUN)

    def test_prompt_is_the_one_of_the_2026_12_05_run(self):
        prompt = trial.PROMPTS["m4-todo-only"]
        self.assertEqual(hashlib.sha256(prompt.encode("utf-8")).hexdigest(), PROMPT_SHA256)
        self.assertTrue(prompt.endswith("Answer with JSON only. It must match this JSON schema:\n{schema}\n"))

    def test_child_prompt_is_the_old_prompt_with_one_rule_inserted(self):
        old, new = trial.PROMPTS["m4-todo-only"], trial.PROMPTS["m4-todo-only-child"]
        self.assertEqual(hashlib.sha256(new.encode("utf-8")).hexdigest(), CHILD_SHA256)
        anchor = "or a vague possibility is not an explicit Todo.\n"
        head, tail = old.split(anchor)
        self.assertTrue(new.startswith(head + anchor) and new.endswith(tail))
        rule = new[len(head + anchor):len(new) - len(tail)]
        self.assertTrue(rule.startswith("An action done now, with or for a child, is not an explicit Todo."))
        self.assertIn("later plan with or for the child", rule)
        self.assertNotIn("{", rule)
        self.assertNotIn("}", rule)

    def test_vague_prompt_is_the_old_prompt_with_two_replaces(self):
        old, new = trial.PROMPTS["m4-todo-only"], trial.PROMPTS["m4-todo-vague"]
        self.assertEqual(hashlib.sha256(new.encode("utf-8")).hexdigest(), VAGUE_SHA256)
        self.assertNotIn("return only explicit Todos.", new)
        anchor = "or a vague possibility is not an explicit Todo.\n"
        head, tail = new.split(anchor)
        self.assertEqual(head.replace("return explicit and vague Todos.", "return only explicit Todos.") + anchor,
                         old.split(anchor)[0] + anchor)
        rule, rest = tail.split("A question that only asks for information")
        self.assertEqual("A question that only asks for information" + rest, old.split(anchor)[1])
        self.assertTrue(rule.startswith("An action already happening is not a Todo at all."))
        self.assertTrue(rule.endswith('keep the soft word (for example "maybe").\n'))
        self.assertNotIn("{", rule)
        self.assertNotIn("}", rule)

    def test_span_child_prompt_is_the_vague_prompt_with_two_replaces(self):
        old, new = trial.PROMPTS["m4-todo-vague"], trial.PROMPTS["m4-todo-span-child"]
        # The older prompts keep their digests (the trial folders and the LOG name them).
        for name, digest in (("m4-todo-only", PROMPT_SHA256), ("m4-todo-only-child", CHILD_SHA256),
                             ("m4-todo-vague", VAGUE_SHA256)):
            self.assertEqual(hashlib.sha256(trial.PROMPTS[name].encode("utf-8")).hexdigest(), digest)
        self.assertNotEqual(hashlib.sha256(new.encode("utf-8")).hexdigest(), VAGUE_SHA256)
        self.assertNotIn("identifies the individual action", new)
        # Undo rule C: the inserted paragraph sits between the vague rule and the question sentence.
        end, question = 'keep the soft word (for example "maybe").\n', "A question that only asks for information"
        head, tail = new.split(end)
        scene, rest = tail.split(question)
        self.assertTrue(scene.startswith("An action done now, with or for a child, is not a Todo, also when"))
        self.assertIn('"maybe we build a tower now"', scene)
        self.assertTrue(scene.endswith('such as "tomorrow I take the child to the pool".\n'))
        # Undo rule S: the old clause comes back in its place.
        span_start, span_end = "that holds the whole Todo:", "Never join two different Todos in one span."
        before, after = rest.split(span_start)
        rule, after = after.split(span_end)
        self.assertIn("A list entry is the exception: its\nspan is the entry alone.", rule)
        undone = head + end + question + before + "that identifies the individual action or list entry." + after
        self.assertEqual(undone, old)
        for text in (scene, rule):
            self.assertNotIn("{", text)
            self.assertNotIn("}", text)

    def test_messages_are_built_as_items_builds_them(self):
        text = f"{MARKER} will paint the fence."
        for entries in ((), NAMES.entries):
            with self.subTest(entries=len(entries)):
                self.assertEqual(trial.messages(text, entries, items.PROMPTS["notes2"]),
                                 items.build_messages(text, entries, "notes2"))

    def test_messages_hold_the_schema_and_the_name_list_once(self):
        text = f"{MARKER} will paint the fence."
        for variant in trial.PROMPTS:
            with self.subTest(variant=variant):
                system, user = trial.messages(text, NAMES.entries, trial.PROMPTS[variant])
                self.assertEqual(user, {"role": "user", "content": text})
                content = system["content"]
                self.assertEqual(content.count(f"- {MARKER}: a neighbour"), 1)
                self.assertEqual(content.count(json.dumps(items.SCHEMAS["notes2"])), 1)
                self.assertLess(content.index(f"- {MARKER}: a neighbour"), content.index("Answer with JSON only."))
                self.assertNotIn("{schema}", content)

    def test_literal_span_rule_keeps_exact_todo_spans_only(self):
        text = "Remember to buy milk.  Call  the plumber."
        returned = [said("buy milk"), said("buy milk", "memo"), said(""), said("  "), said("Buy milk"),
                    said("Call the plumber"), said("Call  the plumber"), said("buy bread")]
        self.assertEqual([item["span"] for item in trial.keep_todos(returned, text)],
                         ["buy milk", "Call  the plumber"])

    def test_merge_appends_after_the_highest_id_and_dedups_equal_todo_spans(self):
        # The fixture of the 2026-12-05 run.
        merged = trial.merge_todos([saved(2, "Buy milk")], [saved(1, "buy milk"), saved(2, "bread")])
        self.assertEqual([(item["id"], item["span"]) for item in merged], [("it-2", "Buy milk"), ("it-3", "bread")])
        baseline = [saved(1, "Fix the gate", "memo"), saved(4, "Feed the cat")]
        additions = [saved(1, "fix  THE gate"), saved(2, " feed the\ncat "), saved(3, "Wash the car"),
                     saved(4, "wash  the CAR"), saved(5, "Wash the car today")]
        merged = trial.merge_todos(baseline, additions)
        self.assertEqual([(item["id"], item["span"]) for item in merged[2:]],
                         [("it-5", "fix  THE gate"), ("it-6", "Wash the car"), ("it-7", "Wash the car today")])
        self.assertEqual(merged[:2], baseline)

    def test_clip_appends_checked_todos_to_the_baseline(self):
        text = f"{MARKER} will call the plumber. Call the plumber! Buy milk. We played cards."
        baseline = [saved(1, "We played cards.", "memory"), saved(2, "call the plumber")]
        helper = FakeHelper({text: answer(said("Call the plumber"), said("Buy milk"), said("Buy milk", "memo"),
                                          said("buy bread"))})
        result = trial.run_clip(self.route(helper), fake_record(text, baseline), NAMES, "m4-todo-only",
                                test_clip=True, now=lambda: RUN)
        self.assertEqual(result["derived_items"][:2], baseline)
        [added] = result["derived_items"][2:]
        self.assertEqual((added["id"], added["type"], added["span"]), ("it-3", "todo", "Buy milk"))
        run = result["items_run"]
        self.assertEqual((run["model"], run["reasoning"], run["prompt"], run["text_quality"]),
                         ("glm-5.3-flash", "none", "m4-todo-only", "good"))
        self.assertEqual({key: run["dropped"][key] for key in trial.ADDED_KEYS},
                         {"non_todo_or_inexact": 2, "chat_failed": 0, "already_present": 1})
        [payload] = helper.payloads
        self.assertEqual(payload["messages"], trial.messages(text, NAMES.entries, trial.PROMPTS["m4-todo-only"]))
        self.assertEqual(payload["response_format"]["json_schema"]["schema"], items.SCHEMAS["notes2"])

    def test_an_arm_sets_its_own_model_and_reasoning(self):
        text = "Buy milk."
        helper = FakeHelper({text: answer(said("Buy milk"))})
        result = trial.run_clip(self.route(helper, "glm-5.3", "low"), fake_record(text, []), NAMES,
                                "m4-todo-only", test_clip=True, now=lambda: RUN)
        self.assertEqual((helper.payloads[0]["model"], helper.payloads[0]["reasoning_effort"]), ("glm-5.3", "low"))
        self.assertEqual((result["items_run"]["model"], result["items_run"]["reasoning"]), ("glm-5.3", "low"))

    def test_development_clip_starts_without_a_baseline(self):
        text = "Buy milk. Feed the cat."
        helper = FakeHelper({text: answer(said("Feed the cat"))})
        record = fake_record(text, [saved(1, "Buy milk")])
        result = trial.run_clip(self.route(helper), record, NAMES, "m4-todo-only", test_clip=False, now=lambda: RUN)
        self.assertEqual([(item["id"], item["span"]) for item in result["derived_items"]], [("it-1", "Feed the cat")])

    def test_chat_failure_after_attestation_keeps_the_test_baseline_only(self):
        text = "Buy milk."
        baseline = [saved(1, "Buy milk")]
        for kind in ("offline", "timeout"):
            with self.subTest(kind=kind):
                helper = FakeHelper(errors={text: cloud.CloudError(kind, "ok")})
                result = trial.run_clip(self.route(helper), fake_record(text, baseline), NAMES, "m4-todo-only",
                                        test_clip=True, now=lambda: RUN)
                self.assertEqual(result["derived_items"], baseline)
                self.assertEqual(result["items_run"]["dropped"]["chat_failed"], 1)
        cases = ((True, cloud.CloudError("offline", "unknown")), (True, cloud.CloudError("attestation", "failed")),
                 (True, cloud.CloudError("api", "ok")), (False, cloud.CloudError("offline", "ok")))
        for test_clip, error in cases:
            with self.subTest(test_clip=test_clip, kind=error.kind, attestation=error.attestation):
                helper = FakeHelper(errors={text: error})
                with self.assertRaises(cloud.CloudError):
                    trial.run_clip(self.route(helper), fake_record(text, baseline), NAMES, "m4-todo-only",
                                   test_clip=test_clip, now=lambda: RUN)


class OpenRouterRoute(ArchiveTestCase):
    """The OpenRouter sender with a fake POST: the request shape, the served-by check and the error kinds."""

    TEXT = "Buy milk."

    def route(self, model, post):
        return cloud.CloudRoute(model, "low", trial.openrouter_sender("k", post), self.tmp / "sends.jsonl",
                                now=lambda: RUN)

    def answer(self, model, content=None, provider=None):
        content = content if content is not None else json.dumps(answer(said("Buy milk")))
        return {"provider": provider or trial.OPENROUTER[model]["served_by"], "model": model,
                "choices": [{"message": {"content": content}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5}}

    def test_each_arm_sends_zdr_and_its_pinned_endpoint_only(self):
        for model, spec in trial.OPENROUTER.items():
            with self.subTest(model=model):
                bodies = []

                def post(key, body):
                    bodies.append(body)
                    return self.answer(model)
                result = trial.run_clip(self.route(model, post), fake_record(self.TEXT, []), NAMES,
                                        "m4-todo-vague", test_clip=True, now=lambda: RUN)
                self.assertEqual([item["span"] for item in result["derived_items"]], ["Buy milk"])
                [body] = bodies
                self.assertEqual(body["provider"], {"order": [spec["tag"]], "only": [spec["tag"]],
                                                    "allow_fallbacks": False, "require_parameters": True,
                                                    "zdr": True, "data_collection": "deny"})
                self.assertEqual(body["reasoning"], {"effort": "low"})
                self.assertEqual(body["messages"],
                                 trial.messages(self.TEXT, (), trial.PROMPTS["m4-todo-vague"]))
                self.assertEqual(body["response_format"]["json_schema"]["schema"], items.SCHEMAS["notes2"])
                self.assertEqual("temperature" in body, spec["temperature"])
                self.assertEqual(set(body) - {"temperature"},
                                 {"model", "messages", "response_format", "reasoning", "provider"})
                self.assertNotIn("rec-", json.dumps(body))
        self.assertEqual(trial.OPENROUTER["google/gemma-4-31b-it"]["temperature"], True)

    def test_another_provider_or_a_failed_post_stops_the_clip(self):
        model = "anthropic/claude-opus-5.5"
        cases = ((lambda key, body: self.answer(model, provider="Anthropic"), "wrong_provider"),
                 (lambda key, body: {"provider": "Google", "choices": []}, "bad_answer"),
                 (lambda key, body: self.answer(model, content="not json"), "bad_answer"))
        for post, kind in cases:
            with self.subTest(kind=kind):
                with self.assertRaises(cloud.CloudError) as caught:
                    trial.run_clip(self.route(model, post), fake_record(self.TEXT, [saved(1, "Buy milk")]), NAMES,
                                   "m4-todo-vague", test_clip=True, now=lambda: RUN)
                self.assertEqual(caught.exception.kind, kind)
        for kind in ("offline", "timeout"):  # no attestation: never kept as a baseline, the run stops
            with self.subTest(kind=kind):
                def post(key, body):
                    raise cloud.CloudError(kind, "none")
                with self.assertRaises(cloud.CloudError):
                    trial.run_clip(self.route(model, post), fake_record(self.TEXT, [saved(1, "Buy milk")]), NAMES,
                                   "m4-todo-vague", test_clip=True, now=lambda: RUN)
        lines = [json.loads(line) for line in (self.tmp / "sends.jsonl").read_text().splitlines()]
        self.assertEqual([line["error"] for line in lines],
                         ["wrong_provider", "bad_answer", "bad_answer", "offline", "timeout"])
        self.assertTrue(all(line["attestation"] == "none" for line in lines))

    def test_post_has_a_deadline_for_the_whole_answer(self):
        """Keep-alive bytes reset the socket timeout; the POST must still stop after 300 s in all."""
        class Answer:
            def __init__(self, chunks):
                self.chunks = list(chunks)
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read1(self, size):
                return self.chunks.pop(0) if self.chunks else b""
        seconds = [0.0]
        def clock():
            seconds[0] += 7.0  # each read takes 7 s: 43 reads reach 301 s
            return seconds[0]
        def keep_alive(request, timeout):
            self.assertEqual(timeout, 300)
            return Answer([b"\n"] * 100 + [b"{}"])
        with self.assertRaises(cloud.CloudError) as caught:
            trial._post("k", {"model": "m"}, open_url=keep_alive, clock=clock)
        self.assertEqual(caught.exception.kind, "timeout")
        seconds[0] = 0.0
        answer = trial._post("k", {"model": "m"}, clock=clock,
                             open_url=lambda request, timeout: Answer([b"\n\n", b'{"provider": ', b'"Google"}']))
        self.assertEqual(answer, {"provider": "Google"})


class TrialBase(LabelsBase):
    """A sample of DEV development clips and 3 + HELLO test clips, a fake helper and hand-written Labels."""

    DEV, HELLO = 10, 17  # the Round 1 Tuning clips: 10 + 20

    T0 = f"{MARKER} said: buy milk. Paint the fence. We played cards. Nice weather."
    T1 = f"{MARKER} will call the plumber. Call the plumber!"
    T2 = f"{MARKER} must sweep the floor."

    def setUp(self):
        super().setUp()
        self.state.mkdir()
        path = name_list.path_in(self.root)
        path.write_bytes(NAME_FILE)
        os.chmod(path, 0o600)
        self.dev = [self.add((f"{MARKER} dev {n}.",)) for n in range(self.DEV)]
        self.test = [self.add((text,)) for text in (self.T0, self.T1, self.T2)]
        self.test += [self.add((f"{MARKER} hello {n}.",)) for n in range(self.HELLO)]
        self.store(self.test[0], [saved(1, "We played cards.", "memory"), saved(2, "Paint the fence", "memo")])
        self.store(self.test[1], [saved(1, "call the plumber")])
        self.store(self.test[2], [saved(1, "sweep the floor")])
        for rec_id in self.test[3:]:
            self.store(rec_id, [])
        self.sample(self.dev, self.test)
        rows = [line(self.test[0], [todo("buy milk"), todo("Paint the fence", explicit="vague"),
                                    memory("We played cards.")]),
                line(self.test[1], [todo("call the plumber")]), line(self.test[2], [todo("sweep the floor")])]
        rows += [line(rec_id, []) for rec_id in self.test[3:]]
        self.labels_file = self.labels_dir / "test.jsonl"
        self.labels_sha = hashlib.sha256(self.write("test", rows)).hexdigest()
        self.helper = FakeHelper(
            {self.T0: answer(said("buy milk"), said("Paint the fence"), said("Nice weather")),
             self.T1: answer(said("Call the plumber")),
             f"{MARKER} dev 0.": answer(said("dev 0"))},
            {self.T1: cloud.CloudError("attestation", "failed"), self.T2: cloud.CloudError("offline", "ok")})
        self.verified = 0

    def store(self, rec_id, baseline):
        path = records.find_record_path(self.archive, rec_id)
        record = records.load_record(path)
        record["processing"]["items"] = "done"
        record["derived_items"] = baseline
        record["items_run"] = {"created_at": RUN, "transcription_id": "tr-1", "where": "cloud", "prompt": "notes2",
                               "model": "glm-5.3-flash", "reasoning": "none", "text_quality": "good",
                               "name_list_sha256": NAMES.sha256}
        path.write_text(json.dumps(record), encoding="utf-8")

    def verify(self):
        self.verified += 1
        return True

    def run_trial(self, folder=None, model="glm-5.3-flash", verify=None, test_only=False, variant="m4-todo-only",
                  zdr_confirmed=False):
        out = io.StringIO()
        route = cloud.CloudRoute("glm-5.3-flash", "none", self.helper, self.tmp / "sends.jsonl")
        code = trial.run(self.archive, variant, model, "none", NAMES.sha256, folder, test_only=test_only,
                         zdr_confirmed=zdr_confirmed, route=route, verify=verify or self.verify,
                         notice=lambda message: out.write(message + "\n"))
        self.assertNotIn(MARKER, out.getvalue())
        return code, out.getvalue()

    def replay(self, folder):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = trial.main(["--archive", str(self.root), "replay", folder.name, str(self.labels_file),
                               self.labels_sha])
        self.assertNotIn(MARKER, out.getvalue() + err.getvalue())
        return code, json.loads(out.getvalue()) if code == 0 else err.getvalue()

    def trial_folder(self):
        [folder] = [path for path in self.state.iterdir() if path.name.startswith("m4-todo-only-")]  # one per test
        return folder

    # ADR 0005 (ai): a 2-of-2 vote within pairs of saved runs, scored like replay.
    def run_named(self, answers, stamp):
        self.helper.answers[self.T0] = answer(*(said(span) for span in answers))
        code, out = self.run_trial(test_only=True, variant="m4-todo-vague")
        self.assertEqual(code, 0)
        name = out.split("Trial folder ", 1)[1].split(".", 1)[0]
        for path in (self.state / name).glob("rec-*.json"):
            saved_clip = json.loads(path.read_text())
            saved_clip["items_run"]["created_at"] = stamp
            path.write_text(json.dumps(saved_clip))
        self.helper.errors.clear()
        return name

    def vote(self, *names):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = trial.main(["--archive", str(self.root), "vote", str(self.labels_file), self.labels_sha, *names])
        self.assertNotIn(MARKER, out.getvalue() + err.getvalue())
        return code, json.loads(out.getvalue()) if code == 0 else err.getvalue()

    # Todo prompt round plan 2026-12-11, slice 1: the secondary lines. Values written by hand from the offsets.
    # T0 (after "said: "): buy milk 6-14, Paint the fence 16-31, We played cards. 33-49, Nice weather 50-62.
    # T1 (after the marker): call the plumber 5-21. Spans do not nest: check_items merges a Todo inside another.
    def lines(self, *names, pairs=False):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = trial.main(["--archive", str(self.root), "lines", str(self.labels_file), self.labels_sha, *names,
                               *(["--pairs"] if pairs else [])])
        self.assertNotIn(MARKER, out.getvalue() + err.getvalue())
        return code, json.loads(out.getvalue()) if code == 0 else err.getvalue()

    def places_and_run(self):
        """A places run (12:00; "Nice weather" classed "model") and a run under test (12:10)."""
        self.helper.errors.clear()
        self.helper.answers[f"{MARKER} hello 0."] = answer(said("hello 0"))
        places = self.run_named(("Nice weather",), "2026-03-05T12:00:00+02:00")
        (self.state / places).rename(self.state / trial.PLACES_FOLDER)
        folder = self.state / trial.PLACES_FOLDER
        [place] = [item["id"] for item in json.loads((folder / f"{self.test[0]}.json").read_text())["derived_items"]
                   if item["span"] == "Nice weather"]
        (folder / trial.PLACES_FILE).write_text(f"add\t{self.test[0]}\t{place}\tmodel\n"
                                                f"add\t{self.test[3]}\tit-1\tlabel\n")
        self.helper.answers[self.T1] = answer(said("ll call"), said("the plumber. Call"))
        run = self.run_named(("said: buy milk. Paint", "fence", "Nice weather", "cards. Nice", "buy cheese"),
                             "2026-03-05T12:10:00+02:00")
        return trial.PLACES_FOLDER, run


class RunAndReplay(TrialBase):
    """The 10 + 20 Tuning clips, then the offline replay on hand-written Labels."""

    def test_run_resumes_after_attestation_then_replay_counts_by_hand(self):
        before = self.snapshot(self.root)
        code, out = self.run_trial()
        self.assertEqual(code, 0)
        self.assertEqual(self.verified, 2)  # once before the first send, once after the attestation failure
        self.assertEqual(self.snapshot(self.root), before)  # nothing written into the Archive root
        folder = self.trial_folder()
        self.assertEqual(stat.S_IMODE(folder.stat().st_mode), 0o700)
        self.assertEqual(len(list(folder.glob("rec-*.json"))), 30)
        self.assertTrue(all(stat.S_IMODE(path.stat().st_mode) == 0o600 for path in folder.iterdir()))
        self.assertIn(f"Kept the baseline for {self.test[2]}", out)
        dev = json.loads((folder / f"{self.dev[0]}.json").read_text())
        self.assertEqual([item["id"] for item in dev["derived_items"]], ["it-1"])
        code, report = self.replay(folder)
        self.assertEqual(code, 0)
        self.assertEqual(report["recall"], {"explicit_todo": {"labels": 3, "span_hits": 3, "typed_hits": 3},
                                            "todo": {"labels": 4, "span_hits": 4, "typed_hits": 4}})
        self.assertEqual(report["precision"], {"hits": 6, "items": 7})
        self.assertEqual((report["added_todos"], report["added_todos_no_label"]), (3, 1))
        self.assertEqual(report["added_no_label_ids"], [{"record_id": self.test[0], "item_id": "it-5"}])
        self.assertEqual(report["chat_failed_clips"], [self.test[2]])
        self.assertEqual(report["unsupported_date_fields"], 0)
        # A second run on the same folder has nothing to send.
        sends = len(self.helper.payloads)
        self.assertEqual(self.run_trial(folder.name)[0], 0)
        self.assertEqual(len(self.helper.payloads), sends)

    def test_test_only_sends_and_saves_the_test_clips_only(self):
        before = self.snapshot(self.root)
        code, out = self.run_trial(test_only=True)
        self.assertEqual(code, 0)
        self.assertIn("0 saved, 20 pending.", out)
        self.assertEqual(self.snapshot(self.root), before)
        sent = [payload["messages"][1]["content"] for payload in self.helper.payloads]
        self.assertFalse(any(" dev " in text for text in sent))
        self.assertEqual(len(sent), 21)  # 20 test clips, T1 twice (attestation failure, then resume)
        folder = self.trial_folder()
        self.assertEqual(sorted(path.stem for path in folder.glob("rec-*.json")), sorted(self.test))
        manifest = json.loads((folder / "manifest.json").read_text())
        self.assertEqual(manifest["clips"], "test")
        self.assertEqual(sorted(manifest["transcriptions"]), sorted(self.test))
        self.assertEqual(manifest["groups"], {"development": self.dev, "test": self.test})
        code, report = self.replay(folder)
        self.assertEqual(code, 0)
        self.assertEqual(report["recall"], {"explicit_todo": {"labels": 3, "span_hits": 3, "typed_hits": 3},
                                            "todo": {"labels": 4, "span_hits": 4, "typed_hits": 4}})
        self.assertEqual(report["precision"], {"hits": 6, "items": 7})
        self.assertEqual((report["added_todos"], report["added_todos_no_label"]), (3, 1))
        self.assertEqual(report["chat_failed_clips"], [self.test[2]])

    def test_child_prompt_run_is_pinned_and_replayed(self):
        self.assertEqual(self.run_trial(test_only=True, variant="m4-todo-only-child")[0], 0)
        folder = self.trial_folder()
        self.assertTrue(folder.name.startswith("m4-todo-only-child-"))
        manifest = json.loads((folder / "manifest.json").read_text())
        self.assertEqual((manifest["variant"], manifest["prompt_sha256"]), ("m4-todo-only-child", CHILD_SHA256))
        system = self.helper.payloads[0]["messages"][0]["content"]
        self.assertIn("An action done now, with or for a child", system)
        code, report = self.replay(folder)
        self.assertEqual(code, 0)
        self.assertEqual(report["variant"], "m4-todo-only-child")
        self.assertEqual(report["precision"], {"hits": 6, "items": 7})

    def test_test_only_resumes_on_the_same_folder(self):
        self.helper.errors[self.T2] = cloud.CloudError("api", "ok")  # replaces the offline error: the run stops
        code, out = self.run_trial(test_only=True)
        self.assertEqual(code, 4)
        folder = self.trial_folder()
        self.assertEqual(len(list(folder.glob("rec-*.json"))), 2)  # T0 and T1
        sends = len(self.helper.payloads)
        code, out = self.run_trial(folder.name, test_only=True)
        self.assertEqual(code, 0)
        self.assertIn("2 saved, 18 pending.", out)
        self.assertEqual(len(self.helper.payloads) - sends, 18)
        self.assertEqual(sorted(path.stem for path in folder.glob("rec-*.json")), sorted(self.test))

    def test_flag_and_folder_must_agree_on_resume(self):
        self.assertEqual(self.run_trial(test_only=True)[0], 0)
        test_folder = self.trial_folder()
        sends = len(self.helper.payloads)
        with self.assertRaisesRegex(trial.TrialError, "pins differ"):
            self.run_trial(test_folder.name)
        self.assertEqual(len(self.helper.payloads), sends)
        manifest_path = test_folder / "manifest.json"
        manifest = json.loads(manifest_path.read_text())
        del manifest["clips"]  # a full-run manifest: refused with the flag
        manifest_path.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(trial.TrialError, "pins differ"):
            self.run_trial(test_folder.name, test_only=True)
        self.assertEqual(len(self.helper.payloads), sends)

    def test_same_clip_failing_attestation_twice_stops_with_3(self):
        class Sticky(dict):
            def pop(self, key, *default):
                return self[key]
        self.helper.errors = Sticky(self.helper.errors)
        self.assertEqual(self.run_trial()[0], 3)
        self.assertEqual(len(list(self.trial_folder().glob("rec-*.json"))), 11)  # 10 development clips and T0
        self.assertEqual(self.verified, 2)  # no third check: the same clip failed again
        self.assertEqual(sum(p["messages"][1]["content"] == self.T1 for p in self.helper.payloads), 2)

    def test_failed_verification_sends_nothing(self):
        self.assertEqual(self.run_trial(verify=lambda: False)[0], 3)
        self.assertEqual(self.helper.payloads, [])

    def test_an_unapproved_model_is_refused_before_any_send(self):
        for model in ("glm-5.2", "gpt-oss-120b", "openai/gpt-6.1-terra"):
            with self.subTest(model=model), self.assertRaises(trial.TrialError):
                self.run_trial(model=model)
        self.assertEqual(self.helper.payloads, [])

    def test_an_openrouter_arm_needs_the_zdr_confirmation(self):
        with self.assertRaisesRegex(trial.TrialError, "ZDR-only confirmation"):
            self.run_trial(model="anthropic/claude-opus-5.5", test_only=True)
        self.assertEqual(self.helper.payloads, [])
        code, _ = self.run_trial(model="anthropic/claude-opus-5.5", test_only=True, zdr_confirmed=True,
                                 verify=lambda: self.fail("no attestation check for OpenRouter"))
        self.assertEqual(code, 0)
        manifest = json.loads((self.trial_folder() / "manifest.json").read_text())
        self.assertEqual((manifest["model"], manifest["openrouter_endpoint"]),
                         ("anthropic/claude-opus-5.5", "google-vertex/global"))

    def test_replay_refuses_a_changed_prompt_or_a_broken_append(self):
        self.assertEqual(self.run_trial()[0], 0)
        folder = self.trial_folder()
        manifest_path = folder / "manifest.json"
        manifest = json.loads(manifest_path.read_text())
        manifest_path.write_text(json.dumps(dict(manifest, prompt_sha256="0" * 64)))
        code, err = self.replay(folder)
        self.assertEqual(code, 2)
        self.assertIn("prompt differs", err)
        manifest_path.write_text(json.dumps(manifest))
        path = folder / f"{self.test[1]}.json"
        saved_clip = json.loads(path.read_text())
        saved_clip["derived_items"].append(saved(2, "Call the plumber"))  # equal Span after case folding
        path.write_text(json.dumps(saved_clip))
        code, err = self.replay(folder)
        self.assertEqual(code, 2)
        self.assertIn("append or dedup", err)

    def test_replay_refuses_a_labels_file_with_another_digest(self):
        self.assertEqual(self.run_trial()[0], 0)
        self.labels_sha = "0" * 64
        code, err = self.replay(self.trial_folder())
        self.assertEqual(code, 2)
        self.assertIn("SHA-256 differs", err)

    def four_runs(self):
        return [self.run_named(("buy milk", "Paint the fence", "Nice weather"), "2026-03-05T12:00:00+02:00"),
                self.run_named(("milk. Paint",), "2026-03-05T12:10:00+02:00"),
                self.run_named(("milk. Paint", "Nice weather"), "2026-03-05T12:20:00+02:00"),
                self.run_named(("buy milk", "Paint the fence", "Nice weather"), "2026-03-05T12:30:00+02:00")]

    def test_two_pairs_keep_first_run_todos_with_a_shared_character_and_average(self):
        names = self.four_runs()
        before = self.snapshot(self.root)
        code, report = self.vote(*names)
        self.assertEqual(code, 0)
        self.assertEqual(self.snapshot(self.root), before)
        first, second = report["pairs"]
        self.assertEqual((first["first"], first["second"], second["first"], second["second"]), tuple(names))
        # Pair 1: "milk. Paint" of run 2 supports both "buy milk" and "Paint the fence"; "Nice weather" goes.
        self.assertEqual(first["recall"]["todo"], {"labels": 4, "span_hits": 4, "typed_hits": 4})
        self.assertEqual(first["precision"], {"hits": 6, "items": 6})
        self.assertEqual((first["added_todos"], first["added_todos_no_label"]), (2, 0))
        # Pair 2: both Todos of run 3 have support; "Nice weather" has no Label.
        self.assertEqual(second["recall"]["todo"]["typed_hits"], 3)
        self.assertEqual(second["precision"], {"hits": 5, "items": 6})
        self.assertEqual((second["added_todos"], second["added_todos_no_label"]), (2, 1))
        self.assertEqual(report["mean"], {"todo_typed_hits": 3.5, "explicit_todo_typed_hits": 3.0,
                                          "precision": {"hits": 11, "items": 12},
                                          "added_todos_no_label": 0.5, "unsupported_date_fields": 0})
        self.assertEqual(report["chat_failed_clips"], {names[0]: [self.test[2]], names[1]: [], names[2]: [],
                                                       names[3]: []})
        self.assertEqual((report["variant"], report["model"]), ("m4-todo-vague", "glm-5.3-flash"))

    def test_vote_refuses_odd_counts_repeats_wrong_order_and_mixed_pins(self):
        names = self.four_runs()
        for bad in (names[:3], [names[0], names[0]], [names[1], names[0]], [names[0], names[2], names[1], names[3]]):
            with self.subTest(bad=bad):
                code, err = self.vote(*bad)
                self.assertEqual(code, 2)
        self.assertIn("even number", self.vote(*names[:3])[1])
        self.assertIn("time order", self.vote(names[1], names[0])[1])
        # A failed clip of run 1 re-sent after run 2 keeps run 1's start: accepted.
        path = self.state / names[0] / f"{self.test[2]}.json"
        saved_clip = json.loads(path.read_text())
        saved_clip["items_run"]["created_at"] = "2026-03-05T12:40:00+02:00"
        path.write_text(json.dumps(saved_clip))
        self.assertEqual(self.vote(names[0], names[1])[0], 0)
        manifest_path = self.state / names[1] / "manifest.json"
        manifest = json.loads(manifest_path.read_text())
        del manifest["clips"]  # another set-up that each clip file alone does not show
        manifest_path.write_text(json.dumps(manifest))
        code, err = self.vote(names[0], names[1])
        self.assertEqual(code, 2)
        self.assertIn("same set-up", err)

    def test_lines_count_each_rule_and_class_by_hand(self):
        places, name = self.places_and_run()
        before = self.snapshot(self.root)
        code, report = self.lines(name)
        self.assertEqual(code, 0)
        self.assertEqual(self.snapshot(self.root), before)
        self.assertEqual((report["clips"], report["minutes"], report["recorded_seconds"]), (20, round(20 / 60, 2), 20.0))
        alone, run = report["sets"]
        self.assertEqual(alone["set"], "notes2 alone")
        self.assertNotIn("drops", alone)
        self.assertEqual(alone["gate"], {"recall": 2, "span_recall": 3, "precision": {"hits": 4, "items": 4},
                                         "false_additions": 0, "added_todos": 0, "date_flags": 0})
        self.assertEqual((alone["todos_shown"], alone["todos_shown_no_todo_label"]), (2, 0))
        self.assertEqual(alone["misses"], {"todo_labels": 4, "missed": 2, "missed_by_class": 2,
                                           "covered_but_lost_in_one_to_one_match": 0, "todo_overlaps_under_half": 0,
                                           "non_todo_item_covers": 1, "non_todo_item_overlaps": 0, "no_item_near": 1})
        self.assertEqual((run["set"], run["chat_failed_clips"]), (name, 0))
        # "buy cheese" is not in the text: the literal-Span rule drops it.
        self.assertEqual(run["drops"], {"non_todo_or_inexact": 1, "todo_questions": 0})
        # Added: T0 A 0-21 (covers "buy milk"), B "fence" 26-31, C 50-62 (the place), D "cards. Nice" 43-54;
        # T1 G "ll call" 2-9, H "the plumber. Call" 9-27 (covers its Label, as the baseline Todo does);
        # E "hello 0" in a clip with no Label and no Item.
        self.assertEqual(run["gate"], {"recall": 3, "span_recall": 4, "precision": {"hits": 6, "items": 11},
                                       "false_additions": 5, "added_todos": 7, "date_flags": 0})
        # Relaxed (50% of the shorter Span): B, G (Todo Labels) and D (the memory Label) become hits.
        self.assertEqual(run["relaxed"], {"recall": 4, "span_recall": 4, "precision": {"hits": 9, "items": 11},
                                          "false_additions": 2})
        # Strict (50% of the longer Span): A is too wide for "buy milk"; H, the memo and the baseline still hit.
        self.assertEqual(run["strict"], {"recall": 2, "span_recall": 3, "precision": {"hits": 5, "items": 11},
                                         "false_additions": 6})
        self.assertEqual(run["gate_minus_strict_recall"], 1)
        self.assertEqual(run["duplicates"], {"gate": {"labels": 1, "extra": 1}, "relaxed": {"labels": 1, "extra": 2}})
        self.assertEqual(run["false_additions_per_minute"], round(5 / (20 / 60), 3))
        self.assertEqual((run["todos_shown"], run["todos_shown_no_todo_label"]), (9, 5))
        self.assertEqual(run["fragments"], {"all": 2, "on_covered_label": 1, "on_uncovered_label": 1})
        self.assertEqual(run["false_addition_classes"], {"fragments": 2, "child_places": 1, "isolated": 1, "other": 1})
        self.assertEqual((run["memory_typed"], run["memo_typed"]),
                         ({"typed_hits": 1, "labels": 1}, {"typed_hits": 0, "labels": 0}))
        # Added lengths 5, 7, 7, 11, 12, 17, 21; false additions 5, 7, 7, 11, 12; Todo Labels 8, 15, 15, 16.
        # p90 by statistics.quantiles (exclusive): (17 * -2 + 21 * 12) / 10.
        self.assertEqual(run["spans"], {"added_median": 11, "added_p90": 21.8, "false_addition_median": 7,
                                        "todo_label_median": 15.0})
        self.assertEqual(run["added_covering_2_todo_labels"], 0)
        self.assertEqual(run["misses"], {"todo_labels": 4, "missed": 1, "missed_by_class": 1,
                                         "covered_but_lost_in_one_to_one_match": 0, "todo_overlaps_under_half": 1,
                                         "non_todo_item_covers": 0, "non_todo_item_overlaps": 0, "no_item_near": 0})

    def test_lines_vote_pairs_and_refuse_a_class_file_with_no_place(self):
        places, name = self.places_and_run()
        code, report = self.lines(places, name, pairs=True)
        self.assertEqual(code, 0)
        voted = report["sets"][-1]
        self.assertEqual((voted["set"], voted["first"], voted["second"]), ("vote", places, name))
        self.assertNotIn("drops", voted)
        # Both Todos of the places run have support in the run under test: "Nice weather" and "hello 0".
        self.assertEqual((voted["gate"]["added_todos"], voted["gate"]["false_additions"]), (2, 2))
        self.assertEqual(voted["false_addition_classes"],
                         {"fragments": 0, "child_places": 1, "isolated": 1, "other": 0})
        self.assertIn("even number", self.lines(name, pairs=True)[1])
        (self.state / places / trial.PLACES_FILE).write_text(f"add\t{self.test[0]}\tit-99\tmodel\n")
        code, err = self.lines(name)
        self.assertEqual(code, 2)
        self.assertIn("class file", err)


class ImportLags(LabelsBase):
    def setUp(self):
        super().setUp()
        self.trial_folder = self.state / "saved-run"
        self.trial_folder.mkdir(mode=0o700, parents=True)
        self.pins = {"model": "glm-5.3", "reasoning": "low", "name_list_sha256": "a" * 64}
        self.variant = "m4-todo-span-child"

    def manifest(self, test, development=()):
        data = {**self.pins, "variant": self.variant,
                "groups": {"test": test, "development": list(development)},
                "transcriptions": {rec_id: "tr-1" for rec_id in test}}
        (self.trial_folder / "manifest.json").write_text(json.dumps(data), encoding="utf-8")

    def store_times(self, recorded, imported, run_time, *, conflict=False):
        rec_id = self.add((MARKER,))
        path = self.folder / f"{rec_id}.json"
        record = json.loads(path.read_text(encoding="utf-8"))
        record["sources"][0].update(imported_at=imported, file_mtime_raw="2001-01-01T00:00:00Z")
        record["sources"].append(dict(record["sources"][0], imported_at="2026-03-06T12:00:00+02:00"))
        record["time"] = {"recorded_at_status": "clock-checked", "recorded_at_conflict": conflict}
        if recorded is not None:
            record["time"]["recorded_at_candidate"] = recorded
        record["items_run"] = {"created_at": "2026-03-05T13:00:00+02:00", "gist": MARKER}
        path.write_text(json.dumps(record), encoding="utf-8")
        run = {**self.pins, "transcription_id": "tr-1", "prompt": self.variant, "where": "cloud",
               "created_at": run_time, "gist": MARKER}
        output = self.trial_folder / f"{rec_id}.json"
        output.write_text(json.dumps({"items_run": run, "derived_items": [{"span": MARKER}]}), encoding="utf-8")
        return rec_id

    def lags(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = trial.main(["--archive", str(self.root), "lags", self.trial_folder.name])
        self.assertNotIn(MARKER, out.getvalue() + err.getvalue())
        return code, out.getvalue(), err.getvalue()

    def test_cli_measures_only_test_records_using_the_saved_run(self):
        a = self.store_times("2026-03-05T12:58:00+03:00", "2026-03-05T10:00:00Z", "2026-03-05T12:01:00+02:00")
        b = self.store_times("2026-03-05T08:54:00-01:00", "2026-03-05T12:00:00+02:00", "2026-03-05T09:05:00-01:00")
        c = self.store_times(None, "2026-03-05T12:00:00+02:00", "2026-03-05T10:03:00Z")
        d = self.store_times("2026-03-05T08:00:00+02:00", "2026-03-05T12:00:00+02:00",
                             "2026-03-05T10:07:00Z", conflict=True)
        dev, outside = self.add((MARKER,)), self.add((MARKER,))
        for rec_id in (dev, outside):
            (self.folder / f"{rec_id}.json").write_text(MARKER, encoding="utf-8")
            (self.trial_folder / f"{rec_id}.json").write_text(MARKER, encoding="utf-8")
        self.sample([dev], [a, b, c, d])
        self.manifest([a, b, c, d], [dev])
        before = self.snapshot(self.tmp)

        code, out, err = self.lags()

        self.assertEqual((code, err), (0, ""))
        self.assertEqual(json.loads(out), {
            "recorded_to_imported": {"count": 2, "median_seconds": 240, "max_seconds": 360},
            "without_trusted_recorded_time": 2,
            "imported_to_items": {"count": 4, "median_seconds": 240, "max_seconds": 420},
        })
        self.assertEqual(self.snapshot(self.tmp), before)

    def test_empty_sample_has_counts_and_no_durations(self):
        (self.labels_dir / "sample.jsonl").write_text("", encoding="utf-8")
        self.manifest([])

        code, out, err = self.lags()

        empty = {"count": 0, "median_seconds": None, "max_seconds": None}
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(json.loads(out), {"recorded_to_imported": empty, "without_trusted_recorded_time": 0,
                                           "imported_to_items": empty})

    def test_refuses_a_mismatched_sample_or_incomplete_run(self):
        rec_id = self.add((MARKER,))
        self.sample([], [rec_id])
        for test_ids, error in (([], "The test clips differ from the trial's."),
                                ([rec_id], "A lag input is missing or is not a regular file.")):
            with self.subTest(test_ids=test_ids):
                self.manifest(test_ids)
                self.assertEqual(self.lags(), (2, "", error + "\n"))

    def test_refuses_a_trial_folder_that_others_can_read(self):
        rec_id = self.store_times(None, "2026-03-05T12:00:00+02:00", "2026-03-05T10:03:00Z")
        self.sample([], [rec_id])
        self.manifest([rec_id])
        self.assertEqual(self.lags()[0], 0)  # the inputs are good: only the folder mode can refuse them
        self.trial_folder.chmod(0o755)
        self.assertEqual(self.lags(), (2, "", "The trial folder is not a private folder (mode 700).\n"))

    def test_refuses_bad_run_metadata_without_echoing_it(self):
        rec_id = self.store_times(None, "2026-03-05T12:00:00+02:00", MARKER)
        self.sample([], [rec_id])
        self.manifest([rec_id])
        self.assertEqual(self.lags(), (2, "", "The trial stopped during validation or I/O (ValueError).\n"))

        path = self.trial_folder / f"{rec_id}.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["items_run"].update(created_at=RUN, transcription_id="tr-2")
        path.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(self.lags(), (2, "", "A lag input differs from the trial pins.\n"))

    def test_refuses_missing_sample_and_invalid_record_without_echoing_paths(self):
        rec_id = self.add((MARKER,))
        self.manifest([rec_id])
        self.assertEqual(self.lags(), (2, "", "The Archive, State root or sample is unreadable.\n"))

        self.sample([], [rec_id])
        (self.folder / f"{rec_id}.json").write_text(json.dumps({"id": rec_id, "sources": [], "time": {}}),
                                                    encoding="utf-8")
        self.assertEqual(self.lags(), (2, "", "A test Record has invalid time metadata.\n"))

    def test_usage_errors_do_not_echo_arguments(self):
        private_values = (str(self.root), "rec-0123456789abcdef", MARKER)
        for args in ([self.trial_folder.name, *private_values],
                     [self.trial_folder.name, f"--help={MARKER}"], []):
            with self.subTest(args=args):
                out, err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    with self.assertRaises(SystemExit) as exit_error:
                        trial.main(["--archive", str(self.root), "lags", *args])
                self.assertEqual(exit_error.exception.code, 2)
                self.assertEqual(out.getvalue(), "")
                self.assertIn("Invalid arguments for lags. Use lags --help.", err.getvalue())
                for value in private_values:
                    self.assertNotIn(value, err.getvalue())


class HoldoutClips(TrialBase):
    """A test-only Round 2 sample (ADR 0005 (ak)): 0 development and 19 test clips (3 + 16). Sizes by hand."""

    DEV, HELLO = 0, 16

    def test_a_test_only_run_sends_and_saves_the_19_clips(self):
        self.assertEqual(len(self.test), 19)
        before = self.snapshot(self.root)
        code, out = self.run_trial(test_only=True)
        self.assertEqual(code, 0)
        self.assertIn("0 saved, 19 pending.", out)
        self.assertEqual(self.snapshot(self.root), before)
        self.assertEqual(len(self.helper.payloads), 20)  # 19 clips, T1 twice (attestation failure, then resume)
        folder = self.trial_folder()
        self.assertEqual(sorted(path.stem for path in folder.glob("rec-*.json")), sorted(self.test))
        manifest = json.loads((folder / "manifest.json").read_text())
        self.assertEqual((manifest["clips"], manifest["groups"]), ("test", {"development": [], "test": self.test}))

    def test_a_full_run_on_a_test_only_sample_is_refused_before_any_send(self):
        with self.assertRaisesRegex(trial.TrialError, "needs --test-only"):
            self.run_trial()
        self.assertEqual((self.helper.payloads, self.verified), ([], 0))
        self.assertEqual(list(self.state.iterdir()), [])

    def segments(self, rec_id, ends):
        """Give the newest Transcription of a Record these segment ends (Whisper order: the last end is the latest)."""
        path = records.find_record_path(self.archive, rec_id)
        record = records.load_record(path)
        record["transcriptions"][-1]["segments"] = [
            {"start": 0.0, "end": end, "text": "x", "avg_logprob": -0.3, "no_speech_prob": 0.01} for end in ends]
        path.write_text(json.dumps(record), encoding="utf-8")

    def round_2_labels(self):
        """The same hand-written Labels, moved to a path that is not labels/test.jsonl, with a new digest."""
        body = self.labels_file.read_bytes()
        self.labels_file.unlink()
        self.labels_file = self.labels_dir / "round-2" / "test-draft.jsonl"
        self.labels_file.parent.mkdir(mode=0o700)
        self.labels_file.write_bytes(body)
        os.chmod(self.labels_file, 0o600)
        self.labels_sha = hashlib.sha256(body).hexdigest()

    def test_replay_scores_the_19_clips_on_labels_at_any_path_by_hand(self):
        self.segments(self.test[3], (2.5, 7.25))  # 7.25 s
        self.segments(self.test[4], ())  # no segment: 0 s
        self.round_2_labels()
        self.assertEqual(self.run_trial(test_only=True)[0], 0)
        code, report = self.replay(self.trial_folder())
        self.assertEqual(code, 0, report)
        self.assertEqual((report["clips"], report["labels_sha256"]), (19, self.labels_sha))
        self.assertEqual(report["recorded_seconds"], 24.25)  # 17 clips of 1.0 s, 7.25 s and 0 s
        # T0: "buy milk" and "Paint the fence" added and hit, "Nice weather" added with no Label; T1 hit by the
        # baseline; T2 keeps its baseline after the offline chat.
        self.assertEqual(report["recall"], {"explicit_todo": {"labels": 3, "span_hits": 3, "typed_hits": 3},
                                            "todo": {"labels": 4, "span_hits": 4, "typed_hits": 4}})
        self.assertEqual(report["precision"], {"hits": 6, "items": 7})
        self.assertEqual((report["added_todos"], report["added_todos_no_label"]), (3, 1))
        self.assertEqual(report["chat_failed_clips"], [self.test[2]])

    def test_replay_refuses_labels_of_other_clips_and_a_folder_of_another_sample(self):
        self.assertEqual(self.run_trial(test_only=True)[0], 0)
        folder = self.trial_folder()
        # Round-1 Labels: lines for clips that are not in this sample, with their own correct digest.
        other = [self.add((f"{MARKER} round one {n}.",)) for n in range(19)]
        body = self.write("test", [line(rec_id, []) for rec_id in other])
        self.labels_sha = hashlib.sha256(body).hexdigest()
        code, err = self.replay(folder)
        self.assertEqual(code, 2)
        self.assertIn("The Labels file has 19 problems and 19 missing clips.", err)
        # The trial folder of one sample is refused after the sample changes (step 3 writes a new one).
        self.sample([], other)
        code, err = self.replay(folder)
        self.assertEqual(code, 2)
        self.assertIn("test clips differ", err)

    def test_another_test_only_size_is_refused(self):
        for test in (self.test[:18], self.test + [self.add((f"{MARKER} extra.",))]):
            self.sample([], test)
            with self.assertRaisesRegex(trial.TrialError, "approved size"):
                self.run_trial(test_only=True)
        self.assertEqual(self.helper.payloads, [])

    def test_a_mixed_sample_of_another_size_is_refused(self):
        self.sample(self.test[:1], self.test[1:])  # 1 + 18: neither the Tuning clips nor a test-only sample
        with self.assertRaisesRegex(trial.TrialError, "approved size"):
            self.run_trial(test_only=True)
        self.assertEqual(self.helper.payloads, [])

    # Slice 4: the child-place proxy. Hand values as in test_lines_count_each_rule_and_class_by_hand (same T0, T1
    # spans): false additions B "fence", G "ll call" (fragments), C "Nice weather" (the place), D "cards. Nice"
    # (other), E "hello 0" (isolated).
    def pin_places_to_other_clips(self):
        """The class folder pins the test clips of another sample, as the round-1 folder does after step 3."""
        path = self.state / trial.PLACES_FOLDER / "manifest.json"
        manifest = json.loads(path.read_text())
        manifest["groups"]["test"] = [self.add((f"{MARKER} round one {n}.",)) for n in range(20)]
        path.write_text(json.dumps(manifest))

    def test_lines_show_the_child_places_absent_on_clips_other_than_the_tuning_clips(self):
        places, name = self.places_and_run()
        self.pin_places_to_other_clips()
        (self.state / places / trial.PLACES_FILE).write_text("broken\n")  # never read for other clips
        before = self.snapshot(self.root)
        code, report = self.lines(name)
        self.assertEqual(code, 0, report)
        self.assertEqual(self.snapshot(self.root), before)
        self.assertEqual((report["clips"], report["recorded_seconds"]), (19, 19.0))
        alone, run = report["sets"]
        self.assertIsNone(alone["false_addition_classes"]["child_places"])
        self.assertEqual(run["false_addition_classes"],
                         {"fragments": 2, "child_places": None, "isolated": 2, "other": 1})
        self.assertEqual(run["gate"]["false_additions"], 5)
        self.assertEqual(run["false_additions_per_minute"], round(5 / (19 / 60), 3))

    def test_lines_keep_the_child_places_on_the_clips_of_the_class_folder(self):
        places, name = self.places_and_run()
        code, report = self.lines(name)
        self.assertEqual(code, 0, report)
        self.assertEqual(report["sets"][1]["false_addition_classes"],
                         {"fragments": 2, "child_places": 1, "isolated": 1, "other": 1})
        # On the same clips a broken class file still stops the lines: it never turns into an absent line.
        (self.state / places / trial.PLACES_FILE).write_text(f"add\t{self.test[0]}\tit-99\tmodel\n")
        code, err = self.lines(name)
        self.assertEqual(code, 2)
        self.assertIn("class file", err)

    def test_lines_stop_when_the_class_folder_of_these_clips_cannot_load(self):
        places, name = self.places_and_run()
        path = self.state / places / "manifest.json"
        manifest = json.loads(path.read_text())
        manifest["prompt_sha256"] = "0" * 64  # same clips, another fault: it must stop, not show an absent line
        path.write_text(json.dumps(manifest))
        code, err = self.lines(name)
        self.assertEqual(code, 2)
        self.assertIn("prompt differs", err)
