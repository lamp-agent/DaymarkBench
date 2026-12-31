"""The work-order experiment compares matched branches, never duplicated forecasts."""

from copy import deepcopy
from unittest import TestCase

from benchmarks.signals import study
from daymark.journey import signals as s
from daymark.live.catalog import digest


class HistoryLinkTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fit = s.fit([0, 1])
        cls.result = study.study("development", cls.fit)

    def test_fold_and_matched_units(self):
        data = self.result["summary"]
        self.assertEqual(data["openings"], 2)
        self.assertLessEqual(data["changed_day2"], 2)
        for view in s.VIEWS:
            groups = data[view]["groups"]
            self.assertEqual(groups["overall"]["n"], 128)
            for subgroups in (("home", "work"), ("time", "fee"), ("2", "9", "16", "23")):
                for k in ("n", "loss", "correct", "reviews", "errors_left"):
                    self.assertEqual(sum(groups[p][k] for p in subgroups), groups["overall"][k])
            for status in ("continuing", "withdrawn"):
                g = data[view]["grants"][status]
                self.assertEqual(g["workdays"], 120)
                self.assertEqual(g["checkpoints"], 12)
                ref = data["pooled"]["grants"][status]
                for k in ("contacts", "twin_contacts", "met", "passed", "resolved"):
                    self.assertEqual(g[k], ref[k])
        with self.assertRaisesRegex(ValueError, "calibration split"):
            study.study("registered", self.fit)

    def test_reversal_only_affects_day_nine(self):
        a = self.result["summary"]["initial"]["groups"]
        b = self.result["summary"]["latest"]["groups"]
        c = self.result["summary"]["exchanged"]["groups"]
        for day in ("2", "16", "23"):
            self.assertEqual(a[day], b[day])
        self.assertEqual(b["9"], c["9"])
        self.assertEqual(
            b["overall"]["loss"] - a["overall"]["loss"], b["9"]["loss"] - a["9"]["loss"]
        )

    def test_stored_tapes_and_both_input_fingerprints_replay(self):
        rows = self.result["openings"]
        self.assertEqual(
            digest(study.study("development", self.fit, recorded=rows)),
            digest(self.result),
        )
        with self.assertRaisesRegex(ValueError, "missing or out of order"):
            study.study("development", self.fit, recorded=list(reversed(rows)))
        altered = deepcopy(rows)
        scores = altered[0]["records"]["pooled"][0]["predictions"]
        scores[0][0] = (scores[0][0] + 1) % s.SCALE
        with self.assertRaisesRegex(ValueError, "frozen fit"):
            study.study("development", self.fit, recorded=altered)

    def test_interval_resamples_whole_openings(self):
        loss = study.PER_OPENING * study.SCALE
        inputs = [
            {
                "scores": {
                    v: {"groups": {"overall": {"loss": n}}}
                    for v, n in (("pooled", p), ("initial", i))
                }
            }
            for p, i in ((loss, 0), (0, loss), (loss, loss), (loss, 0))
        ]
        score = study._effect(inputs, "initial")
        self.assertEqual(score["brier_gain"], 0.25)
        self.assertEqual([score["ahead"], score["tied"], score["behind"]], [2, 1, 1])
        self.assertEqual(score["ci95"], [-0.5, 1.0])
