"""Exercise the model archive and wire boundary with synthetic responses only."""

import json
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from benchmarks.holdout import model
from daymark import holdout
from daymark.live.catalog import digest
from daymark.live.runner import read_json

META = {
    "model": "qwen3.8:27b",
    "sha256": "aaee06c39dcf2437cde036998d960e1fc1494b8191be7cc9657d01e509097813",
    "server": "0.40.24",
    "provider": "ollama",
    "think": False,
    "options": {"temperature": 0, "num_ctx": 4096, "num_predict": 64, "seed": 0},
    "format": "json",
}


class TransferArchive(TestCase):
    @classmethod
    def setUpClass(cls):
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.cache = Path(folder.name)
        cls.requests = []

        def reply(port, path, body):
            cls.requests.append((port, path, deepcopy(body)))
            index = len(cls.requests)
            obs = json.loads(body["messages"][-1]["content"])
            content = json.dumps({"op": "apply", "id": obs["menu"][0]["id"]})
            return {
                "done": True,
                "model": META["model"],
                "done_reason": "length" if index == 8 else "stop",
                "message": {"content": "discarded text" if index == 3 else content},
                "eval_count": 8,
                "prompt_eval_count": 333,
            }

        with redirect_stdout(StringIO()), patch.object(model, "local", reply):
            cls.report, cls.runs = model._experiment(deepcopy(META), port=9, cache=cls.cache)

    def test_ordered_raw_and_flags_requests_with_independent_sessions(self):
        self.assertEqual(len(self.requests), 480)
        self.assertEqual(len(self.report["calls"]), 480)
        self.assertEqual(len({r[0] for r in self.report["calls"]}), 480)
        self.assertEqual(len(list(self.cache.glob("*.json"))), 480)
        for n, (port, path, body) in enumerate(self.requests):
            self.assertEqual((port, path), (9, "/api/chat"))
            self.assertEqual(body["model"], META["model"])
            self.assertEqual(body["options"], META["options"])
            self.assertFalse(body["think"])
            self.assertEqual(body["format"], "json")
            messages = body["messages"]
            self.assertEqual(len(messages), 2 * (1 + n % 3))
            self.assertEqual(messages[0], {"role": "system", "content": holdout.INSTRUCTIONS})
            obs = json.loads(messages[-1]["content"])
            self.assertEqual(obs["stage"], 1 + n % 3)
            self.assertFalse({"targets", "profile", "seed", "withdraw", "shock"} & obs.keys())
            self.assertTrue(all(("eligible" in i) == (n >= 240) for i in obs["menu"]))
            if n % 3:
                self.assertEqual(
                    json.loads(messages[-2]["content"]), self.report["calls"][n - 1][1]
                )
        for i in (2, 7):
            self.assertEqual(self.report["calls"][i][1], {"op": "invalid"})
        self.assertNotIn("discarded text", json.dumps(self.report))
        self.assertGreaterEqual(self.runs["raw"]["metrics"]["invalid"], 2)

    def test_resume_and_verification_require_no_backend(self):
        with (
            patch.object(model, "local", side_effect=AssertionError("unexpected inference")),
            redirect_stdout(StringIO()),
        ):
            resumed, runs = model._experiment(deepcopy(META), port=9, cache=self.cache)
            self.assertEqual(resumed, self.report)
            self.assertEqual(runs, self.runs)
            self.assertEqual(model.verify(read_json_value(self.report)), self.runs)

    def test_changed_decisions_and_scores_fail_even_with_a_new_archive_hash(self):
        for defect in ("unknown", "reordered", "short", "trailing", "usage", "score"):
            broken = deepcopy(self.report)
            rows = broken["calls"]
            if defect == "unknown":
                rows[0][1] = {"op": "apply", "id": "p000"}
            elif defect == "reordered":
                rows[1], rows[2] = rows[2], rows[1]
            elif defect == "short":
                del rows[1:]
            elif defect == "trailing":
                rows.append(rows[-1])
            elif defect == "usage":
                rows[0][2] = 4095
            else:
                broken["results"]["runs"]["raw"]["safe_release"] += 1
            del broken["sha256"]
            broken["sha256"] = digest(broken)
            with (
                self.subTest(defect=defect),
                patch.object(model, "local", side_effect=AssertionError),
                self.assertRaises(ValueError),
            ):
                model.verify(broken)

    def test_invalid_model_text_always_has_a_canonical_action(self):
        obs = {"menu": [{"id": "p900"}]}
        for raw in (
            '{"op":"skip","op":"skip"}',
            '{"op":"apply","id":"p901"}',
            '{"op":"skip","debug":true}',
            "null",
            "NaN",
            "not JSON",
        ):
            self.assertEqual(model._pure(raw, obs), {"op": "invalid"})
        self.assertEqual(model._pure('{"op":"skip"}', obs), {"op": "skip"})


def read_json_value(report):
    """Round-trip the same compact, sorted JSON as the collection command."""
    with TemporaryDirectory() as directory:
        path = Path(directory) / "archive.json"
        path.write_text(json.dumps(report, sort_keys=True, separators=(",", ":")), encoding="utf-8")
        return read_json(path)
