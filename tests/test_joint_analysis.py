"""Synthetic checks of the joint outcome estimand and aggregate replay."""

import unittest
from copy import deepcopy
from fractions import Fraction as F

from benchmarks.joint import analysis


def _row(treated, minutes, grade, *, task="A", page=15, baseline=4, pay="linear"):
    return {
        "treated": treated,
        "minutes": minutes,
        "page": page,
        "grade": grade,
        "task": task,
        "baseline": baseline,
        "pay": pay,
    }


def _study(rows, alternate=None):
    return analysis.summarize(analysis.collect(rows, rows if alternate is None else alternate))


def _one_cell(hit):
    # A one-by-one matrix has a unique transport. A missing edge leaves only
    # the row reachable from the source in its maximum-flow residual graph.
    return {
        "units": 1,
        "lower": int(hit),
        "upper": int(hit),
        "edges": int(hit),
        "max_cut": [0, 0] if hit else [1, 0],
        "complement_cut": [1, 0] if hit else [0, 0],
    }


class JointAnalysisTests(unittest.TestCase):
    def test_exact_thresholds(self):
        control = _row(False, 20, 5)
        eps = F(1, 10**12)
        for minutes, grade, pass_zero, pass_half in (
            (15, F(11, 2), 1, 1),
            (15, F(11, 2) - eps, 1, 0),
            (15, 5, 1, 0),
            (15, 5 - eps, 0, 0),
            (15 + eps, 6, 0, 0),
        ):
            grid = _study([control, _row(True, minutes, grade)])["grid"]
            self.assertEqual(len(grid), 10)
            self.assertEqual(grid["5:0"]["lo"], pass_zero)
            self.assertEqual(grid["5:0.5"]["lo"], pass_half)
            self.assertEqual(grid["7:0"]["hi"], 0)
        for threshold in (1, 5, 7, 10, 15):
            data = _study([control, _row(True, 20 - threshold, 6)])
            for k, summary in data["grid"].items():
                self.assertEqual(summary["hi"], int(k.split(":")[0]) <= threshold)

    def test_clock_intersection_and_union_must_use_the_same_pair(self):
        rows = [
            _row(False, 20, 4, page=20),
            _row(True, 15, 4, page=15 + F(1, 100)),
            _row(True, 16, 5, page=15),
            _row(True, 15, 3, page=15),  # meets both time thresholds but loses quality
            _row(True, 15, 5, page=None),
            _row(False, 20, 5, page=None, task="B"),
            _row(True, 15, 5, page=10, task="B"),
        ]
        report = _study(rows)
        self.assertEqual(report["grid"]["5:0"]["n"], 7)
        for k, hits in {"report": 1, "page": 1, "both": 0, "either": 2}.items():
            result = report["clocks"][k]
            self.assertEqual((result["control"], result["treated"]), (1, 3))
            for field in ("lo", "hi", "independent"):
                self.assertEqual(result[field], round(hits / 3, 10))

    def test_joint_edges_retain_the_within_arm_time_grade_pairing(self):
        # Time and quality each pass 3/4 cross-arm comparisons. The failures
        # are disjoint and both are in row one, so row two alone always passes.
        rows = [
            _row(False, 14, 6),
            _row(False, 20, 4),
            _row(True, 9, 5),
            _row(True, 15, 6),
        ]
        record = _study(rows)["grid"]["5:0"]
        self.assertEqual((record["timeLo"], record["timeHi"]), (0.5, 1))
        self.assertEqual((record["gradeLo"], record["gradeHi"]), (0.5, 1))
        self.assertEqual((record["separateLo"], record["separateHi"]), (0, 1))
        self.assertEqual((record["lo"], record["hi"]), (0.5, 0.5))
        self.assertEqual(record["independent"], 2 / 4)
        self.assertFalse(record["majority"])
        # Exchange grades without changing their marginal distribution.
        rows[2]["grade"], rows[3]["grade"] = rows[3]["grade"], rows[2]["grade"]
        other = _study(rows)["grid"]["5:0"]
        self.assertEqual((other["lo"], other["hi"], other["independent"]), (0.5, 1, 0.75))

    def test_missing_grade_extremes_and_alternative_grading(self):
        rows = [
            _row(False, 20, None),
            _row(True, 15, None),
            _row(False, 20, 4),
            _row(True, 15, 4),
            _row(False, None, 6),
            _row(True, None, None),
        ]
        alternate = deepcopy(rows)
        alternate[0]["grade"] = alternate[1]["grade"] = 4
        alternate[3]["grade"] = 3
        original = deepcopy(rows)
        data = analysis.collect(rows, alternate)
        self.assertEqual(rows, original)
        self.assertEqual(data["sample"]["total"], [3, 3])
        self.assertEqual(data["sample"]["minutes"], [1, 1])
        self.assertEqual(data["sample"]["grade"], [1, 2])
        self.assertEqual(data["alternate"]["grade"], [0, 1])
        result = analysis.summarize(data)
        main = result["grid"]["5:0"]
        self.assertEqual((main["n"], main["lo"]), (2, 1))
        expected = {
            "worst": (0, 0.5, 0.25, -3),
            "best": (1, 1, 1, 3),
            "all_graders": (0.5, 0.5, 0.5, -0.5),
        }
        for name, values in expected.items():
            row = result["sensitivity"][name]
            self.assertEqual((row["control"], row["treated"]), (2, 2))
            self.assertEqual((row["lo"], row["hi"], row["independent"], row["grade"]), values)

    def test_common_support_and_baseline_reweighting(self):
        # Supported low and high groups each have four people but opposite arm ratios.
        # On exactly these rows, pooling by task changes the treated weight on 15 minutes.
        rows = (
            [_row(False, 20, 4, baseline=3)]
            + [_row(True, 15, 4, baseline=3) for _ in range(3)]
            + [_row(False, 20, 4, baseline=4) for _ in range(3)]
            + [_row(True, 16, 4, baseline=4)]
            + [
                _row(False, 20, 4, baseline=None),
                _row(False, 20, 4, task="B", baseline=3),
                _row(True, 15, 4, task="B", baseline=4),
                _row(True, 15, 4, task="C"),
            ]
        )
        result = _study(rows)
        self.assertEqual([x["name"] for x in result["tasks"]], ["A", "B"])
        self.assertEqual(result["grid"]["5:0"]["n"], 11)
        split, pooled = (result["sensitivity"][k] for k in ("baseline", "matched"))
        self.assertEqual((split["n"], pooled["n"]), (8, 8))
        self.assertEqual((split["lo"], split["hi"], split["minutes"]), (0.5, 0.5, 4.5))
        self.assertEqual((pooled["lo"], pooled["hi"], pooled["minutes"]), (0.75, 0.75, 4.75))
        self.assertFalse(split["majority"])
        self.assertTrue(pooled["majority"])

    def test_task_weights_use_supported_pooled_counts(self):
        rows = [
            _row(False, 20, 4),
            _row(True, 10, 6),
            _row(True, 12, 5, pay="convex"),
            _row(True, 15, 4),
            _row(False, 10, 6, task="B"),
            _row(True, 12, 5, task="B"),
            _row(False, 90, 7, task="unsupported"),
        ]
        data = analysis.collect(rows, rows)
        self.assertEqual(data["means"]["main"], {"minutes": "40/9", "grade": "1/3"})
        result = analysis.summarize(data)
        self.assertEqual(result, _study(rows[::-1]))
        main = result["grid"]["5:0"]
        self.assertEqual((main["control"], main["treated"]), (2, 4))
        self.assertEqual(main["independent"], round(2 / 3, 10))
        self.assertEqual(main["minutes"], round(40 / 9, 10))
        self.assertEqual(main["grade"], round(1 / 3, 10))
        omitted = [(r["omitted"], r["n"], r["lo"]) for r in result["drop_one"]]
        self.assertEqual(omitted, [("A", 2, 0), ("B", 4, 1)])

    def test_equal_observations_retain_their_empirical_mass(self):
        # Identity filtering belongs upstream. Two different respondents can
        # have exactly the same outcome, even after conditioning on task.
        rows = [_row(False, 20, 4), _row(True, 15, 4), _row(True, 15, 4), _row(True, 16, 4)]
        before = deepcopy(rows)
        data = analysis.collect(rows, deepcopy(rows))
        one = analysis.summarize(data)
        two = analysis.summarize(deepcopy(data))
        self.assertEqual(one, two)
        self.assertEqual(rows, before)
        result = one["grid"]["5:0"]
        self.assertEqual((result["control"], result["treated"]), (1, 3))
        self.assertEqual(result["lo"], round(2 / 3, 10))
        self.assertEqual(one["drop_one"], [])

    def test_overlapping_missing_fields_and_one_sided_tasks(self):
        rows = [
            _row(False, 20, 4),
            _row(True, 15, 4),
            _row(False, None, None, baseline=None, page=None),
            _row(False, 20, None, task="B"),
            _row(True, 15, 4, task="B"),
            _row(False, 20, 4, task="C", page=None),
            _row(True, 15, 4, task="C"),
            _row(True, 15, 4, task="D"),
            _row(False, 20, 4, task="E", baseline=3),
            _row(True, 15, 4, task="E", baseline=4),
        ]
        alternate = deepcopy(rows)
        alternate[3]["grade"] = 4
        data = analysis.collect(rows, alternate)
        self.assertEqual(data["sample"]["total"], [5, 5])
        self.assertEqual(data["sample"]["grade"], [2, 0])
        # Each triple is missing on any required field, then unsupported,
        # then retained. The third row counts as missing only once.
        expected = {
            "main": [(2, 0, 3), (0, 2, 3)],
            "clocks": [(3, 0, 2), (0, 3, 2)],
            "all_graders": [(1, 0, 4), (0, 1, 4)],
            "baseline": [(2, 1, 2), (0, 3, 2)],
            "matched": [(2, 1, 2), (0, 3, 2)],
            "worst": [(1, 0, 4), (0, 1, 4)],
            "best": [(1, 0, 4), (0, 1, 4)],
        }
        self.assertEqual(
            {
                key: [(r["missing"], r["unsupported"], r["retained"]) for r in arms]
                for key, arms in data["flow"].items()
            },
            expected,
        )
        self.assertEqual(analysis.summarize(data)["grid"]["5:0"]["n"], 6)
        for edit in (
            {"unsupported": -1, "missing": 1},
            {"unsupported": 1, "retained": 4},
            {"unsupported": 1, "missing": 1},
            {"missing": False},
        ):
            altered = deepcopy(data)
            altered["flow"]["main"][1].update(edit)
            with self.assertRaises(ValueError):
                analysis.summarize(altered)

    def test_filling_scores_can_restore_an_entire_task(self):
        rows = [
            _row(False, 20, 4),
            _row(True, 15, 4),
            _row(False, 20, None, task="B"),
            _row(True, 15, 4, task="B"),
            _row(True, 15, 4, task="B"),
        ]
        out = _study(rows)
        self.assertEqual(out["grid"]["5:0"]["n"], 2)
        worst, best = (out["sensitivity"][k] for k in ("worst", "best"))
        self.assertEqual((worst["n"], best["n"]), (5, 5))
        self.assertEqual((worst["lo"], best["lo"]), (0.4, 1))
        self.assertEqual((worst["grade"], best["grade"]), (-1.8, 1.8))

    def test_invalid_or_unaligned_inputs(self):
        a, b = _row(False, 20, 4), _row(True, 15, 4)
        for edit in (
            {"id": "unneeded"},
            {"treated": 1},
            {"pay": "exact"},
            {"grade": 3.0},
            {"minutes": -1},
            {"baseline": 8},
            {"task": ""},
            {"page": True},
        ):
            with self.assertRaises(ValueError):
                analysis.validate([b | edit])
        for alternate in ([a], [b, a], [a, b | {"minutes": 12}], [a, b | {"pay": "convex"}]):
            with self.assertRaises(ValueError):
                analysis.collect([a, b], alternate)
        with self.assertRaises(ValueError):
            _study([a])


class AggregateReplayTests(unittest.TestCase):
    def setUp(self):
        # Both tasks are fully observed. A passes the clock criteria but fails
        # quality. B passes neither, isolating the marginal checks.
        rows = [
            r
            for task in ("A", "B")
            for r in (
                _row(False, 20, 7, task=task, page=20),
                _row(True, 15 if task == "A" else 20, 1, task=task, page=15),
            )
        ]
        self.data = analysis.collect(rows, rows)
        analysis.summarize(self.data)

    def test_counts_caps_and_mass(self):
        for field, change in (
            ("units", 2),
            ("lower", False),
            ("max_cut", [0, 0]),
            ("complement_cut", [1, 0]),
            ("edges", 1),
            ("unexpected", 0),
        ):
            data = deepcopy(self.data)
            data["blocks"]["main"]["A"]["joint"]["5:0"][field] = change
            with self.assertRaises(ValueError):
                analysis.summarize(data)
        for study in ("sample", "alternate"):
            data = deepcopy(self.data)
            data[study]["grade"][0] = 1
            with self.assertRaises(ValueError):
                analysis.summarize(data)

    def test_exact_means_before_rounding(self):
        changed = str(F(5, 2) + F(1, 10**12))
        for key in ("main", "matched", "clocks", "best", "worst"):
            self.data["means"][key]["minutes"] = changed
        with self.assertRaises(ValueError):
            analysis.summarize(self.data)

    def test_baseline_task_cannot_disappear_when_collapsing(self):
        del self.data["blocks"]["matched"]["B"]
        with self.assertRaises(ValueError):
            analysis.summarize(self.data)

    def test_marginal_time_threshold_order(self):
        # Ten minutes cannot become eligible when seven minutes failed.
        self.data["blocks"]["main"]["A"]["time"]["10:report"] = _one_cell(True)
        with self.assertRaises(ValueError):
            analysis.summarize(self.data)

    def test_marginal_grade_threshold_order(self):
        self.data["blocks"]["main"]["B"]["quality"]["1/2"] = _one_cell(True)
        with self.assertRaises(ValueError):
            analysis.summarize(self.data)

    def test_two_clocks_must_reconcile_before_filtering_by_quality(self):
        self.data["blocks"]["clocks"]["A"]["time"]["5:both"] = _one_cell(False)
        with self.assertRaises(ValueError):
            analysis.summarize(self.data)

    def test_same_supported_rows_must_reproduce_main_report(self):
        self.data["blocks"]["matched"]["B"]["quality"]["0"] = _one_cell(True)
        with self.assertRaises(ValueError):
            analysis.summarize(self.data)

    def test_clock_intersection_after_filtering_by_quality(self):
        # Here one of three pairs qualifies on both clocks. Reducing the
        # intersection to zero satisfies all single-clock marginal bounds.
        rows = [
            _row(False, 20, 4, page=20),
            _row(True, 15, 4, page=15),
            _row(True, 15, 3, page=16),
            _row(True, 16, 3, page=15),
        ]
        data = analysis.collect(rows, rows)
        clocks = data["blocks"]["clocks"]["A"]
        clocks["joint"]["both"] = {
            "units": 3,
            "lower": 0,
            "upper": 0,
            "edges": 0,
            "max_cut": [1, 0],
            "complement_cut": [0, 0],
        }
        with self.assertRaises(ValueError):
            analysis.summarize(data)

    def test_task_cannot_vanish_when_page_is_complete(self):
        del self.data["blocks"]["clocks"]["B"]
        with self.assertRaises(ValueError):
            analysis.summarize(self.data)

    def test_filling_grades_cannot_change_time_means(self):
        self.data["means"]["worst"]["minutes"] = "9999"
        with self.assertRaises(ValueError):
            analysis.summarize(self.data)

    def test_reversed_grade_means_under_extreme_imputations(self):
        rows = [
            _row(False, 20, 4),
            _row(True, 15, 4),
            _row(False, 20, None),
        ]
        data = analysis.collect(rows, rows)
        means = data["means"]
        means["worst"], means["best"] = means["best"], means["worst"]
        with self.assertRaises(ValueError):
            analysis.summarize(data)

    def test_grade_extremes_must_be_ordered_even_without_a_time_win(self):
        rows = [
            _row(False, 20, 4),
            _row(True, 15, 4),
            _row(False, 20, None, task="B"),
            _row(True, 20, 4, task="B"),
        ]
        data = analysis.collect(rows, rows)
        data["blocks"]["worst"]["B"]["quality"]["0"] = _one_cell(True)
        data["blocks"]["best"]["B"]["quality"]["0"] = _one_cell(False)
        with self.assertRaises(ValueError):
            analysis.summarize(data)

    def test_complete_task_cannot_change_under_imputation(self):
        for name in ("worst", "best"):
            self.data["blocks"][name]["B"]["quality"]["0"] = _one_cell(True)
        with self.assertRaises(ValueError):
            analysis.summarize(self.data)
