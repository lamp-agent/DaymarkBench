"""No respondent files are needed to test the preregistered estimator."""

import math
import random
import statistics
import unittest
from collections import Counter
from contextlib import redirect_stderr
from hashlib import sha256
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.twin import panel
from daymark.live.runner import read_json
from daymark.twin.calibration import calibration


def small_panel():
    # Everyone except the last respondent said yes 20 times, on different offers.
    # Every 3rd offer has two prices. A singleton should never be its own peer.
    return [
        {
            "person": i,
            "product": j,
            "cents": 500 + int(j % 3 == 0 and i % 3 == 0),
            "earlier": 0 if i == 11 else (i + j) % 2,
            "later": ((i + j) % 2) ^ int((i * 2 + j * 7) % 11 == 0),
        }
        for i in range(12)
        for j in range(40)
    ]


def brute_match(predictions, omitted=None):
    """Literal enumeration of each recipient's other-person forecasts."""
    own, pooled, drawn = [], [], []
    groups = {}
    for f in predictions:
        if f.row.person != omitted:
            groups.setdefault((f.fold, f.k, f.row.product, f.row.cents), []).append(f)
    for group in groups.values():
        if len(group) < 2:
            continue
        for f in group:
            peers = [p.individual for p in group if p.row.person != f.row.person]
            y = f.row.later
            own.append((f.individual - y) ** 2)
            pooled.append((statistics.fmean(peers) - y) ** 2)
            drawn.append(statistics.fmean((p - y) ** 2 for p in peers))
    return len(own), statistics.fmean(own), statistics.fmean(pooled), statistics.fmean(drawn)


class PanelTests(unittest.TestCase):
    def test_fixed_inputs_and_calibration_edges(self):
        encoded = panel.PLAN.read_bytes().replace(b"\r\n", b"\n")
        self.assertEqual(sha256(encoded).hexdigest(), panel.PLAN_SHA256)
        result = calibration([(0, 0), (0.5, 1), (0.3, 0), (1, 0)])
        self.assertEqual(result["n"], 4)
        self.assertEqual(result["correct"], 3)
        self.assertAlmostEqual(result["brier"], (1 + 0.25 + 0.09) / 4)
        self.assertAlmostEqual(result["ece"], (1 + 0.5 + 0.3) / 4)
        self.assertEqual([i for i, b in enumerate(result["bins"]) if b["n"]], [0, 3, 5, 9])
        for bad in (True, -0.1, 1.01, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                calibration([(bad, 1)])
        self.assertIsNone(calibration([])["brier"])

    def test_unsupported_cells_and_leave_one_out_counts(self):
        r = panel._Answer(17, 4, 600, 1, 0)
        self.assertEqual(panel._priors(r, 40, Counter(), Counter()), (0.5, 0.5))
        offer, band = panel._events(r, 40)
        self.assertEqual(band[-1], 4)
        a, p = panel._priors(
            r, 40, Counter({offer: 4, band: 2}), Counter({offer: 3, band: 1}), omit=True
        )
        self.assertAlmostEqual(a, 3 / 5)
        self.assertAlmostEqual(p, 8 * (3 / 5) / 9)
        self.assertEqual(panel._retention([(0, 0)]), 0)
        self.assertEqual(panel._retention([(0.1, -0.3)]), 0)
        self.assertEqual(panel._retention([(0.1, 0.4)]), 1)
        self.assertAlmostEqual(panel._retention([(1, 0.4), (-2, -0.3)]), 0.2)

    def test_predictions_hold_out_people_and_retest_products(self):
        rows = small_panel()
        expected, _ = panel._predict(rows)
        testing = {p.row.person for p in expected if p.fold == 0}
        target = {p.row.product for p in expected if p.half == 0}
        # Switch every retest except lawful training respondents on donor products.
        changed = [
            {**row, "later": int(1 - row["later"])}
            if row["person"] in testing or row["product"] in target
            else row
            for row in rows
        ]
        after, _ = panel._predict(changed)
        minority = False
        for f, g in zip(expected, after, strict=True):
            if f.fold == f.half == 0:
                self.assertEqual(f.individual, g.individual)
                self.assertEqual(f.offer, g.offer)
                self.assertEqual(f.profile, g.profile)
                self.assertEqual(f.retention, g.retention)
            elif f.individual != g.individual:
                minority = True
        self.assertTrue(minority)

    def test_matched_loss_and_jackknife_by_enumeration(self):
        forecasts, _ = panel._predict(small_panel())
        actual = panel._match(forecasts)
        n, own, pool, draw = brute_match(forecasts)
        self.assertEqual(actual["n"], n)
        self.assertLess(n, len(forecasts))
        self.assertAlmostEqual(actual["own"], own)
        self.assertAlmostEqual(actual["pooled"], pool)
        self.assertAlmostEqual(actual["draw"], draw)
        self.assertGreater(draw, pool)
        estimates = []
        for i in range(12):
            _, private, control, _ = brute_match(forecasts, i)
            estimates.append(control - private)
        se = math.sqrt(11 * statistics.pvariance(estimates))
        self.assertAlmostEqual(se, actual["standard_error"])
        self.assertAlmostEqual(pool - own + 1.96 * se, actual["interval95"][1])
        self.assertEqual(actual["people_with_matches"], 11)
        self.assertEqual(actual["jackknife_people"], 12)

    def test_full_panel_ties_and_row_order(self):
        rows = small_panel()
        study = panel.study(rows)
        random.Random(12).shuffle(rows)
        self.assertEqual(study, panel.study(rows))
        previous = study["full_panel"]["earlier"]
        keys = sorted(range(40), key=panel._product_key)[:4]
        expected = sum(r["earlier"] != r["later"] for r in rows if r["product"] in keys)
        self.assertEqual(previous["review"][2]["errors_found"], expected)
        for s in study["full_panel"].values():
            self.assertEqual(s["n"], 480)
            found = [r["errors_found"] for r in s["review"]]
            self.assertEqual(found, sorted(found))
            for row in s["review"]:
                self.assertEqual(row["checked"] + row["unchecked"], 480)
                self.assertEqual(row["errors_found"] + row["errors_left"] + s["correct"], 480)

    def test_bad_panel_and_cli_mismatch(self):
        rows = small_panel()
        for bad in (
            [],
            rows[:-1],
            rows + rows[:1],
            rows[40:],
            [{**rows[0], "earlier": True}] + rows[1:],
        ):
            with self.assertRaises(ValueError):
                panel._predict(bad)
        with (
            TemporaryDirectory() as temp,
            patch.object(panel, "reproduce", return_value=panel.study(rows)),
            patch("builtins.print"),
            redirect_stderr(StringIO()),
        ):
            target = Path(temp) / "aggregates.json"
            panel.main(["--cache", temp, "--out", str(target)])
            panel.main(["--cache", temp, "--verify", str(target)])
            self.assertEqual(read_json(target)["answers"], 480)
            with self.assertRaises(SystemExit):
                panel.main(["--cache", temp, "--out", str(target)])
            target.write_text("{}", encoding="utf-8")
            with self.assertRaises(SystemExit):
                panel.main(["--cache", temp, "--verify", str(target)])
