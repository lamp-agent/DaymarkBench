"""Exercise the optional cross-domain panel without changing the four default tasks."""

import unittest

from benchmarks.dependencies import study
from daymark import sdk, services


class ServiceCatalogTests(unittest.TestCase):
    def test_requesting_all_freezes_concrete_task_names(self):
        result = services.run("reactive", cases=["all"], seeds=[0])
        self.assertEqual(services.AVAILABLE_CASES, study.CASES)
        self.assertEqual(result["design"]["cases"], list(study.CASES))
        self.assertEqual(10, len(result["services"]))
        ledgers = {name for group in result["services"].values() for name in group}
        self.assertEqual(30, len(ledgers))
        self.assertEqual(40, result["summary"]["months"])
        self.assertEqual(40, result["summary"]["safe"])
        self.assertEqual(result, services.verify(result))
        self.assertEqual(services.CASES, ("library", "market", "travel", "exhibit"))
        with self.assertRaisesRegex(ValueError, "unique service cases"):
            services.run("reactive", cases=["all", "campus"], seeds=[0])

    def test_supplementary_cases_work_in_the_same_sdk(self):
        cases = list(services.AVAILABLE_CASES[len(services.CASES) :])
        result = sdk.evaluate("personal", "stale", cases=cases, seeds=[1])
        self.assertEqual(24, result["summary"]["months"])
        self.assertEqual(12, result["summary"]["safe"])
        self.assertEqual(result, sdk.verify(result))
        self.assertEqual("expenses", sdk.trace(result, 23)["case"])
        html = sdk.report(result, lang="zh")
        for name in cases:
            self.assertIn(name, html)
