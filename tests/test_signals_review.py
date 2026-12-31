"""Check the crossed review design without touching the registered panel."""

import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.signals import review as r
from daymark.live.runner import read_json
from daymark.twin import metrics


def _batch(a, b, left=3):
    # The two estimators disagree on the first two decisions and choose
    # different reviews. The remaining six quotes are unambiguous.
    scores = {"P": [500000, 0] + [0] * 6, "I": [0, 500000] + [0] * 6}
    return {
        "choices": [a, b] + [0] * 6,
        "scores": scores,
        "review": {k: r._pick(v, left) for k, v in scores.items()},
    }


class CrossedReviewTests(unittest.TestCase):
    def test_switch_can_help_one_forecast_and_hurt_the_other(self):
        cells, switches = r._count([_batch(1, 1)])
        self.assertEqual([cells[c]["errors_left"] for c in r.CELLS], [1, 0, 0, 1])
        self.assertEqual(switches["new_only"], 1)
        effects = r._effects(cells, 1)
        self.assertEqual(effects["selector_given_P"], 1)
        self.assertEqual(effects["selector_given_I"], -1)
        self.assertEqual(effects["interaction"], -2)
        self.assertEqual(effects["selector"], 0)
        self.assertEqual(effects["forecast"], 0)
        self.assertEqual(effects["joint"], 0)
        self.assertEqual(cells["PP"]["loss"], 1250000000000)
        self.assertEqual(cells["PP"]["correct"], 7)

    def test_position_counts_skip_unpaid_dates_and_break_ties_by_display_order(self):
        self.assertEqual(r._pick([0, 499999, 500001] + [0] * 5, 3), 1)
        batches = [_batch(a, b) for a in (0, 1) for b in (0, 1)]
        unpaid = _batch(1, 1, left=2)
        self.assertEqual(unpaid["review"], {"P": None, "I": None})
        cells, switches = r._count([*batches, unpaid])
        self.assertEqual(
            switches, {"changed": 4, "new_only": 1, "old_only": 1, "both": 1, "neither": 1}
        )
        for stats in cells.values():
            self.assertEqual((stats["n"], stats["reviews"], stats["errors_left"]), (40, 4, 3))
        unpaid["review"]["I"] = 1
        with self.assertRaises(ValueError):
            r._count([unpaid])

    def test_opening_units_for_interval_and_leave_one_out(self):
        primary = r._primary([2, 0, -1])
        self.assertEqual(primary["total"], 1)
        self.assertEqual(primary["per_opening"], 0.333333333)
        self.assertEqual(primary["interval95"], [-1.0, 2.0])
        self.assertFalse(primary["criterion_met"])
        self.assertEqual([primary[k] for k in ("wins", "ties", "losses")], [1, 1, 1])
        self.assertEqual(
            primary["leave_one_out"], {"min": -0.5, "max": 1.0, "wins": 2, "ties": 0, "losses": 1}
        )
        self.assertTrue(r._primary([1, 1])["criterion_met"])

    def test_all_four_cells_reach_checkout_and_replay_with_the_same_budget(self):
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()):
            path = Path(folder) / "review.json"
            with patch.object(metrics, "settle", wraps=metrics.settle) as settle:
                self.assertEqual(r.main(["--development", "--out", str(path)]), 0)
                # Two training openings, two people and four dates, then
                # two new openings crossed with two people and four cells.
                self.assertEqual(settle.call_count, 2 * 2 * 4 + 2 * 2 * 4 * 4)
            saved = read_json(path)
            self.assertEqual(r.main(["--development", "--verify", str(path)]), 0)
        rows = saved["openings"]
        self.assertEqual([row["seed"] for row in rows], [2, 3])
        summary = saved["summary"]
        cells = summary["cells"]
        for key in r.CELLS:
            stats = cells[key]
            self.assertEqual(stats["n"], 128)
            self.assertEqual(stats["reviews"], summary["shared_counts_per_cell"]["twin_contacts"])
            self.assertEqual(stats["correct"] + stats["errors_found"] + stats["errors_left"], 128)
        self.assertEqual(cells["PP"]["loss"], cells["PI"]["loss"])
        self.assertEqual(cells["IP"]["loss"], cells["II"]["loss"])
        self.assertEqual(
            summary["primary"]["total"], cells["PP"]["errors_left"] - cells["PI"]["errors_left"]
        )
        self.assertEqual(summary["switches"]["changed"], 2)
        # When the selectors disagree, even identical threshold outcomes
        # must leave distinct checkout receipts in each probability arm.
        path = rows[1]["paths"]["time"]
        self.assertNotEqual(path["calendars"]["PP"], path["calendars"]["PI"])
        self.assertNotEqual(path["calendars"]["IP"], path["calendars"]["II"])
        self.assertEqual(sum(path["weeks"]), path["counts"]["contacts"])
        model = r.s.fit([0, 1])
        with self.assertRaises(ValueError):
            r.study("development", model, recorded=rows[::-1])
        edited = deepcopy(rows)
        scores = edited[0]["paths"]["time"]["batches"][0]["scores"]["I"]
        scores[0] += 1
        with self.assertRaisesRegex(ValueError, "frozen fit"):
            r.study("development", model, recorded=edited)
