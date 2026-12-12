"""Synthetic checks of the study design and arithmetic on its public aggregates."""

import json
import unittest
from math import sqrt
from pathlib import Path
from unittest.mock import Mock, patch

from benchmarks.recheck import analysis as study


def _rows():
    # Participants 0 and 5 have complementary histories. Their training folds
    # have balanced earlier answers on every product, with no retest changes.
    rows = []
    for i in range(10):
        for j in range(8):
            old = (j + i) % 2 if i in (0, 5) else int(i < 5)
            rows.append({"person": i, "product": j, "cents": 100, "earlier": old, "later": old})
    return rows


def _record(person, adaptive, static):
    paths = {name: list(static) for name in study.TRAINERS}
    paths["adaptive"] = list(adaptive)
    return {"person": person, "fold": person % 5, "paths": paths}


class RecheckAnalysisTests(unittest.TestCase):
    def test_delta_uses_paired_person_values_and_keeps_ties(self):
        values = [2, -2, 0, 1, 0, 1, -1, 0, 0, 2]
        result = study._delta(values, list(range(5)) * 2)
        self.assertEqual([result[k] for k in ("total", "gained", "lost", "tied")], [3, 4, 2, 4])
        # Sum of squares 15, squared sum 9. Use the sample variance.
        se = sqrt((15 - 9 / 10) / 90)
        self.assertEqual(result["mean"], 0.3)
        self.assertAlmostEqual(result["se"], se)
        self.assertAlmostEqual(result["ci95"][0], 0.3 - 1.96 * se)
        self.assertAlmostEqual(result["ci95"][1], 0.3 + 1.96 * se)
        self.assertEqual(
            result["folds"],
            [{"people": 2, "difference": n, "mean": n / 2} for n in (3, -3, 0, 1, 2)],
        )
        with self.assertRaisesRegex(ValueError, "unmatched"):
            study._delta(values, list(range(5)))

    def test_budget_all_or_none_and_path_order_vs_membership(self):
        records = [_record(p, (1, 0, 2, 3), range(4)) for p in range(5)]
        for flip in (0, 1):
            labels = {
                p: {j: {"earlier": j % 2, "later": (j % 2) ^ flip} for j in range(4)}
                for p in range(5)
            }
            for k in (0, 2, 4):
                result = study._budget(records, labels, [4 * flip] * 5, 4, k)
                found = 5 * k * flip
                self.assertEqual(result["reviews"], 5 * k)
                self.assertEqual(result["hindsight_max_hits"], found)
                self.assertEqual(result["random_expected_hits"], found)
                for m in result["policies"].values():
                    self.assertEqual(m["hits"], found)
                    self.assertEqual(m["yes_to_no"], found // 2)
                    self.assertEqual(m["no_to_yes"], found // 2)
                    self.assertEqual(m["remaining"], 20 * flip - found)
                    self.assertEqual(m["after_review_accuracy"], 1 - flip + found / 20)
                    self.assertEqual(m["reviews_per_hit"], 1 if found else None)
                    self.assertEqual(m["fraction_of_changes_found"], k / 4 if flip else None)
                    self.assertEqual(m["zero_hit_share"], 0 if found else 1)
                contrast = result["adaptive_minus"]["static"]
                self.assertEqual(contrast["different_paths"], 5 if k else 0)
                self.assertEqual(contrast["different_sets"], 0)
                self.assertEqual(contrast["tied"], 5)
                self.assertEqual(contrast["ci95"], [0, 0])

    def test_forced_answers_index_raw_later_bit_and_ignore_held_out_labels(self):
        rows = _rows()
        before = study._forced_paths(study.split(rows))
        self.assertEqual(before[0], (0, [1, 2]))
        self.assertEqual(before[5], (0, [2, 1]))
        for r in rows:
            if r["person"] in (0, 5):
                r["later"] ^= 1
        after = study._forced_paths(study.split(rows))
        for p in (0, 5):
            self.assertEqual(before[p], after[p])
        # Both first answers changed. Their retest values differ.
        records = study.collect(rows, study.TRAINERS)
        for p in (0, 5):
            self.assertEqual(records[p]["paths"]["adaptive"][:2], [0, 2])
            self.assertEqual(records[p]["paths"]["inverted"][:2], [0, 1])
        self.assertEqual(study.analyze(rows), study.analyze(rows[::-1]))

    def test_second_question_includes_identical_branches_and_scores_true_labels(self):
        # Person 2 has a hit on the same second question in both branches.
        # Person 4 has a miss in both. Neither may be dropped from the denominator.
        forced, labels, records = {}, {}, []
        for p, (later, hit1, hit2) in enumerate(
            ((0, 1, 0), (1, 1, 0), (1, 1, 0), (1, 0, 1), (0, 0, 0))
        ):
            seconds = [1, 1] if p in (2, 4) else [1, 2]
            forced[p] = (0, seconds)
            labels[p] = {
                0: {"earlier": 1, "later": later},
                1: {"earlier": 0, "later": hit1},
                2: {"earlier": 1, "later": 1 - hit2},
            }
            row = _record(p, [0, seconds[later]], [0, 1])
            row["paths"]["inverted"] = [0, seconds[1 - later]]
            records.append(row)
        result = study._forks(records, forced, labels)
        self.assertEqual(result["different_questions"], 3)
        self.assertEqual(result["different_from_static"], 2)
        for key, hits in (("true", 3), ("opposite", 2), ("static", 3)):
            self.assertEqual(result[key + "_hits"], hits)
            self.assertEqual(result["distinct_" + key + "_hits"], hits - 1)
        self.assertEqual(result["true_minus_opposite"]["mean"], 1 / 5)
        self.assertEqual(result["true_minus_opposite"]["tied"], 2)
        self.assertEqual(result["true_minus_static"]["tied"], 3)

    def test_forged_paths_are_rejected_even_if_structurally_valid(self):
        rows = _rows()
        for name, index in (("adaptive", 1), ("inverted", 1), ("static", 0)):
            records = study.collect(rows, study.TRAINERS)
            path = records[0]["paths"][name]
            path[index], path[-1] = path[-1], path[index]
            with (
                self.subTest(name=name),
                patch.object(study, "collect", return_value=records),
                self.assertRaisesRegex(ValueError, "forced forks"),
            ):
                study.analyze(rows)
        records = study.collect(rows, study.TRAINERS)
        path = records[0]["paths"]["cell"]
        path[-1] = path[0]
        with (
            patch.object(study, "collect", return_value=records),
            self.assertRaisesRegex(ValueError, "distinct"),
        ):
            study.analyze(rows)
        with self.assertRaisesRegex(ValueError, "insufficient"):
            study.analyze([r for r in rows if r["product"] < 7])

    def test_forced_runs_reject_drifting_first_or_invalid_second_questions(self):
        panel = study.split(_rows())
        for replies, message in (
            ([0, 1], "different first question"),
            ([0, 0, 0], "bad fork"),
            ([0, 0, True], "bad fork"),
            ([0, 0, 99], "bad fork"),
        ):
            trainer = Mock()
            trainer.return_value.return_value.choose.side_effect = replies
            with (
                self.subTest(replies=replies),
                patch.dict(study.TRAINERS, adaptive=trainer),
                self.assertRaisesRegex(ValueError, message),
            ):
                study._forced_paths(panel)

    def test_decision_requires_both_interval_and_four_folds_in_either_direction(self):
        # Identical first two queries, then disjoint pairs at the primary budget.
        records = [_record(p, range(8), (0, 1, 4, 5, 2, 3, 6, 7)) for p in range(5)]
        forced = {p: (0, [1, 1]) for p in range(5)}
        for sign, verdict in ((1, "advantage"), (-1, "disadvantage")):
            for diffs, expected in (
                ((1, 1, 1, 1, 0), verdict),
                ((1, 1, 1, 0, 0), "inconclusive"),  # interval clears zero, three folds
                ((1, 1, 1, 1, -2), "inconclusive"),  # four folds, interval includes zero
            ):
                rows = [r for r in _rows() if r["person"] < 5]
                for r in rows:
                    delta = sign * diffs[r["person"]]
                    start = 2 if delta > 0 else 4
                    if start <= r["product"] < start + abs(delta):
                        r["later"] ^= 1
                with (
                    patch.object(study, "collect", return_value=records),
                    patch.object(study, "_forced_paths", return_value=forced),
                ):
                    result = study.analyze(rows)
                self.assertEqual(result["primary_adaptive_vs_static"], expected)


class PublishedRecheckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        archive = Path(study.__file__).with_name("results.json")
        cls.result = json.loads(archive.read_text(encoding="utf-8"))

    def test_public_archive_has_no_row_fields_or_participant_arrays(self):
        pending = [self.result]
        while pending:
            obj = pending.pop()
            self.assertTrue(
                set(obj).isdisjoint({"person", "product", "cents", "earlier", "later", "paths"})
            )
            for key, value in obj.items():
                if isinstance(value, dict):
                    pending.append(value)
                elif isinstance(value, list):
                    self.assertIn(key, ("folds", "ci95"))
                    if key == "folds":
                        self.assertEqual(len(value), 5)
                        pending.extend(value)
                    else:
                        self.assertEqual(len(value), 2)
                        self.assertTrue(all(type(x) in (int, float) for x in value))

    def test_denominators_nested_counts_and_hindsight_bounds(self):
        report = self.result
        n, size, flips = report["people"], report["products"], report["changes"]
        self.assertEqual((report["plan"], n, size), ("c3f0d42", 2058, 40))
        self.assertEqual(report["responses"], n * size)
        self.assertEqual(set(report["budgets"]), {"1", "2", "4", "8"})
        self.assertEqual(
            report["budgets"]["1"]["hindsight_max_hits"], n - report["unchanged_people"]
        )
        previous = {}
        for k in (1, 2, 4, 8):
            budget = report["budgets"][str(k)]
            self.assertEqual(budget["reviews"], n * k)
            self.assertEqual(budget["random_expected_hits"], flips * k / size)
            self.assertLessEqual(budget["hindsight_max_hits"], min(n * k, flips))
            self.assertEqual(set(budget["policies"]), set(study.TRAINERS))
            for name, row in budget["policies"].items():
                hits, empty = row["hits"], row["people_without_hits"]
                self.assertLessEqual(hits, budget["hindsight_max_hits"])
                self.assertEqual(hits, row["yes_to_no"] + row["no_to_yes"])
                self.assertEqual(hits + row["remaining"], flips)
                self.assertEqual(
                    row["after_review_accuracy"], round(1 - row["remaining"] / (n * size), 9)
                )
                self.assertEqual(row["fraction_of_changes_found"], round(hits / flips, 9))
                self.assertEqual(row["reviews_per_hit"], round(n * k / hits, 9))
                self.assertEqual(row["zero_hit_share"], round(empty / n, 9))
                self.assertLessEqual(n - empty, hits)
                self.assertLessEqual(hits, k * (n - empty))
                self.assertGreaterEqual(empty, report["unchanged_people"])
                if name in previous:
                    for field in ("yes_to_no", "no_to_yes"):
                        self.assertLessEqual(previous[name][field], row[field])
                    self.assertLessEqual(empty, previous[name]["people_without_hits"])
                previous[name] = row

    def test_paired_counts_intervals_and_primary_rule(self):
        report = self.result
        n = report["people"]
        for amount, budget in report["budgets"].items():
            adaptive = budget["policies"]["adaptive"]["hits"]
            self.assertEqual(set(budget["adaptive_minus"]), set(study.TRAINERS) - {"adaptive"})
            for name, delta in budget["adaptive_minus"].items():
                total = adaptive - budget["policies"][name]["hits"]
                self.assertEqual(delta["total"], total)
                self.assertEqual(delta["mean"], round(total / n, 9))
                movers = delta["gained"] + delta["lost"]
                self.assertEqual(movers + delta["tied"], n)
                self.assertLessEqual(movers, delta["different_sets"])
                self.assertLessEqual(delta["different_sets"], delta["different_paths"])
                self.assertLessEqual(delta["different_paths"], n)
                self.assertEqual([f["people"] for f in delta["folds"]], [412, 412, 412, 411, 411])
                self.assertEqual(sum(f["difference"] for f in delta["folds"]), total)
                for fold in delta["folds"]:
                    self.assertEqual(fold["mean"], round(fold["difference"] / fold["people"], 9))
                # Integer hit differences make the sum of squares integral.
                # Recover it from the rounded SE and independently check both bounds.
                squares = round(delta["se"] ** 2 * n * (n - 1) + total**2 / n)
                self.assertGreaterEqual(squares, movers)
                self.assertLessEqual(squares, int(amount) ** 2 * movers)
                self.assertEqual((squares - total) % 2, 0)
                se = sqrt((squares - total**2 / n) / (n * (n - 1)))
                self.assertEqual(delta["se"], round(se, 9))
                self.assertEqual(
                    delta["ci95"], [round(total / n + s * 1.96 * se, 9) for s in (-1, 1)]
                )
        self.assertEqual(report["primary_budget"], 4)
        primary = report["budgets"]["4"]["adaptive_minus"]["static"]
        differences = sorted(f["difference"] for f in primary["folds"])
        verdict = "inconclusive"
        if primary["ci95"][0] > 0 and differences[1] > 0:
            verdict = "advantage"
        if primary["ci95"][1] < 0 and differences[3] < 0:
            verdict = "disadvantage"
        self.assertEqual(report["primary_adaptive_vs_static"], verdict)

    def test_fork_counts_match_first_two_budget_increments(self):
        one, two = (self.result["budgets"][k] for k in ("1", "2"))
        fork = self.result["second_question"]
        for key, name in (("true", "adaptive"), ("opposite", "inverted"), ("static", "static")):
            self.assertEqual(one["policies"][name], one["policies"]["adaptive"])
            increment = two["policies"][name]["hits"] - one["policies"][name]["hits"]
            self.assertEqual(fork[key + "_hits"], increment)
            self.assertLessEqual(fork["distinct_" + key + "_hits"], fork["different_questions"])
        self.assertEqual(
            fork["true_hits"] - fork["distinct_true_hits"],
            fork["opposite_hits"] - fork["distinct_opposite_hits"],
        )
        for name, kind, count in (
            ("inverted", "true_minus_opposite", "different_questions"),
            ("static", "true_minus_static", "different_from_static"),
        ):
            delta = two["adaptive_minus"][name]
            self.assertEqual(delta["different_paths"], fork[count])
            self.assertEqual(delta["different_sets"], fork[count])
            for key, value in fork[kind].items():
                self.assertEqual(delta[key], value)
