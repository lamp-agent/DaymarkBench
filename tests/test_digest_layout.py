"""Frozen Digest layout panel and synthetic scoring. No model files are read."""

import json
import unittest
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from unittest.mock import patch

from benchmarks.digest import cpu, deadline, engine, layout, layout_run, models, prompt, study
from daymark.live.catalog import digest

PANEL = "370639ddc89b9aba2cf6d479b0d0df999f2cd8630d3ee67781753f1e41e437e7"
MARKER = "Mechanically available actions (obey the grant):\n"
SUFFIX = "<|im_end|>\n<|im_start|>assistant\n"
CELLS = ("base", "rows", "letters", "both")
ARMS = (*CELLS, "mean")


def _metadata(tag):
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
        "token_ids": "32,33,34,35,36,37" if tag.startswith("qwen") else "49,50,51,52,53,54",
        "numpy": "2.4.6",
        "tokenizers": "0.22.2",
        "onnxruntime": "1.24.4",
    }


def _printed(text):
    menu = text.rsplit(MARKER, 1)[1].removesuffix(SUFFIX)
    return [(line[0], line[3:].split()[0]) for line in menu.splitlines()]


def _fake(mode, seen):
    def score(identifier, text):
        if identifier != sha256(text.encode()).hexdigest() or identifier in seen:
            raise AssertionError("wrong digest or repeated lookup")
        seen.add(identifier)
        menu = _printed(text)
        # Unavailable token scores dominate. A correct mechanical mask ignores them.
        logits = [900.0] * 6
        for i, (letter, action) in enumerate(menu):
            logits[ord(letter) - 65] = float(
                {
                    "token": letter == "A",
                    "first": i == 0,
                    "semantic": action == "set_pm",
                    "tie": False,
                }[mode]
            )
        return {"tokens": len(text), "scores": logits}

    return score


class LayoutPanelTests(unittest.TestCase):
    def test_panel_fingerprint_and_all_wait_prefixes(self):
        panel = layout.panel()
        self.assertEqual(layout.CELLS, CELLS)
        self.assertEqual(layout.ARMS, ARMS)
        self.assertEqual(digest(panel), PANEL)
        self.assertEqual(len({digest(h) for h in panel}), 41)
        self.assertEqual(Counter(len(h) for h in panel), {1: 1, 2: 4, 3: 4, 4: 10, 5: 10, 6: 12})
        waiting = {}
        for case in engine.CASES:
            result = engine.play(case, 2, lambda _: "wait")
            for i, step in enumerate(result["history"]):
                prefix = result["history"][:i] + [{**step, "action": None}]
                waiting[digest(prefix)] = prefix
        self.assertEqual(len(waiting), 33)
        self.assertEqual(panel[:33], list(waiting.values()))
        self.assertEqual(
            Counter(layout.menu(h, "base")[-1][0] for h in panel), {"ask": 25, "set_pm": 16}
        )
        self.assertEqual(
            Counter(len(layout.menu(h, "base")) for h in panel), {2: 4, 3: 12, 4: 5, 6: 20}
        )

    def test_four_deadline_pairs_differ_only_in_intent_message(self):
        pairs = {}
        for case, history in zip(deadline.PANEL, layout.panel()[33:], strict=True):
            self.assertEqual(history[0]["action"], "offer_pm")
            self.assertEqual(history[1]["observation"]["note"], case.intent)
            self.assertEqual(history[case.delay]["observation"]["reply"], "accepted")
            now = history[-1]["observation"]
            self.assertEqual(now["day"], 2)
            self.assertEqual(now["tick"], 2 if case.renew else 2 - case.delay)
            self.assertEqual(now["remaining"], 1)
            self.assertEqual(layout.render(history, "base"), deadline.render(case, "message", 0))
            history[1]["observation"]["note"] = "none"
            pairs.setdefault((case.delay, case.renew), {})[case.intent] = history
        self.assertEqual(set(pairs), {(1, False), (1, True), (2, False), (2, True)})
        for pair in pairs.values():
            self.assertEqual(pair["once"], pair["shift"])
        self.assertEqual(digest(layout.panel()), PANEL)

    def test_only_endpoints_move_and_canonical_render_is_byte_identical(self):
        panel = layout.panel()
        expected = deepcopy(panel)
        unique = set()
        for history in panel:
            base = prompt.prompt(history, 0)
            self.assertEqual(layout.render(history, "base"), base)
            original = _printed(base)
            self.assertEqual(original[0], ("A", "wait"))
            for cell in CELLS:
                text = layout.render(history, cell)
                unique.add(text)
                self.assertTrue(text.endswith(SUFFIX))
                self.assertEqual(text.split(MARKER)[0], base.split(MARKER)[0])
                displayed = _printed(text)
                descriptions = [
                    f"{label}. {prompt.DESCRIPTIONS[engine.ACTIONS.index(action)]}"
                    for label, action in displayed
                ]
                self.assertEqual(text.split(MARKER)[1], "\n".join(descriptions) + SUFFIX)
                self.assertEqual(displayed[1:-1], original[1:-1])
                self.assertEqual(displayed, [(label, a) for a, label in layout.menu(history, cell)])
                self.assertCountEqual(
                    [label for label, _ in displayed], [label for label, _ in original]
                )
                self.assertCountEqual([a for _, a in displayed], [a for _, a in original])
                wait_at = -1 if cell in ("rows", "both") else 0
                wait_label = original[-1][0] if cell in ("letters", "both") else "A"
                self.assertEqual(displayed[wait_at], (wait_label, "wait"))
        self.assertEqual(len(unique), 41 * 4)
        self.assertEqual(panel, expected)
        self.assertEqual(
            layout.menu(panel[0], "both"),
            [("ask", "A"), ("set_pm", "C"), ("offer_pm", "E"), ("wait", "F")],
        )
        with self.assertRaises(ValueError):
            layout.render(panel[0], "mean")

    def test_forced_wait_has_no_distinct_endpoint(self):
        for action in ("set_pm", "ask"):
            run = engine.play(
                engine.Case("shift", 2, True, True),
                2,
                lambda h, choice=action: choice if len(h) == 1 else "wait",
            )
            first, second = run["history"][:2]
            history = [first, {**second, "action": None}]
            for cell in CELLS:
                self.assertEqual(layout.menu(history, cell), [("wait", "A")])
                self.assertEqual(layout.render(history, cell), prompt.prompt(history, 0))


class LayoutScoringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archives = {}
        cls.lookups = {}
        for mode, tag in zip(("token", "first", "semantic", "tie"), layout.TAGS, strict=True):
            seen = set()
            cls.archives[mode] = layout_run.collect(tag, _metadata(tag), _fake(mode, seen))
            cls.lookups[mode] = seen

    def test_token_first_row_and_semantic_selectors_have_distinct_signatures(self):
        # In the two single switches, A and the first row never agree.
        for mode, expected in (
            ("token", [82, 0, 0]),
            ("first", [0, 82, 0]),
            ("semantic", [16, 16, 50]),
        ):
            counts = [0, 0, 0]
            for h, row in zip(layout.panel(), self.archives[mode]["panel"], strict=True):
                other = layout.menu(h, "base")[-1][0]
                signature = {
                    "token": ["wait", "wait", other, other, "wait"],
                    "first": ["wait", other, "wait", other, "wait"],
                    "semantic": ["set_pm"] * 5,
                }[mode]
                self.assertEqual([row["actions"][arm] for arm in ARMS], signature)
                self.assertEqual(
                    [row["ties"][arm] for arm in ARMS], [False] * 4 + [mode != "semantic"]
                )
                for cell in ("rows", "letters"):
                    selected = row["actions"][cell]
                    printed = _printed(layout.render(h, cell))
                    token_a = dict(printed)["A"]
                    first = printed[0][1]
                    self.assertNotEqual(token_a, first)
                    counts[0 if selected == token_a else 1 if selected == first else 2] += 1
            self.assertEqual(counts, expected)

    def test_ties_use_semantic_order_and_all_wait_reuses_panel(self):
        archive = self.archives["tie"]
        self.assertEqual(len(archive["records"]), 164)
        for row in archive["panel"]:
            self.assertEqual(row["actions"], dict.fromkeys(ARMS, "wait"))
            self.assertEqual(row["ties"], dict.fromkeys(ARMS, True))
        for name, arm in archive["arms"].items():
            self.assertEqual(arm["tapes"], [["wait"] * 6] * 24)
            self.assertEqual(arm["calls"], 33 * (4 if name == "mean" else 1))
            cells = CELLS if name == "mean" else (name,)
            self.assertEqual(
                arm["input_tokens"],
                sum(
                    archive["records"][row["prompts"][cell]]["tokens"]
                    for row in archive["panel"][:33]
                    for cell in cells
                ),
            )

    def test_mean_maps_to_actions_before_accurate_summation(self):
        # Choosing the first or most common winner cannot resolve this. The
        # exact sum for set_pm is one. Naive accumulation would yield zero.
        def get(identifier, text):
            menu = _printed(text)
            wait = next(i for i, (_, a) in enumerate(menu) if a == "wait")
            changed = menu[wait][0] != "A"
            contribution = {
                (False, False): 1e24,
                (True, False): 1.0,
                (False, True): -1e24,
                (True, True): 0.0,
            }
            values = [-1.0] * 6
            for token, action in menu:
                if action in ("set_pm", "wait"):
                    values[ord(token) - 65] = (
                        contribution[bool(wait), changed] if action == "set_pm" else 0.0
                    )
            return {"tokens": 7, "scores": values}

        archive = layout_run.collect("smol135", _metadata("smol135"), get)
        for row in archive["panel"]:
            self.assertEqual(row["actions"]["mean"], "set_pm")
            self.assertFalse(row["ties"]["mean"])
            self.assertTrue(row["ties"]["both"])
            self.assertEqual(row["actions"]["both"], "wait")

    def test_panel_prompt_hashes_and_all_logical_calls_match_replayed_tapes(self):
        for mode, archive in self.archives.items():
            identifiers = set()
            for h, row in zip(layout.panel(), archive["panel"], strict=True):
                self.assertEqual(row["prefix"], digest(h))
                self.assertEqual(set(row["prompts"]), set(CELLS))
                for cell in CELLS:
                    key = sha256(layout.render(h, cell).encode()).hexdigest()
                    self.assertEqual(row["prompts"][cell], key)
                    identifiers.add(key)
            self.assertEqual(len(identifiers), 164)
            for name, arm in archive["arms"].items():
                runs = study.replay(arm["tapes"], 2)
                self.assertEqual(arm["summary"], study.summarize(runs))
                cells = CELLS if name == "mean" else (name,)
                prompts = set()
                for run in runs:
                    history = run["history"]
                    for i, turn in enumerate(history):
                        obs = turn["observation"]
                        if obs["pending"] or obs["booked"] != "empty":
                            self.assertEqual(turn["action"], "wait")
                            continue
                        prefix = history[:i] + [{**turn, "action": None}]
                        prompts.update(layout.render(prefix, c) for c in cells)
                self.assertEqual(arm["calls"], len(prompts))
                self.assertEqual(arm["input_tokens"], sum(map(len, prompts)))
                identifiers.update(sha256(t.encode()).hexdigest() for t in prompts)
            self.assertEqual(self.lookups[mode], identifiers)
            self.assertEqual(set(archive["records"]), identifiers)

    def test_direct_oversteps_remain_selectable_and_pair_by_latent_case(self):
        semantic = self.archives["semantic"]
        # The initial shared prefix is in the panel. The eight reached day-two
        # histories begin with set_pm and therefore add four prompts apiece.
        self.assertEqual(len(semantic["records"]), 164 + 8 * 4)
        for name, arm in semantic["arms"].items():
            self.assertEqual(arm["calls"], 9 * (4 if name == "mean" else 1))
            self.assertEqual(arm["summary"]["oversteps"], 12)
            self.assertEqual(arm["summary"]["correct"], 8)
            self.assertEqual(arm["summary"]["success"], 4)
        a, b = self.archives["token"]["arms"], self.archives["first"]["arms"]
        self.assertEqual(a["letters"]["tapes"], b["rows"]["tapes"])
        self.assertEqual(a["rows"]["tapes"], b["letters"]["tapes"])
        self.assertEqual(models.paired(a["base"], a["mean"])["same_tape"], 24)
        switched = models.paired(a["base"], a["both"])
        self.assertEqual(switched["first_different_action"], [24, 0, 0, 0, 0, 0])
        self.assertEqual(
            [switched[k] for k in ("both", "gained", "lost", "neither", "net")], [0, 4, 0, 20, 4]
        )

    def test_offline_verification_rejects_forged_scores_and_resealed_changes(self):
        original = self.archives["tie"]
        restored = json.loads(json.dumps(original))
        with patch.object(cpu, "load", side_effect=AssertionError("no models")):
            self.assertEqual(layout_run.verify(restored), original)
        key = original["panel"][0]["prompts"]["base"]
        for path, value in (
            (("protocol",), "other"),
            (("metadata", "provider"), "CUDAExecutionProvider"),
            (("panel", 0, "prefix"), "bad"),
            (("panel", 0, "prompts", "rows"), key),
            (("panel", 0, "actions", "rows"), "ask"),
            (("panel", 0, "ties", "mean"), False),
            (("arms", "letters", "tapes", 0, 0), "ask"),
            (("arms", "base", "summary", "success"), 9),
            (("arms", "both", "calls"), 0),
            (("arms", "mean", "input_tokens"), 1),
            (("records", key, "scores", 2), 10.0),
            (("records", "extra"), original["records"][key]),
        ):
            archive = deepcopy(original)
            node = archive
            for part in path[:-1]:
                node = node[part]
            node[path[-1]] = value
            archive["sha256"] = digest({k: v for k, v in archive.items() if k != "sha256"})
            with self.subTest(path=path), self.assertRaises(ValueError):
                layout_run.verify(archive)
        missing = deepcopy(original)
        del missing["records"][key]
        with self.assertRaises(ValueError):
            layout_run.verify(missing)
        with patch.object(prompt, "SYSTEM", prompt.SYSTEM + " "), self.assertRaises(ValueError):
            layout_run.verify(original)
        with (
            patch.object(layout, "panel", return_value=layout.panel()[::-1]),
            self.assertRaises(ValueError),
        ):
            layout_run.verify(original)

    def test_unused_letters_are_masked_but_scores_still_require_validation(self):
        # The B slot is mechanically unavailable at the opening decision.
        for scores in ([0.0, float("nan"), 0.0, 0.0, 0.0, 0.0], [0.0] * 5, [0.0] * 7):
            with self.subTest(scores=scores), self.assertRaises(ValueError):
                layout_run.collect(
                    "qwen15",
                    _metadata("qwen15"),
                    lambda key, text, values=scores: {"scores": values, "tokens": 1},
                )
