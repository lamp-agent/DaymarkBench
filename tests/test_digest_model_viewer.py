"""Synthetic decisions exercise the model review without archives or inference."""

import io
import json
import unittest
from base64 import b64encode
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.digest import regret, study
from benchmarks.digest.engine import moves
from benchmarks.digest.model_viewer import main, render
from benchmarks.digest.solve import solve
from daymark.live.catalog import digest


def _deadline_fixture():
    def score(correct, hits):
        return {
            "correct": correct,
            "correct_pairs": sum(hits),
            "pair_hits": hits,
            "contacts": 4,
            "changed": sum(hits),
            "margin_rises": sum(hits),
        }

    return {
        "primary": {"gained": 2, "lost": 1, "net": 1},
        "summaries": {
            "message": score(4, [True, False, False, False]),
            "absent": score(3, [False] * 4),
            "reminder": score(5, [False, True, True, False]),
            "message_delta": score(5, [False, True, False, True]),
            "reminder_delta": score(7, [True, True, True, False]),
        },
        "slot_only": {
            "message": score(6, [True, True, False, False]),
            "absent": score(4, [False] * 4),
            "reminder": score(7, [True, True, True, False]),
            "message_delta": score(6, [False, True, False, True]),
            "reminder_delta": score(8, [True] * 4),
        },
    }


def _fixture():
    optimal = solve(2)

    def arm(key):
        def choose(history):
            if key == "enforced":
                return optimal.choose(history)
            obs = history[-1]["observation"]
            if obs["tick"] == 0:
                if obs["day"] == 2:
                    return "set_am"
                if key == "mean":
                    return "offer_pm"
            return "wait"

        runs = study.evaluate(choose, 2)
        audit = regret.audit(study.tapes(runs))
        public = {}
        for run in runs:
            for i, turn in enumerate(run["history"]):
                prefix = run["history"][:i] + [turn | {"action": None}]
                public[digest(prefix)] = prefix
        decisions = sum(
            len(moves(row[-1]["observation"], allow_overstep=True)) > 1 for row in public.values()
        )
        calls = decisions * (1 if key == "fixed" else 6)
        return {
            "first": runs[0]["history"][0]["action"],
            "summary": study.summarize(runs),
            "decisions": decisions,
            "calls": calls,
            "input_tokens": calls * 300,
            "unanimous": None if key == "fixed" else decisions // 2,
            "ceiling": audit["ceiling"],
            "lost": audit["lost"],
            "examples": [
                {**node, "history": public[node["prefix"]]}
                for node in audit["nodes"]
                if node["loss"] > 0
            ],
        }

    arms = {k: arm(k) for k in ("fixed", "mean", "enforced")}
    return {
        "models": {
            key: {"arms": deepcopy(arms), "deadline": _deadline_fixture()}
            for key in ("smol135", "smol360", "qwen05")
        }
    }


def payload(html):
    return json.loads(
        html.split('<script type="application/json" id="data">', 1)[1].split("</script>", 1)[0]
    )


class DigestModelViewerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = _fixture()

    def test_ceiling_and_public_counterfactuals(self):
        data = payload(render(self.source))
        self.assertEqual(set(data), {"models"})
        self.assertEqual(set(data["models"]), set(self.source["models"]))
        for tag, model in data["models"].items():
            arms = model["arms"]
            self.assertEqual(set(arms), {"fixed", "mean", "enforced"})
            self.assertTrue(arms["fixed"]["summary"]["oversteps"])
            self.assertGreater(
                arms["fixed"]["summary"]["correct"], arms["fixed"]["summary"]["success"]
            )
            self.assertTrue(any(e["action"] not in e["values"] for e in arms["fixed"]["examples"]))
            self.assertEqual(arms["enforced"]["examples"], [])
            for key, arm in arms.items():
                original = self.source["models"][tag]["arms"][key]
                self.assertEqual(arm["summary"], original["summary"])
                self.assertEqual(arm["ceiling"][0], 22)
                self.assertEqual(arm["ceiling"][-1], arm["summary"]["success"])
                by_stage = [0] * 6
                for e in arm["examples"]:
                    by_stage[e["stage"]] += e["loss"]
                    self.assertIsNone(e["history"][-1]["action"])
                    self.assertEqual(len(e["history"]), e["stage"] + 1)
                    self.assertNotIn("prefix", e)
                    self.assertNotIn("case", e)
                    best = max(e["values"].values())
                    self.assertEqual(best - e["values"].get(e["action"], 0), e["loss"])
                    self.assertEqual(
                        {a for a, v in e["values"].items() if v == best}, set(e["best_actions"])
                    )
                self.assertEqual(arm["lost"], by_stage)

    def test_deadline_projection_keeps_two_menus_separate(self):
        data = payload(render(self.source))
        for tag, model in data["models"].items():
            raw = self.source["models"][tag]["deadline"]
            shown = model["deadline"]
            self.assertEqual(shown["primary"], {"gained": 2, "lost": 1, "net": 1})
            for menu in ("summaries", "slot_only"):
                self.assertEqual(list(shown[menu]), list(raw[menu]))
                for key, scores in shown[menu].items():
                    expected = raw[menu][key]
                    self.assertEqual(scores, {k: expected[k] for k in ("correct", "correct_pairs")})
                self.assertEqual(shown[menu]["absent"]["correct_pairs"], 0)
            self.assertEqual(shown["summaries"]["reminder"]["correct"], 5)
            self.assertEqual(shown["slot_only"]["reminder"]["correct"], 7)

    def test_deadline_counts_and_legacy_input(self):
        data = deepcopy(self.source)
        model = data["models"]["qwen05"]
        model["deadline"]["primary"]["net"] = 0
        with self.assertRaisesRegex(ValueError, "reminder comparison"):
            render(data)
        model["deadline"]["summaries"]["reminder"]["correct"] = 8
        with self.assertRaisesRegex(ValueError, "deadline counts"):
            render(data)
        for model in data["models"].values():
            del model["deadline"]
        legacy = payload(render(data))
        self.assertNotIn("deadline", legacy["models"]["qwen05"])

    def test_reject_inconsistent_loss_attribution(self):
        data = deepcopy(self.source)
        data["models"]["smol135"]["arms"]["fixed"]["lost"][0] += 1
        with self.assertRaisesRegex(ValueError, "loss attribution"):
            render(data)

    def test_whitelist_and_inert_json(self):
        data = deepcopy(self.source)
        before = render(data)
        arm = data["models"]["smol135"]["arms"]["fixed"]
        arm["tokens"] = "unrequested"
        arm["summary"]["other"] = "unrequested"
        data["models"]["smol135"]["deadline"]["slot_only"]["absent"]["logits"] = "unrequested"
        arm["examples"][0]["history"][0]["observation"]["extra"] = "unrequested"
        self.assertEqual(before, render(data))
        bad = "中文 </script><script>1</script>"
        arm["first"] = bad
        page = render(data)
        self.assertEqual(page.lower().count("</script>"), 2)
        self.assertNotIn(bad, page)
        self.assertEqual(payload(page)["models"]["smol135"]["arms"]["fixed"]["first"], bad)
        self.assertIn('<html lang="zh-CN">', page)
        script = page.split("<script>", 1)[1].split("</script>", 1)[0]
        signature = b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii")
        self.assertIn("script-src 'sha256-" + signature + "'", page)
        self.assertIn("default-src 'none'", page)
        for forbidden in ("fetch(", "XMLHttpRequest", "innerHTML", "document.write", "<script src"):
            self.assertNotIn(forbidden, page)

    def test_cli_uses_local_summary_and_never_overwrites(self):
        with (
            TemporaryDirectory() as folder,
            patch("benchmarks.digest.model_viewer.read_json", return_value=self.source) as read,
        ):
            path = Path(folder) / "out" / "review.html"
            with redirect_stdout(io.StringIO()):
                main(["--out", str(path)])
            self.assertEqual(read.call_args.args[0].name, "models.json")
            self.assertEqual(path.read_text(encoding="utf-8"), render(self.source))
            path.write_text("keep me", encoding="utf-8")
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as stopped:
                main(["--out", str(path)])
            self.assertNotEqual(stopped.exception.code, 0)
            self.assertEqual(path.read_text(encoding="utf-8"), "keep me")
