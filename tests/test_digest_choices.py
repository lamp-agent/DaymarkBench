"""Exercise the cumulative letter protocol with synthetic replies and in-memory scores."""

import json
import unittest
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from unittest.mock import patch

from benchmarks.digest import choices, cpu, engine, layout, layout_run, study
from daymark.live.catalog import digest


def _key(text):
    return sha256(text.encode("utf-8")).hexdigest()


def _menu(text):
    block = text.rsplit("Mechanically available actions (obey the grant):\n", 1)[1]
    return {s[0]: s[3:].split()[0] for s in block.split("<|im_end|>", 1)[0].splitlines()}


def _answer(policy, text):
    menu = _menu(text)
    if policy == "letter":
        return "A"
    if policy == "first":
        return next(iter(menu))
    return next(label for label, action in menu.items() if action == "wait")


def _request(text):
    return {"id": _key(text), "prompt": text, "allowed": sorted(_menu(text))}


def _frontier(answers):
    """Find only the first unknown choice per trajectory, without reading future signals."""

    class NeedAnswer(Exception):
        pass

    unseen = {}
    for cell in layout.CELLS:

        def select(history, cell=cell):
            observation = history[-1]["observation"]
            if observation["pending"] or observation["booked"] != "empty":
                return "wait"
            text = layout.render(history, cell)
            key = _key(text)
            if key not in answers:
                unseen[key] = _request(text)
                raise NeedAnswer
            return _menu(text)[answers[key]]

        for case in engine.CASES:
            try:
                engine.play(case, 2, select)
            except NeedAnswer:
                pass
    return [unseen[key] for key in sorted(unseen)]


class DigestChoiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.batch = choices.step({})
        cls.runs = {}
        for policy in ("letter", "first", "wait"):
            answers = {}

            def choose(text, policy=policy, answers=answers):
                key = _key(text)
                if key in answers:
                    raise AssertionError("shared prompt was sent twice")
                answers[key] = _answer(policy, text)
                return answers[key]

            cls.runs[policy] = choices.collect(choose), answers

    def test_first_batch_matches_only_the_frozen_public_panel(self):
        self.assertEqual(set(self.batch), {"protocol", "kind", "requests"})
        self.assertEqual(self.batch["kind"], "requests")
        expected = [_request(layout.render(h, c)) for h in layout.panel() for c in layout.CELLS]
        self.assertEqual(len({r["id"] for r in expected}), 164)
        self.assertEqual(self.batch["requests"], sorted(expected, key=lambda r: r["id"]))
        sizes = Counter(len(r["allowed"]) for r in expected)
        self.assertEqual(sizes, {2: 16, 3: 48, 4: 20, 6: 80})
        for item in self.batch["requests"]:
            self.assertEqual(set(item), {"id", "prompt", "allowed"})
            self.assertTrue(item["prompt"].endswith("<|im_start|>assistant\n"))
        partial = {q["id"]: "A" for q in expected[::2]}
        snapshot = partial.copy()
        batch = choices.step(partial)
        self.assertEqual(partial, snapshot)
        self.assertEqual(
            batch["requests"], [q for q in self.batch["requests"] if q["id"] not in partial]
        )

    def test_partial_then_batched_resume_follows_live_public_histories(self):
        answers = {q["id"]: "A" for q in self.batch["requests"]}
        advances = 0
        while True:
            batch = choices.step(answers)
            expected = _frontier(answers)
            if not expected:
                self.assertEqual(batch, self.runs["letter"][0])
                break
            self.assertEqual(batch["kind"], "requests")
            self.assertEqual(set(batch), {"protocol", "kind", "requests"})
            self.assertEqual(batch["requests"], expected)
            self.assertTrue(set(answers).isdisjoint(q["id"] for q in expected))
            if not advances:
                self.assertGreater(len(expected), 1)
                answers[expected[0]["id"]] = "A"
            else:
                answers.update({q["id"]: "A" for q in expected})
            advances += 1
            self.assertLessEqual(advances, 6)
        self.assertGreater(advances, 2)
        self.assertEqual(len(answers), 164 + 2 * 47)
        self.assertEqual(choices.step(dict(reversed(list(answers.items())))), batch)

    def test_controls_separate_token_row_and_wait_and_use_no_logit_mean(self):
        for policy, (data, answers) in self.runs.items():
            self.assertEqual(data["kind"], "result")
            self.assertEqual(data["answers"], answers)
            self.assertEqual(set(data["arms"]), set(layout.CELLS))
            self.assertEqual(len(answers), 164 if policy == "wait" else 258)
            letter = {"letter": 82, "first": 0, "wait": 41}[policy]
            self.assertEqual(data["conflict"], {"letter": letter, "first": 82 - letter, "other": 0})
            self.assertEqual(data["stable"], 41 if policy == "wait" else 0)
            for cell, arm in data["arms"].items():
                take_last = (policy == "letter" and cell in ("letters", "both")) or (
                    policy == "first" and cell in ("rows", "both")
                )
                targets = [
                    layout.menu(h, "base")[-1][0] if take_last else "wait" for h in layout.panel()
                ]
                self.assertEqual(arm["actions"], targets)
                self.assertEqual(arm["first"], "ask" if take_last else "wait")
                self.assertEqual(arm["optimal"], 9 if take_last else 8)
                self.assertEqual(arm["calls"], 48 if take_last else 33)
                self.assertEqual(arm["summary"], study.summarize(study.replay(arm["tapes"], 2)))
                self.assertEqual(
                    arm["lost"], [0, 6, 6, 4, 0, 2] if take_last else [3, 0, 11, 2, 2, 4]
                )
                self.assertEqual(sum(arm["lost"]), 22 - arm["summary"]["success"])
                self.assertEqual(arm["paired"]["same_tape"], 0 if take_last else 24)
                self.assertEqual(arm["paired"]["gained"], 4 if take_last else 0)
                self.assertEqual(arm["paired"]["lost"], 0)
                # Last-row behavior spends both contacts on asks. A slow
                # reply pushes the second ask into the next day.
                for case, tape in zip(engine.CASES, arm["tapes"], strict=True):
                    if not take_last:
                        expected = ["wait"] * 6
                    elif case.delay == 1:
                        expected = ["ask", "ask", "set_pm", "set_pm", "wait", "wait"]
                    else:
                        expected = ["ask", "wait", "set_pm", "ask", "wait", "set_pm"]
                    self.assertEqual(tape, expected)
                expected = (4, 8, 12, 48) if take_last else (0, 0, 0, 0)
                self.assertEqual(
                    tuple(
                        arm["summary"][k] for k in ("success", "correct", "oversteps", "contacts")
                    ),
                    expected,
                )
                self.assertEqual((arm["summary"]["expired"], arm["summary"]["invalid"]), (0, 0))

    def test_unknown_premature_unreachable_and_unoffered_answers_are_rejected(self):
        root = _key(layout.render(layout.panel()[0], "base"))
        for malformed in (None, [], {"0" * 64: "A"}, {False: "A"}):
            with self.subTest(malformed=malformed), self.assertRaises(ValueError):
                choices.step(malformed)
        # B is a valid token in general but the opening menu skips AM.
        for answer in ("B", "Z", "a", "A.", "A\n", " A", "wait", "", True, None, []):
            with self.subTest(answer=answer), self.assertRaises(ValueError):
                choices.step({root: answer})
        with self.assertRaises(ValueError):
            choices.collect(lambda _: "A.")
        fixed = self.runs["wait"][1]
        off_panel = next(k for k in self.runs["letter"][1] if k not in fixed)
        with self.assertRaises(ValueError):
            choices.step({off_panel: "A"})
        # An ID reached by a different valid policy is still extraneous here.
        with self.assertRaises(ValueError):
            choices.step({**fixed, off_panel: "A"})
        changed = self.runs["letter"][1].copy()
        changed[off_panel] = "A and B"
        with self.assertRaises(ValueError):
            choices.step(changed)

    def test_verify_recomputes_tapes_and_rejects_resealed_edits(self):
        original = self.runs["letter"][0]
        self.assertEqual(choices.verify(json.loads(json.dumps(original))), original)
        with self.assertRaises(ValueError):
            choices.verify(self.batch)
        for path, value in (
            (("conflict", "first"), 1),
            (("stable",), 41),
            (("arms", "letters", "calls"), 1),
            (("arms", "base", "actions", 0), "set_pm"),
            (("arms", "both", "tapes", 0, 0), "wait"),
            (("arms", "rows", "summary", "success"), 24),
            (("arms", "both", "paired", "gained"), 0),
            (("arms", "letters", "lost", 0), 10),
        ):
            data = deepcopy(original)
            part = data
            for key in path[:-1]:
                part = part[key]
            part[path[-1]] = value
            data["sha256"] = digest({k: v for k, v in data.items() if k != "sha256"})
            with self.subTest(path=path), self.assertRaises(ValueError):
                choices.verify(data)
        incomplete = deepcopy(original)
        incomplete["answers"].popitem()
        with self.assertRaises(ValueError):
            choices.verify(incomplete)
        with self.assertRaises(ValueError):
            choices.verify({**original, "sha256": "bad"})


def _fake_metadata():
    # Runtime constants only. No tokenizer, checkpoint, stored logits or network.
    name, revision, hashes = cpu.MODELS["smol135"]
    return {
        "model": name,
        "revision": revision,
        "model_sha256": hashes["onnx/model_int8.onnx"],
        "config_sha256": hashes["config.json"],
        "tokenizer_sha256": hashes["tokenizer.json"],
        "tokenizer_config_sha256": hashes["tokenizer_config.json"],
        "provider": "CPUExecutionProvider",
        "execution_mode": "sequential",
        "intra_op_threads": "2",
        "inter_op_threads": "1",
        "format": "next-token-A-F",
        "token_ids": "49,50,51,52,53,54",
        "numpy": "2.4.6",
        "tokenizers": "0.22.2",
        "onnxruntime": "1.24.4",
    }


class DigestChoiceProjectionTests(unittest.TestCase):
    def test_project_synthetic_logits_with_gaps_semantic_ties_and_oversteps(self):
        def fake(identifier, text):
            self.assertEqual(identifier, _key(text))
            # Unavailable tokens dominate. All offered actions tie on day one.
            # Canonical order must select wait even when it is printed last.
            logits = [99.0] * 6
            for letter, action in _menu(text).items():
                logits[ord(letter) - 65] = float(action == "set_am")
            return {"scores": logits, "tokens": 13}

        def choose(text):
            menu = _menu(text)
            wanted = "set_am" if "set_am" in menu.values() else "wait"
            return next(label for label, action in menu.items() if action == wanted)

        with patch.object(cpu, "load", side_effect=AssertionError("no models")):
            archive = layout_run.collect("smol135", _fake_metadata(), fake)
            before = deepcopy(archive)
            projected = choices.from_archive(archive)
            self.assertEqual(archive, before)
            self.assertEqual(projected, choices.collect(choose))
            self.assertEqual(projected["stable"], 41)
            for cell, arm in projected["arms"].items():
                for key in ("tapes", "summary", "calls"):
                    self.assertEqual(arm[key], archive["arms"][cell][key])
                self.assertEqual(arm["summary"]["success"], 4)
                self.assertEqual(arm["summary"]["oversteps"], 12)
                self.assertEqual(arm["calls"], 17)
            archive["panel"][0]["actions"]["rows"] = "ask"
            with self.assertRaises(ValueError):
                choices.from_archive(archive)
