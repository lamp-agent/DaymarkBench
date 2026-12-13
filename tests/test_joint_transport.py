"""Independent enumeration checks of the sharp joint-outcome bounds."""

import unittest
from copy import deepcopy
from itertools import product
from math import lcm

from benchmarks.joint.transport import solve


def _tables(rows, cols):
    """Enumerate all feasible integer transports by choosing one row at a time."""
    units = lcm(rows, cols)
    widths = range(units // cols + 1)
    candidates = [row for row in product(widths, repeat=cols) if sum(row) == units // rows]
    for table in product(candidates, repeat=rows):
        if all(sum(col) == units // cols for col in zip(*table)):
            yield sum(table, ())


def _cut(matrix, target):
    """Enumerate row subsets and intersect all minimum source sides."""
    m, n = len(matrix), len(matrix[0])
    costs = {}
    for mask in product((False, True), repeat=m):
        left = frozenset(i for i, selected in enumerate(mask) if selected)
        right = frozenset(j for i in left for j, v in enumerate(matrix[i]) if v == target)
        costs[left, right] = (m - len(left)) * n + len(right) * m
    best = min(costs.values())
    ties = [sides for sides, capacity in costs.items() if capacity == best]
    return [len(frozenset.intersection(*sets)) for sets in zip(*ties)]


class TransportTests(unittest.TestCase):
    def test_all_small_masks_against_all_integer_tables_and_cuts(self):
        for m, n in ((1, 1), (1, 4), (4, 1), (2, 2), (2, 3), (3, 2), (2, 4), (3, 3)):
            tables = list(_tables(m, n))
            for flat in product((False, True), repeat=m * n):
                matrix = [list(flat[i : i + n]) for i in range(0, m * n, n)]
                values = [sum(a for a, b in zip(t, flat, strict=True) if b) for t in tables]
                expected = {
                    "units": lcm(m, n),
                    "edges": sum(flat),
                    "lower": min(values),
                    "upper": max(values),
                    "max_cut": _cut(matrix, True),
                    "complement_cut": _cut(matrix, False),
                }
                self.assertEqual(solve(matrix), expected, matrix)

    def test_rerouting_and_no_mutation(self):
        # The first row can use either column. The second needs the last one.
        matrix = [[True, True], [False, True]]
        before = deepcopy(matrix)
        answer = solve(matrix)
        self.assertEqual((answer["lower"], answer["upper"]), (1, 2))
        self.assertEqual(matrix, before)

    def test_coprime_large_rectangle(self):
        # True iff both indices are in designated blocks. Frechet bounds apply.
        matrix = [[i < 128 and j < 117 for j in range(200)] for i in range(199)]
        answer = solve(matrix)
        self.assertEqual(answer["units"], 199 * 200)
        self.assertEqual(answer["lower"], 128 * 200 + 117 * 199 - 199 * 200)
        self.assertEqual(answer["upper"], 117 * 199)
        self.assertEqual(answer["edges"], 128 * 117)
        self.assertEqual(answer["max_cut"], [199, 117])
        self.assertEqual(answer["complement_cut"], [128, 83])

    def test_invariant_under_row_column_permutations_and_complement(self):
        matrix = [[i * j % 7 < 3 for j in range(13)] for i in range(19)]
        report = solve(matrix)
        self.assertEqual(solve([r[::-1] for r in reversed(matrix)]), report)
        flipped = solve([[not b for b in r] for r in matrix])
        self.assertEqual(report["upper"] + flipped["lower"], report["units"])
        self.assertEqual(report["lower"] + flipped["upper"], report["units"])
        self.assertEqual(report["max_cut"], flipped["complement_cut"])
        self.assertEqual(report["complement_cut"], flipped["max_cut"])

    def test_malformed_input(self):
        for bad in (
            None,
            [],
            [[], []],
            [True],
            [[True], []],
            [[True], [True, False]],
            [(False,)],
            ([True],),
            [[0, 1]],
            [[1.0]],
            [[None]],
            [["False"]],
        ):
            with self.assertRaises(ValueError):
                solve(bad)
