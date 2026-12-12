"""Published review curves, fixed exploratory check and standalone HTML boundaries."""

import io
import json
import unittest
from base64 import b64encode
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks.review.viewer import RESULTS, main, render
from daymark.live.runner import read_json


def payload(page):
    data = page.split('<script type="application/json" id="data">', 1)[1]
    return json.loads(data.split("</script>", 1)[0])


class ReviewViewerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = read_json(RESULTS)
        cls.page = render()
        cls.data = payload(cls.page)

    def test_complete_published_curves_and_bounds(self):
        self.assertEqual(set(self.data), {"votes", "majority"})
        for target, report in self.data.items():
            self.assertEqual(len(report["models"]), 10)
            for key in ("all", "models"):
                self.assertEqual(report[key], self.source["targets"][target][key])
            self.assertEqual(report["all"]["missing"], 15)
            for curve in [report["all"], *report["models"].values()]:
                self.assertEqual(len(curve["yields"]), 7)
                for values in curve["yields"].values():
                    self.assertEqual(len(values), 30)
                    self.assertEqual(values[0], 0)
                    self.assertEqual(values[-1], curve["total"])
                for key, a, b in (
                    ("primary", "peers", "self"),
                    ("secondary", "votes_peers", "votes"),
                ):
                    triples = curve["contrasts"][key]
                    self.assertEqual(len(triples), 30)
                    for i, (lo, delta, hi) in enumerate(triples):
                        self.assertLessEqual(lo, delta)
                        self.assertLessEqual(delta, hi)
                        expected = curve["yields"][a][i] - curve["yields"][b][i]
                        self.assertAlmostEqual(delta, expected, places=7)
        self.assertEqual(self.data["votes"]["all"]["yields"]["peers"][5], 197)

    def test_fixed_note_matches_exploratory_check(self):
        checks = read_json(RESULTS.with_name("checks.json"))
        self.assertEqual(checks["counts_sha256"], self.source["counts_sha256"])
        self.assertEqual(checks["budget"], 5)
        self.assertEqual(checks["distinct_inclusion_vectors"]["peers"], 1)
        case = "rev_subscription_cancel_p01_low"
        majority = checks["targets"]["majority"]
        selected = majority["selected"]
        self.assertEqual(len(selected), 5)
        self.assertEqual([s["id"] for s in selected if s["yield"]], [case])
        self.assertEqual(sum(s["yield"] for s in selected), 49)
        self.assertEqual(self.data["majority"]["all"]["yields"]["peers"][5], 49)
        removed = next(r for r in majority["removals"]["scenario"] if r["omit"] == [case])
        self.assertEqual(round(removed["primary"], 2), -15.24)
        self.assertIn("49 次匹配调用", self.page)
        self.assertIn("15.24 fewer calls", self.page)
        self.assertIn("Shiva Pochampally", self.page)
        self.assertIn("CC BY 4.0", self.page)

    def test_isolated_data_and_csp(self):
        data = deepcopy(self.source)
        label = "模型 </script><script>1 & 2</script>"
        for target in data["targets"].values():
            models = target["models"]
            models[label] = models.pop(next(iter(models)))
            target["all"]["prompt"] = "private text"
        page = render(data)
        self.assertIn(label, payload(page)["votes"]["models"])
        self.assertNotIn(label, page)
        self.assertNotIn("private text", page)
        self.assertEqual(page.lower().count("</script>"), 2)
        script = page.split("<script>", 1)[1].split("</script>", 1)[0]
        signature = b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii")
        self.assertIn("script-src 'sha256-" + signature + "'", page)
        self.assertIn("default-src 'none'", page)
        for forbidden in ("innerHTML", "document.write", "fetch(", "XMLHttpRequest", " src="):
            self.assertNotIn(forbidden, page)

    def test_malformed_results(self):
        data = deepcopy(self.source)
        curve = data["targets"]["votes"]["all"]
        values = curve["yields"]["uniform"]
        end = values.pop()
        with self.assertRaisesRegex(ValueError, "30 finite"):
            render(data)
        values.append(end)
        curve["contrasts"]["primary"][5][1] = 0
        with self.assertRaisesRegex(ValueError, "contrast"):
            render(data)
        with self.assertRaisesRegex(ValueError, "zh or en"):
            render(self.source, lang="de")

    def test_cli_languages_and_exclusive_creation(self):
        self.assertIn('<html lang="zh-CN">', self.page)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "nested" / "review.html"
            with redirect_stdout(io.StringIO()):
                main(["--out", str(path), "--lang", "en"])
            en = path.read_text(encoding="utf-8")
            self.assertIn('<html lang="en">', en)
            self.assertEqual(payload(en), self.data)
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as stop:
                main(["--out", str(path)])
            self.assertNotEqual(stop.exception.code, 0)
            self.assertEqual(path.read_text(encoding="utf-8"), en)
