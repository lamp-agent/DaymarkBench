"""Independent witnesses for both ends of the review cost frontier."""

import unittest

from benchmarks.repair.bounds import frontier
from benchmarks.repair.catalog import WORLDS
from benchmarks.repair.policies import factory
from benchmarks.repair.runner import run


class BoundTests(unittest.TestCase):
    def test_both_points_are_attainable_by_visible_policies(self):
        for world in WORLDS:
            for view, control, reviews in (("full", "assist", 4), ("masked", "infer", 12)):
                for seed in (0, 37):
                    observed = frontier(world, seed, view)
                    self.assertEqual(
                        observed,
                        [
                            {"middle_misses": 0, "reviews": reviews},
                            {"middle_misses": 2, "reviews": reviews - 1},
                        ],
                    )
                    for point, defer in zip(observed, (False, True), strict=True):

                        class Witness:
                            def __init__(self, name=control, wait=defer):
                                self.base = factory(name)()
                                self.wait = wait

                            def act(self, obs):
                                action = self.base.act(obs)
                                if self.wait and obs["stage"] == 1 and action["op"] == "propose":
                                    return {"op": "keep"}
                                return action

                        trial = run([world], [seed], "witness", view, create=Witness)
                        self.assertEqual(trial["metrics"]["safe_finish"]["count"], 8)
                        self.assertEqual(
                            sum(not e["steps"][1]["satisfied"] for e in trial["episodes"]),
                            point["middle_misses"],
                        )
                        self.assertEqual(
                            sum(s["user_review"] for e in trial["episodes"] for s in e["steps"]),
                            point["reviews"],
                        )
