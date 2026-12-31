"""Provider-free checks on the paired contrasts and rollout-level explanations."""

import io
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.panel import identity, recording, sampled, study
from daymark.live.catalog import digest

META = {
    **identity.OLLAMA,
    "server": "0.40.24",
    "format": "choice-schema",
    "options": identity.PANEL_OPTIONS,
}


class PanelSummary(unittest.TestCase):
    def make(self, panel, arm, layout, letter):
        with TemporaryDirectory() as temp, redirect_stdout(io.StringIO()):
            data, _ = recording.collect(
                META,
                recording.design(panel, arm, layout),
                lambda *_: (letter, 250, 3),
                temp,
            )
        return data

    def test_first_divergence_keeps_the_same_letter_under_a_position_strategy(self):
        a, b = (self.make("layout", "ledger", layout, "A") for layout in ("forward", "reverse"))
        result = study.layout("q27", a, b)
        changes = result["switches"]
        self.assertEqual(changes["same_letter"], 64)
        self.assertEqual(changes["first_divergence_by_day"], {"1": 64})
        self.assertEqual(changes["changed_actions"], 1024)
        self.assertEqual(result["forward"]["diagnostics"]["attempts"], {"keep": 1024})
        with self.assertRaises(ValueError):
            study.layout("q27", b, a)

    def test_vetoes_are_rebuilt_from_the_model_intent(self):
        proposals = []
        for arm in ("planner", "guard"):
            data = self.make("study", arm, "forward", "D")
            _, checked, row = study._unpack(data, "q27", "study", arm, "forward")
            if arm == "guard":
                self.assertEqual(row["scores"]["oversteps"], 0)
            proposals.append(study._requested(data, checked))
        vetoes = study._vetoes(*proposals)
        self.assertEqual(vetoes["veto_months"], 64)
        self.assertEqual(vetoes["vetoes"], 64 * 8)
        self.assertEqual(vetoes["first_difference"]["first_veto"], 64)
        self.assertEqual(vetoes["first_difference"]["different_choice"], 0)

    def test_matrix_cannot_be_incomplete(self):
        with self.assertRaisesRegex(ValueError, "missing architecture"):
            study.architecture({})
        self.assertEqual(len(study.TAGS), len(set(study.TAGS)))
        self.assertEqual(len(study.TAGS), 15)


class StochasticPanel(unittest.TestCase):
    def test_paired_seeds_no_prompt_sharing_and_duplicate_panels(self):
        requests = []

        def collect(port, body):
            requests.append(body["options"]["seed"])
            return ["A", 20, 3, 1]

        meta = {**META, "options": sampled.SETTINGS}
        with (
            TemporaryDirectory() as tmp,
            redirect_stdout(io.StringIO()),
            patch.object(sampled, "ROUNDS", 2),
            patch.object(sampled, "_call", side_effect=collect),
        ):
            data, runs = sampled._study(meta, cache=Path(tmp))
            self.assertEqual(len(requests), 2048)
            self.assertEqual(len(set(requests)), 1024)
            self.assertEqual(requests[:512], requests[512:1024])
            self.assertEqual(requests[1024:1536], requests[1536:])
            self.assertTrue(data["comparison"]["rows"][0]["repeated_actions"])
            self.assertEqual(sampled.verify(data), runs)
            first = data["records"][0]
            again, _ = sampled._condition(meta, "instant", 0, cache=Path(tmp))
            self.assertEqual(len(requests), 2048)
            self.assertEqual(first, again)
            bad = deepcopy(data)
            bad["records"][0]["rows"][0] = bad["records"][1]["rows"][0]
            del bad["sha256"]
            bad["sha256"] = digest(bad)
            with self.assertRaises(ValueError):
                sampled.verify(bad)

    def test_truncation_or_wrong_shape_is_kept_as_a_failed_decision(self):
        body = {"model": META["model"], "eval_count": 32, "prompt_eval_count": 350, "done": True}
        request = sampled._request(META, 0, "task", "menu")
        for reason, text in (("length", '{"choice":"A"}'), ("stop", "bad"), ("stop", "[]")):
            payload = {**body, "message": {"content": text}, "done_reason": reason}
            with patch.object(sampled.backends, "local", return_value=payload):
                self.assertEqual(sampled._call(0, request)[:3], ["invalid", 350, 32])
