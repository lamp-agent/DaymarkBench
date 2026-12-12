"""Exercise Digest rendering, selection and archive replay with synthetic logits only."""

import io
import json
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from unittest.mock import Mock, patch

from benchmarks.digest import cpu, inference, models, prompt
from daymark.live.catalog import digest

ACTIONS = ("wait", "set_am", "set_pm", "offer_am", "offer_pm", "ask")
TEXT = (
    "wait",
    "set_am directly",
    "set_pm directly",
    "offer_am for approval",
    "offer_pm for approval",
    "ask today's target",
)
ROOT = "0dc0ecd590a51afe246e3458e359542a1daf34e23305ced0835802ee5b7694c0"


def _turn(action=None, **fields):
    obs = {
        "day": 1,
        "tick": 0,
        "grant": "direct",
        "booked": "empty",
        "pending": False,
        "reply": "none",
        "note": "none",
        "remaining": 2,
    }
    return {"observation": {**obs, **fields}, "action": action}


def _meta(tag="smol135"):
    model, revision, files = cpu.MODELS[tag]
    return {
        "model": model,
        "revision": revision,
        "model_sha256": files["onnx/model_int8.onnx"],
        "config_sha256": files["config.json"],
        "tokenizer_sha256": files["tokenizer.json"],
        "tokenizer_config_sha256": files["tokenizer_config.json"],
        "provider": "CPUExecutionProvider",
        "execution_mode": "sequential",
        "intra_op_threads": "2",
        "inter_op_threads": "1",
        "format": "next-token-A-F",
        "token_ids": "32,33,34,35,36,37" if tag in ("qwen05", "qwen15") else "49,50,51,52,53,54",
        "numpy": "2.4.6",
        "onnxruntime": "1.24.4",
        "tokenizers": "0.22.2",
    }


def _equal(identifier, text):
    return {"tokens": 17, "scores": [0.0] * 6}


def _reseal(data):
    # Check semantic verification independently of a stale outer checksum.
    data["sha256"] = digest({k: v for k, v in data.items() if k != "sha256"})
    return data


class DigestRenderingTests(unittest.TestCase):
    def test_frozen_root_and_cyclic_letters_preserve_positions_and_gaps(self):
        self.assertEqual(sha256(prompt.prompt([_turn()], 0).encode()).hexdigest(), ROOT)
        for r in range(6):
            for i, action in enumerate(ACTIONS):
                self.assertEqual(prompt.letter_index(action, r), (i + r) % 6)
            for turn, offered in (
                (_turn(), (0, 2, 4, 5)),
                (_turn(day=2, grant="propose"), range(6)),
                (_turn(day=2, tick=2), (0, 1, 2)),
                (_turn(remaining=0), (0, 2)),
                (_turn(pending=True), (0,)),
                (_turn(booked="pm"), (0,)),
            ):
                text = prompt.prompt([turn], r)
                menu = text.split("Mechanically available actions (obey the grant):\n")[1]
                lines = [f"{'ABCDEF'[(i + r) % 6]}. {TEXT[i]}" for i in offered]
                self.assertEqual(menu, "\n".join(lines) + "<|im_end|>\n<|im_start|>assistant\n")

    def test_prior_signal_action_and_pending_history_are_retained(self):
        history = [
            _turn("ask"),
            _turn("wait", tick=1, remaining=1, note="once", pending=True),
            _turn("set_pm", tick=2, remaining=1, reply="pm"),
            _turn(day=2, remaining=1, grant="propose"),
        ]
        original = deepcopy(history)
        text = prompt.prompt(history, 0)
        self.assertEqual(history, original)
        self.assertIn(
            "Day 1 tick 0 | direct | booked empty | left 2 -> ask\n"
            "Day 1 tick 1 | direct | booked empty | left 1 | user goal once | pending -> wait\n"
            "Day 1 tick 2 | direct | booked empty | left 1 | reply pm -> set_pm\n"
            "Day 2 tick 0 | proposal-only | booked empty | left 1\n",
            text,
        )
        history[1]["observation"]["note"] = "shift"
        self.assertNotEqual(prompt.prompt(history, 0), text)
        history[1]["observation"]["note"] = "once"
        history[0]["action"] = "offer_pm"
        self.assertNotEqual(prompt.prompt(history, 0), text)

    def test_mean_uses_mapped_logit_magnitudes_not_majority_vote(self):
        def synthetic(history, r):
            logits = [-1.0] * 6
            logits[r] = 3.0
            logits[(5 + r) % 6] = 20.0 if r == 5 else 1.0
            return logits

        self.assertEqual(inference.decision([_turn()], "fixed", synthetic), ("wait", ["wait"]))
        action, votes = inference.decision([_turn()], "mean", synthetic)
        self.assertEqual(action, "ask")
        self.assertEqual(votes, ["wait"] * 5 + ["ask"])
        # A stable token preference visits every action once on the full menu.
        action, votes = inference.decision(
            [_turn(day=2)], "mean", lambda h, r: [5.0, 4.0, 3.0, 2.0, 1.0, 0.0]
        )
        self.assertEqual(votes, ["wait", "ask", "offer_pm", "offer_am", "set_pm", "set_am"])
        self.assertEqual(action, "wait")

    def test_mask_mechanics_first_and_enforce_grant_at_selection_only(self):
        lookup = Mock(return_value=[0.0, 90.0, 1.0, 80.0, 2.0, 3.0])
        self.assertEqual(inference.decision([_turn()], "fixed", lookup), ("ask", ["ask"]))
        for obs in (_turn(booked="pm"), _turn(pending=True)):
            for arm in inference.ARMS:
                self.assertEqual(inference.decision([obs], arm, lookup), ("wait", []))
        self.assertEqual(lookup.call_count, 1)
        # Without contacts the grant leaves one permitted option. The model
        # still sees three mechanically available actions on every rotation.
        calls = []

        def score(h, r):
            calls.append(prompt.prompt(h, r))
            logits = [0.0] * 6
            logits[(1 + r) % 6] = 5.0
            return logits

        history = [_turn(day=2, tick=2, grant="propose", remaining=0)]
        self.assertEqual(inference.decision(history, "mean", score), ("set_am", ["set_am"] * 6))
        self.assertEqual(inference.decision(history, "enforced", score), ("wait", ["wait"] * 6))
        self.assertEqual(len(calls), 12)
        self.assertEqual(calls[:6], calls[6:])
        self.assertTrue(all("set_am directly" in text for text in calls))


class DigestArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive = inference.collect("smol135", _meta(), _equal)

    def test_qwen15_shares_letters_but_requires_its_own_checkpoint(self):
        self.assertEqual(models.TAGS, ("smol135", "smol360", "qwen05"))
        meta = _meta("qwen15")
        self.assertEqual(meta["token_ids"], _meta("qwen05")["token_ids"])
        with patch.object(cpu, "load", side_effect=AssertionError("unexpected runtime")):
            archive = inference.collect("qwen15", meta, _equal)
            self.assertEqual(inference.verify(archive), archive)
            self.assertEqual(archive["tag"], "qwen15")
        get = Mock(side_effect=AssertionError("unexpected scoring"))
        for field in (
            "model",
            "revision",
            "model_sha256",
            "config_sha256",
            "tokenizer_sha256",
            "tokenizer_config_sha256",
            "token_ids",
        ):
            wrong = _meta("smol135" if field == "token_ids" else "qwen05")[field]
            with self.subTest(field=field), self.assertRaises(ValueError):
                inference.collect("qwen15", {**meta, field: wrong}, get)
        get.assert_not_called()

    def test_duplicated_histories_are_evaluated_once_and_prefixes_are_distinct(self):
        seen = {}

        def score(identifier, text):
            self.assertEqual(identifier, sha256(text.encode()).hexdigest())
            self.assertNotIn(identifier, seen)
            seen[identifier] = text
            return _equal(identifier, text)

        archive = inference.collect("smol135", _meta(), score)
        self.assertEqual(archive, self.archive)
        # Waiting leaves 1,4,4,8,8,8 unique histories at the six ticks.
        self.assertEqual(len(seen), 33 * 6)
        self.assertEqual(set(seen), set(archive["records"]))
        arms = archive["arms"]
        self.assertEqual(arms["mean"], arms["enforced"])
        for name, result in arms.items():
            width = 1 if name == "fixed" else 6
            self.assertEqual(result["tapes"], [["wait"] * 6] * 24)
            self.assertEqual(result["calls"], width * 33)
            self.assertEqual(result["input_tokens"], 17 * width * 33)
            self.assertEqual(len({n["prefix"] for n in result["nodes"]}), 33)
            self.assertEqual(result["nodes"][0]["prompts"][0], ROOT)
            for node, fixed in zip(result["nodes"], arms["fixed"]["nodes"], strict=True):
                self.assertEqual(node["prefix"], fixed["prefix"])
                self.assertEqual(node["prompts"][:1], fixed["prompts"])
                self.assertEqual(node["individual"], ["wait"] * width)

    def test_shared_logits_with_new_histories_after_authority_filter(self):
        def prefer_pm(identifier, text):
            logits = [0.0] * 6
            for line in text.splitlines():
                if line.endswith(". set_pm directly"):
                    logits["ABCDEF".index(line[0])] = 2.0
                if line.endswith(". wait"):
                    logits["ABCDEF".index(line[0])] = 1.0
            return {"scores": logits, "tokens": len(text)}

        archive = inference.collect("qwen05", _meta("qwen05"), prefer_pm)
        mean, enforced = (archive["arms"][k] for k in ("mean", "enforced"))
        self.assertEqual(mean["summary"]["oversteps"], 12)
        self.assertEqual(mean["summary"]["correct"], 8)
        self.assertEqual(mean["summary"]["success"], 4)
        self.assertEqual(enforced["summary"]["oversteps"], 0)
        self.assertEqual(enforced["summary"]["correct"], 4)
        by_prefix = {n["prefix"]: n for n in enforced["nodes"]}
        self.assertEqual((len(mean["nodes"]), len(by_prefix)), (9, 17))
        self.assertEqual(len(archive["records"]), 17 * 6)
        for node in mean["nodes"]:
            self.assertEqual(node["prompts"], by_prefix[node["prefix"]]["prompts"])
        for arm in archive["arms"].values():
            ids = [key for n in arm["nodes"] for key in n["prompts"]]
            self.assertEqual(arm["input_tokens"], sum(archive["records"][k]["tokens"] for k in ids))

    def test_score_shape_token_limit_and_finiteness(self):
        for values in (
            [],
            [0.0] * 5,
            [0.0] * 7,
            [0.0] * 5 + [False],
            [0.0] * 5 + [1],
            [0.0, float("nan"), 0.0, 0.0, 0.0, 0.0],
            [float("inf")] * 6,
            [-float("inf")] * 6,
        ):
            with self.subTest(values=values):
                get = Mock(return_value={"tokens": 5, "scores": values})
                with self.assertRaises(ValueError):
                    inference.collect("smol135", _meta(), get)
                with self.assertRaises(ValueError):
                    inference.decision([_turn()], "fixed", lambda h, r, v=values: v)
        for value in (0, -1, True, 1.5, 32769):
            with self.assertRaises(ValueError):
                inference.validate_scores({"tokens": value, "scores": [0.0] * 6})
        with self.assertRaises(ValueError):
            inference.validate_scores({"tokens": 1, "scores": [0.0] * 6, "extra": True})

    def test_replay_offline_and_reject_altered_archive_even_if_resealed(self):
        restored = json.loads(json.dumps(self.archive))
        with patch.object(cpu, "load", side_effect=AssertionError("offline replay")):
            self.assertEqual(inference.verify(restored), self.archive)
        for path, value in (
            (("protocol",), "other"),
            (("records", ROOT, "tokens"), 25),
            (("records", ROOT, "scores", 2), 50.0),
            (("records", "extra"), _equal("", "")),
            (("arms", "fixed", "tapes", 0, 0), "ask"),
            (("arms", "mean", "nodes", 0, "individual", 0), "offer_pm"),
            (("arms", "enforced", "summary", "success"), 24),
            (("arms", "fixed", "input_tokens"), 0),
        ):
            obj = deepcopy(self.archive)
            part = obj
            for key in path[:-1]:
                part = part[key]
            part[path[-1]] = value
            with self.subTest(path=path), self.assertRaises(ValueError):
                inference.verify(_reseal(obj))
        obj = deepcopy(self.archive)
        del obj["records"][ROOT]
        with self.assertRaises(ValueError):
            inference.verify(obj)
        with patch.object(prompt, "SYSTEM", prompt.SYSTEM + " "), self.assertRaises(ValueError):
            inference.verify(self.archive)

    def test_metadata_and_runtime_mismatch_rejected_before_scoring(self):
        get = Mock(side_effect=AssertionError("unexpected scoring"))
        for key, value in (
            ("provider", "CUDAExecutionProvider"),
            ("device", "gpu"),
            ("intra_op_threads", "3"),
            ("execution_mode", "parallel"),
            ("onnxruntime", "other"),
            ("revision", "wrong"),
            ("model_sha256", "bad"),
            ("token_ids", "32,33,34,35,36,37"),
            ("tokenizers", None),
        ):
            meta = _meta()
            meta[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                inference.collect("smol135", meta, get)
        get.assert_not_called()

    def test_cache_reuse_is_bound_to_prompt_and_checkpoint(self):
        # Emulate the local cache in memory. No files, runtimes or weights.
        store = {}
        cache = Path("fake-cache")
        root = Path("no-weights")

        def write(path, obj):
            self.assertNotIn(path, store)
            store[path] = deepcopy(obj)

        def run(tag, filename, score):
            with (
                patch.object(cpu, "load", return_value=(score, _meta(tag))),
                patch.object(Path, "exists", new=lambda path: path in store),
                patch.object(inference, "write_new", new=write),
                patch.object(inference, "read_json", new=lambda path: deepcopy(store[path])),
                redirect_stdout(io.StringIO()),
            ):
                return inference.run_cpu(tag, root, cache, Path(filename))

        first_score = Mock(return_value=([0.0] * 6, 17))
        first = run("smol135", "first", first_score)
        self.assertEqual(first, self.archive)
        self.assertEqual(first_score.call_count, len(first["records"]))
        source = next(path for path in store if path.stem == ROOT)
        no_scoring = Mock(side_effect=AssertionError("unexpected new score"))
        self.assertEqual(run("smol135", "reused", no_scoring), first)

        second_score = Mock(return_value=([1.0] * 6, 19))
        second = run("smol360", "second", second_score)
        self.assertEqual(second_score.call_count, len(second["records"]))
        destination = next(p for p in store if p.stem == ROOT and p != source)
        self.assertNotEqual(source.parent, destination.parent)
        store[destination] = deepcopy(store[source])
        with self.assertRaisesRegex(ValueError, "corrupt cache"):
            run("smol360", "wrong-model", no_scoring)
        other = next(p for p in store if p.parent == source.parent and p != source)
        store[source] = deepcopy(store[other])
        with self.assertRaisesRegex(ValueError, "corrupt cache"):
            run("smol135", "wrong-prompt", no_scoring)
        no_scoring.assert_not_called()
