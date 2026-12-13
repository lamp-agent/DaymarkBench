"""Anonymous histograms constrain scores even without respondent assignments."""

import unittest
from copy import deepcopy
from itertools import combinations_with_replacement, permutations, product

from benchmarks.review import links, manifest
from daymark.live.runner import read_json


class AnonymousVoteTests(unittest.TestCase):
    def test_every_synthetic_three_vote_table(self):
        # Synthetic category symbols only. No released records are used here.
        for n in (2, 4):
            hist = list(combinations_with_replacement(range(n), 3))
            for left, right in product(hist, repeat=2):
                a = [left.count(i) for i in range(n)]
                b = [right.count(i) for i in range(n)]
                agreements = [
                    sum(x == y for x, y in zip(left, perm, strict=True))
                    for perm in permutations(right)
                ]
                self.assertEqual(links.attainable(a, b), sorted(set(agreements)))
                record = links.summarize([(a, b)])
                # Averaging over the six permutations is an identity. It assigns no
                # probability to any correspondence in the released sample.
                self.assertEqual(sum(agreements), 2 * record["cross_matches"])
                if len(set(agreements)) == 1:
                    self.assertEqual(record["possible_signs"], ["zero"])
                else:
                    self.assertIn("negative", record["possible_signs"])
                    self.assertIn("positive", record["possible_signs"])

    def test_gaps_and_shared_pairings(self):
        panel = [([1, 2], [1, 2]), ([0, 3], [0, 3])]
        record = links.summarize(panel)
        self.assertEqual(record["same_matches"], [4, 6])
        self.assertEqual(record["twice_extra_matches"], [-2, 4])
        self.assertEqual(record["possible_signs"], ["negative", "positive"])
        self.assertEqual(record["destinations"], 6)

    def test_invalid_counts_and_shapes(self):
        for h in ([1, True, 1, 0], [4, -1], [2, 0], [1, 1, 1], [0, 3.0]):
            with self.assertRaises(ValueError):
                links.attainable(h, h)
        with self.assertRaises(ValueError):
            links.summarize([])

    def test_all_binary_projections_and_published_totals(self):
        panel = read_json(manifest.COUNTS)
        data = read_json(links.RESULTS)
        self.assertEqual(links.study(panel, data["counts"]), data)
        binary = data["binary"]["all"]
        self.assertEqual(binary["same_matches"], [114, 116, 118, 120])
        self.assertEqual(binary["twice_extra_matches"], [-10, -4, 2, 8])
        self.assertEqual(data["four_way"]["all"]["same_matches"], list(range(96, 111)))
        counts = deepcopy(data["counts"])
        k = next(iter(counts))
        counts[k] = [0, 3, 0, 0] if counts[k][0] else [3, 0, 0, 0]
        with self.assertRaises(ValueError):
            links.study(panel, counts)
        counts.pop(k)
        with self.assertRaises(ValueError):
            links.study(panel, counts)
