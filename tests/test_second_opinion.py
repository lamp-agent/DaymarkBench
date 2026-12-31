"""Test held-out product menus, review arithmetic and historical controls on invented examples."""

import unittest
from collections import Counter
from copy import deepcopy
from random import Random

from benchmarks.twin import second_opinion as so


def _rows(n=15):
    rng = Random(45)
    return [
        {
            "person": i,
            "product": j,
            "cents": 100 * (1 + (i + j) % 3),
            "earlier": rng.randrange(2),
            "later": rng.randrange(2),
        }
        for i in range(n)
        for j in range(40)
    ]


def _menu(a, r, q=None, fold=0, half=0):
    def s(v):
        return tuple(1 if score >= 500 else -1 for score in v)

    def to_int(seq):
        return tuple(x * 10**6 for x in seq)

    return so.Menu(fold, half, to_int(q if q is not None else a), to_int(a), to_int(r), s(a), s(r))


class SecondOpinion(unittest.TestCase):
    def test_review_uses_direction_of_the_original_submission(self):
        menu = _menu([900, 550, 100, 499, 565, 850], [200, 498, 950, 525, 503, 201])
        chosen = so._select(menu, "a")
        self.assertEqual(chosen["self"][2][0], {1, 3})
        self.assertEqual(chosen["uncertain"][2][0], {1, 4})
        self.assertEqual(chosen["support"][2][0], {0, 2})
        self.assertEqual(chosen["offer"], chosen["self"])
        reversed_roles = so._select(menu, "r")
        self.assertEqual(reversed_roles["self"], chosen["uncertain"])
        self.assertEqual(reversed_roles["uncertain"], chosen["self"])
        self.assertEqual(reversed_roles["support"][2][0], {0, 2})

    def test_product_order_breaks_exact_ties_and_score_rounding_keeps_binary_signs(self):
        menu = _menu([500] * 10, [500] * 10)
        for selection in so._select(menu, "a").values():
            self.assertEqual(selection[2], ({0, 1}, 1))
        outside = _menu([500, 500, 500, 350, 340, 340], [-10, -20, -30, 1200, 1500, 500])
        self.assertEqual(so._select(outside, "a")["support"][2][0], {3, 4})
        almost_half = menu._replace(signs_a=(-1,) + menu.signs_a[1:], r=(so.C + 1,) * 10)
        self.assertEqual(so._select(almost_half, "a")["support"][1], ({0}, 0))

    def test_only_context_history_changes_the_held_out_persons_scores(self):
        rows = _rows()
        reference = so._menus(rows)
        hidden = deepcopy(rows)
        for item in hidden:
            item.pop("later")
        self.assertEqual(so._menus(hidden), reference)
        for key in ((0, 0), (0, 1)):
            edited = deepcopy(hidden)
            for index in reference[key][1]:
                edited[index]["earlier"] = 1 - edited[index]["earlier"]
            refit = so._menus(edited)
            self.assertEqual(reference[key], refit[key])
            self.assertNotEqual(reference[0, 1 - key[1]], refit[0, 1 - key[1]])
            for row in edited:
                if row["person"] == 5:
                    row["earlier"] = 1 - row["earlier"]
            # A second member of the same held-out fold contributes no training counts.
            self.assertEqual(refit[key], so._menus(edited)[key])

    def test_counterfactual_keeps_recipient_prices_and_each_donor_has_equal_weight(self):
        # Higher Q on the third item makes it better supported than the first
        # despite a larger negative residual on that item.
        a = _menu([900] * 5, [200, 500, 700, 550, 900], [600, 700, 950, 900, 900])
        b = _menu([900] * 5, [600, 600, 100, 400, 200], [900, 600, 500, 400, 200])
        c = _menu([900] * 5, [600, 600, 900, 400, 200], [600, 600, 900, 900, 500])
        ab = tuple(r - q for r, q in zip(b.r, b.q, strict=True))
        self.assertEqual(so._donated(a, ab), [0, 2])
        cells = {(k, 0): (v, ()) for k, v in enumerate((a, b, c))}
        errors = {(0, 0): (1, 0, 1, 0, 0), (1, 0): (1, 1, 1, 1, 1), (2, 0): (0, 0, 0, 0, 0)}
        # a uses b and finds two, a uses c and finds one. b finds two with either.
        self.assertEqual(so._swapped(cells, errors), {"menu_donor_pairs": 6, "expected_found": 3.5})
        with self.assertRaises(ValueError):
            so._swapped({(0, 0): (a, ())}, errors)
        for replacement in (b._replace(fold=1), b._replace(half=1)):
            with self.assertRaisesRegex(ValueError, "alternative histories"):
                so._swapped({(0, 0): (a, ()), (1, replacement.half): (replacement, ())}, errors)

    def test_aggregate_recounts_without_exposing_individual_rows(self):
        rows = _rows()
        totals = so.study(rows)
        result = totals["a"]
        self.assertEqual(result["primary"]["people"], 15)
        self.assertEqual(result["other_history"]["menu_donor_pairs"], 60)
        for table in totals.values():
            self.assertEqual(table["answers"], 600)
            for entry in table["budgets"]:
                self.assertEqual(entry["reviews"], entry["per_half"] * 30)
                for metric in entry["selectors"].values():
                    self.assertEqual(metric["found"] + metric["left"], table["errors_before"])
                    self.assertTrue(metric["found"] <= entry["reviews"])
        hits = Counter()
        for menu, idx in so._menus(rows).values():
            judgment = [(s > 0) != rows[i]["later"] for s, i in zip(menu.signs_a, idx, strict=True)]
            for m, bank in so._select(menu, "a").items():
                hits[m] += sum(judgment[j] for j in bank[2][0])
        for key, v in hits.items():
            self.assertEqual(v, result["budgets"][1]["selectors"][key]["found"])
        self.assertEqual(result["primary"]["extra_found"], hits["support"] - hits["self"])
        self.assertEqual(
            sum(result["support_minus_self_by_half"]), result["primary"]["extra_found"]
        )
        self.assertEqual(
            sum(result["support_minus_self_by_fold"]), result["primary"]["extra_found"]
        )
        self.assertEqual(so.study(rows[::-1]), totals)
        for key in ("cents", "earlier", "later", "product", "person", "signs_a"):
            self.assertNotIn("'" + key + "':", str(totals))
        rows[0]["later"] = 5
        with self.assertRaises(ValueError):
            so.study(rows)

    def test_point_estimates_keep_people_with_identical_outcomes(self):
        d = so._primary([1, 0, 0, 0, -1])
        self.assertEqual(d["per_person"], 0)
        self.assertEqual(d["ties"], 3)
        self.assertFalse(d["criterion_met"])
        self.assertTrue(so._primary([1, 1])["criterion_met"])
        self.assertEqual(so._hash(so.PLAN), so.PLAN_HASH)
        self.assertEqual(so._hash(so.model.__file__), so.MODEL_HASH)
        self.assertEqual(so._hash(so.memory.__file__), so.FOLD_HASH)
