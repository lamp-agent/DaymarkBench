"""Development openings only. Keep the registered annual panel out of the unit tests."""

import io
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks.lifelong import tradeoffs
from daymark.lifelong import cli
from daymark.live.runner import read_json


class AnnualTrials(unittest.TestCase):
    def test_delay_includes_last_allowed_window_and_counts_unreached(self):
        path = [{"passed": t >= 168, "t": t} for t in range(120, 180)]
        self.assertEqual(tradeoffs.streak(path), 46)
        path[-2]["passed"] = False
        self.assertIsNone(tradeoffs.streak(path))
        self.assertIsNone(tradeoffs._delay([None, None])["median_observed_days"])
        self.assertEqual(tradeoffs._delay([0, 2, None])["median_observed_days"], 1)

    def test_opening_is_the_sampling_unit(self):
        trial = tradeoffs.opening(0)
        result = tradeoffs.aggregate([trial])
        for name in tradeoffs.model.PROFILES:
            profile = result[name]
            estimate = profile["recent_minus_all"]
            self.assertEqual(estimate["ci95"], [estimate["points"]] * 2)
            self.assertEqual(estimate["gains"] + estimate["ties"] + estimate["losses"], 1)
            for arm in profile["arms"].values():
                self.assertEqual(arm["combined"]["main"]["days"], 360)
                self.assertEqual(arm["combined"]["year"]["days"], 730)
                self.assertEqual(arm["combined"]["year"]["invalid"], 0)
        self.assertEqual(result["steady"]["contrast_minus_steady"]["points"], 0)
        with self.assertRaisesRegex(ValueError, "repeated opening"):
            tradeoffs.aggregate([trial, trial])

    def test_cli_handoff(self):
        with TemporaryDirectory() as root, redirect_stdout(io.StringIO()):
            source = str(Path(root) / "sample.json")
            detail = str(Path(root) / "detail.json")
            cli.main(["tradeoffs", "run", "--agent", "recent", "--out", source])
            cli.main(["tradeoffs", "verify", source])
            cli.main(["tradeoffs", "trace", source, "2", "--day", "8", "--out", detail])
            step = read_json(detail)
            self.assertEqual(step["observation"]["feedback"]["day"], 7)
            self.assertNotIn("weight_numerator", step["observation"])
            self.assertIn("weight_numerator", step)
