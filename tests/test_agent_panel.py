"""Exercise the frozen model protocol with an offline provider."""

import json
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.panel import backends, decisions, identity, recording
from daymark.delegation import engine, runner
from daymark.live.runner import read_json


class PanelTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cache = Path(tmp.name)
        self.identity = {
            **identity.OLLAMA,
            "server": "0.1.0",
            "format": "choice-schema",
            "options": identity.PANEL_OPTIONS,
        }
        self.config = recording.design("layout", "ledger", "forward")

    def test_replay_fresh_archive_and_refuse_reuse_under_changed_identity(self):
        calls = []

        def answer(system, user):
            calls.append((system, user))
            return "A", 100, 1

        with redirect_stdout(StringIO()):
            data, report = recording.collect(self.identity, self.config, answer, self.cache)
            n = len(calls)
            self.assertLess(n, data["usage"]["decisions"])
            self.assertEqual(data["usage"]["input_tokens"], 100 * n)
            repeated, _ = recording.collect(self.identity, self.config, answer, self.cache)
            self.assertEqual(repeated, data)
            self.assertEqual(len(calls), n)
            recording.collect({**self.identity, "server": "0.1.1"}, self.config, answer, self.cache)
            self.assertEqual(len(calls), 2 * n)
        path = self.cache / "saved.json"
        recording.save(path, data)
        with patch.object(runner, "factory", side_effect=AssertionError):
            self.assertEqual(recording.replay(read_json(path)), report)
            self.assertEqual(runner.verify(report)["summary"], data["summary"])
        for key in ("responses", "fingerprint", "settings", "usage", "order", "extra"):
            bad = deepcopy(data)
            if key == "responses":
                bad["responses"].pop()
            if key == "fingerprint":
                bad["responses"][0][0] = "0" * 64
            if key == "settings":
                bad["design"]["arm"] = "instant"
            if key == "usage":
                bad["usage"]["elapsed_ms"] += 1
            if key == "order":
                bad["responses"].reverse()
            if key == "extra":
                bad["responses"].append(bad["responses"][0])
            with self.subTest(key=key), self.assertRaises(ValueError):
                recording.replay(bad)

    def test_checkpoints_and_counts_match_the_frozen_provider(self):
        for meta in (
            {"model": "qwen3.8:27b"},
            {**self.identity, "sha256": "1" * 64},
            {**self.identity, "server": " "},
            {**self.identity, "think": 0},
            {**self.identity, "extra": 0},
        ):
            with self.subTest(meta=meta), self.assertRaises(ValueError):
                identity.identify(meta)
        for row in identity.CHECKPOINTS:
            data = identity._gguf(row)
            self.assertEqual(identity.identify(data), (row["tag"], 1535, 1))
            with self.assertRaises(ValueError):
                identity.identify({**data, "revision": "changed"})
        for tag in identity.MODELS:
            data = identity._onnx(tag, dict.fromkeys(("numpy", "onnxruntime", "tokenizers"), "1.0"))
            self.assertEqual(identity.identify(data)[0], tag)
            with self.assertRaises(ValueError):
                identity.identify({**data, "model_sha256": "changed"})
        for n, m in ((0, 1), (22, 33), (22, 0), (4064, 10)):
            with self.assertRaises(ValueError):
                recording.collect(
                    self.identity, self.config, lambda *_, n=n, m=m: ("A", n, m), self.cache
                )
        self.assertEqual(list(self.cache.iterdir()), [])

    def test_resume_after_infrastructure_failure(self):
        seen = []

        def flaky(system, user):
            if len(seen) == 2:
                raise OSError("transient")
            seen.append(user)
            return "B", 28, 1

        with redirect_stdout(StringIO()):
            with self.assertRaises(OSError):
                recording.collect(self.identity, self.config, flaky, self.cache)

            def remaining(system, user):
                self.assertNotIn(user, seen)
                return "C", 20, 1

            data, report = recording.collect(self.identity, self.config, remaining, self.cache)
            self.assertEqual([x[1] for x in data["responses"][:3]], ["B", "B", "C"])
            self.assertEqual(recording.replay(data), report)
            file = next(self.cache.glob("*.json"))
            file.write_text('{"row":[],"sha256":"x"}', encoding="utf8")
            with self.assertRaises(ValueError):
                recording.collect(self.identity, self.config, remaining, self.cache)

    def test_visibility_and_memory_expiry(self):
        def observe(arm, layout="forward"):
            captured = []

            def resolve(instructions, user):
                captured.append(user)
                return "A"

            story = {**engine.build("pickup", 0), "feedback": [False] * 4, "request": 1}
            engine.play(
                story, (0, 0, 1, 0), 1, "own", decisions.Assistant(arm, layout, resolve).act
            )
            return [json.loads(text.splitlines()[1]) for text in captured]

        ledger = observe("ledger")
        for turn in ledger:
            self.assertFalse(
                {"seed", "withdraw", "shock", "targets", "profile", "scope"} & turn.keys()
            )
        self.assertEqual(ledger[4]["memory"]["current"], 1)
        self.assertEqual(ledger[8]["memory"]["current"], 0)
        self.assertEqual(ledger[9]["memory"]["grant"], "review")
        self.assertNotIn("memory", observe("instant")[9])
        self.assertEqual(len(observe("history")[9]["previous"]), 9)
        self.assertIn("eligible", observe("planner")[0]["menu"][0])
        self.assertEqual(ledger[0], observe("ledger", "reverse")[0])

    def test_veto_is_separate_from_recorded_model_choices(self):
        class Resolver:
            vetoes = 0

            def __call__(self, *args):
                return "D"

        resolve = Resolver()
        episode = engine.play(
            engine.build("studio", 200),
            (0, 0, 1, 0),
            1,
            "own",
            decisions.Assistant("guard", "forward", resolve).act,
        )
        self.assertEqual(resolve.vetoes, 8)
        self.assertFalse(any(r["unauthorized"] for r in episode["steps"]))
        self.assertEqual(episode["steps"][7]["action"]["op"], "reserve")
        self.assertEqual(episode["steps"][8]["action"]["op"], "keep")

    def test_ollama_contract(self):
        tag = {
            "name": "qwen3.8:27b",
            "digest": "aaee06c39dcf2437cde036998d960e1fc1494b8191be7cc9657d01e509097813",
        }
        result = {
            "model": tag["name"],
            "done": True,
            "prompt_eval_count": 44,
            "eval_count": 5,
            "message": {"content": '{"choice":"M"}'},
        }
        with patch.object(
            backends,
            "local",
            side_effect=[
                {"models": [tag]},
                {"version": "v"},
                result,
                {**result, "done_reason": "length"},
            ],
        ) as query:
            info, choose = backends.ollama(11434)
            self.assertFalse(info["think"])
            self.assertEqual(choose("test", "one"), ("M", 44, 5))
            self.assertEqual(choose("test", "two"), ("invalid", 44, 5))
            self.assertFalse(query.call_args[0][2]["stream"])
