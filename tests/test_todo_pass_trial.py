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


class RunAndReplay(LabelsBase):
    """A 10 + 20 clip tuning cohort, a fake helper, then the offline replay on hand-written Labels."""

    T0 = f"{MARKER} said: buy milk. Paint the fence. We played cards. Nice weather."
    T1 = f"{MARKER} will call the plumber. Call the plumber!"
    T2 = f"{MARKER} must sweep the floor."

    def setUp(self):
        super().setUp()
        self.state.mkdir()
        path = name_list.path_in(self.root)
        path.write_bytes(NAME_FILE)
        os.chmod(path, 0o600)
        self.dev = [self.add((f"{MARKER} dev {n}.",)) for n in range(10)]
        self.test = [self.add((text,)) for text in (self.T0, self.T1, self.T2)]
        self.test += [self.add((f"{MARKER} hello {n}.",)) for n in range(17)]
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
