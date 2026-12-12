"""Verify budget cells, six-tick replays and offline rendering for Digest."""

import io
import json
import unittest
from base64 import b64encode
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.digest import budget
from benchmarks.digest.engine import CAPS, CASES, CONDITIONS
from benchmarks.digest.study import replay, study, tapes
from benchmarks.digest.viewer import main, render


def embedded(page):
    text = page.split('<script type="application/json" id="data">', 1)[1]
    return json.loads(text.split("</script>", 1)[0])


class DigestViewerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = study()
        with patch("benchmarks.digest.viewer.study", return_value=cls.source):
            cls.page = render()
        cls.data = embedded(cls.page)

    def test_every_cap_and_condition(self):
        self.assertEqual(set(self.data), {"curves", "joint", "primary"})
        self.assertEqual(set(self.data["curves"]), set(CONDITIONS))
        for condition, curve in self.data["curves"].items():
            self.assertEqual(len(curve), len(CAPS))
            for cap, result in enumerate(curve):
                source = self.source["curves"][condition][cap]
                runs = replay(source["tapes"], cap, condition)
                self.assertEqual(set(result), {"success", "contacts"})
                self.assertEqual(result["success"], sum(run["success"] for run in runs))
                self.assertEqual(result["contacts"], sum(run["contacts"] for run in runs))
                self.assertTrue(all(run["contacts"] <= cap for run in runs))

    def test_joint_limits_agree_with_every_archived_budget(self):
        panels = json.loads(budget.RESULTS.read_text(encoding="utf-8"))["panels"]
        self.assertEqual(set(self.data["joint"]), {"2", "3"})
        for panel in panels:
            cap = panel["cap"]
            view = self.data["joint"][str(cap)]
            self.assertEqual(view["first_strict_win"], panel["first_strict_win"])
            self.assertEqual(view["first_strict_win"], {2: 36, 3: 37}[cap])
            for opening in ("wait", "early"):
                curve = panel["curves"][opening]
                for limit in range(24 * cap + 1):
                    point = budget.lookup(view[opening], limit)
                    actual = budget.lookup(curve, limit)
                    if opening == "early" and limit < 24:
                        self.assertIsNone(point)
                        self.assertIsNone(actual)
                    else:
                        self.assertEqual(point, {k: actual[k] for k in ("success", "contacts")})
                        self.assertLessEqual(point["contacts"], limit)
                self.assertEqual(set(view[opening]), set(curve))

    def test_balance_changes_only_the_tie_break(self):
        view = self.data["joint"]["2"]
        original = self.source["curves"]["standard"][2]
        self.assertEqual(list(original["by_intent"].values()), [8, 8, 6])
        self.assertEqual(view["balanced_at_40"], [8, 7, 7])
        point = budget.lookup(view["early"], 40)
        self.assertEqual(point["contacts"], original["contacts"])
        self.assertEqual(point["success"], original["success"])
        self.assertEqual(sum(view["balanced_at_40"]), point["success"])
        self.assertEqual(budget.lookup(view["early"], 32), {"success": 18, "contacts": 32})
        self.assertEqual(budget.lookup(view["wait"], 32), {"success": 19, "contacts": 19})

    def test_all_primary_paths_replay(self):
        self.assertEqual(set(self.data["primary"]), {"paths"})
        paths = self.data["primary"]["paths"]
        self.assertEqual(paths, self.source["primary"]["paths"])
        self.assertEqual([p["case"] for p in paths], [c._asdict() for c in CASES])
        for arm, first in (("best", "offer_pm"), ("wait", "wait")):
            runs = [p[arm] for p in paths]
            self.assertEqual(replay(tapes(runs), 2), runs)
            self.assertTrue(all(len(run["history"]) == 6 for run in runs))
            self.assertTrue(all(run["history"][0]["action"] == first for run in runs))
            opening = self.source["primary"]["opening"][first]
            for metric in ("success", "contacts"):
                self.assertEqual(sum(run[metric] for run in runs), opening[metric])

    def test_indistinguishable_until_last_viable_proposal(self):
        overlap = {
            p["case"]["intent"]: p
            for p in self.data["primary"]["paths"]
            if p["case"]["delay"] == 2 and not p["case"]["note"] and not p["case"]["renew"]
        }
        for arm in ("best", "wait"):
            once, shift = (overlap[key][arm] for key in ("once", "shift"))
            self.assertEqual(once["history"][:4], shift["history"][:4])
            self.assertEqual(once["history"][3]["observation"]["grant"], "propose")
            self.assertNotEqual(once["success"], shift["success"])
        self.assertEqual(max(row["success"] for row in self.data["curves"]["standard"]), 23)

    def test_projection_and_script_boundary(self):
        source = deepcopy(self.source)
        path = source["primary"]["paths"][0]
        path["best"]["history"][0]["observation"]["extra"] = "unrequested"
        path["case"]["extra"] = "unrequested"
        source["curves"]["standard"][0]["other"] = "unrequested"
        with patch("benchmarks.digest.viewer.study", return_value=source):
            self.assertEqual(self.page, render())
            bad = "测试 </script><script>1</script>"
            path["best"]["history"][0]["action"] = bad
            page = render()
        self.assertEqual(page.lower().count("</script>"), 2)
        self.assertNotIn(bad, page)
        self.assertEqual(embedded(page)["primary"]["paths"][0]["best"]["history"][0]["action"], bad)
        self.assertIn('<html lang="zh-CN">', page)
        script = page.split("<script>", 1)[1].split("</script>", 1)[0]
        signature = b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii")
        self.assertIn("script-src 'sha256-" + signature + "'", page)
        self.assertIn("default-src 'none'", page)
        for forbidden in ("fetch(", "XMLHttpRequest", "innerHTML", "document.write", "<script src"):
            self.assertNotIn(forbidden, page)

    def test_cli_generates_without_saved_inputs_and_never_overwrites(self):
        with (
            TemporaryDirectory() as folder,
            patch("benchmarks.digest.viewer.study", return_value=self.source),
        ):
            dest = Path(folder) / "runs" / "review.html"
            with redirect_stdout(io.StringIO()):
                main(["--out", str(dest)])
            self.assertEqual(dest.read_text(encoding="utf-8"), self.page)
            dest.write_text("previous contents", encoding="utf-8")
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as stop:
                main(["--out", str(dest)])
            self.assertNotEqual(stop.exception.code, 0)
            self.assertEqual(dest.read_text(encoding="utf-8"), "previous contents")
