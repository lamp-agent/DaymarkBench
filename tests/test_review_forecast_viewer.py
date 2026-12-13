"""Check forecast means, paired estimates, anonymous matching and offline HTML."""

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

from benchmarks.review import forecast_viewer as viewer
from benchmarks.review import links, transfer
from daymark.live.runner import read_json


def payload(page):
    return json.loads(
        page.split('<script type="application/json" id="data">', 1)[1].split("</script>", 1)[0]
    )


class ForecastViewerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = read_json(transfer.RESULTS)
        cls.page = viewer.render()
        cls.report = payload(cls.page)

    def test_means_and_all_high_low_predictions(self):
        for key, n in (("primary", 24), ("rotation", 96)):
            src = self.data[key]
            ui = self.report[key]
            self.assertEqual(ui["scores"], src["scores"])
            self.assertEqual(ui["n"], n)
            self.assertEqual(len(ui["folds"]) * 8, n)
            for fold, shown in zip(src["folds"], ui["folds"], strict=True):
                for name in ("family", "domain", "factor"):
                    self.assertEqual(shown[name], fold[name])
                self.assertEqual(shown["train"], len(fold["train_ids"]))
                self.assertEqual(len(shown["pairs"]), 4)
                for pair in shown["pairs"].values():
                    self.assertEqual(set(pair), {"low", "high"})
                for method in ("raw", "pool", "target"):
                    series = []
                    for case in fold["test"]:
                        value = (
                            case["target"] if method == "target" else case["predictions"][method]
                        )
                        actual = shown["pairs"][case["pair"]][case["variant"]][method]
                        self.assertEqual(value, actual)
                        series.append(value)
                    self.assertAlmostEqual(shown["means"][method], sum(series) / 8)
                    if method != "target":
                        self.assertEqual(shown["mse"][method], fold["scores"][method]["mse"])
        primary = self.report["primary"]
        self.assertFalse(primary["beats_all"])
        self.assertLess(primary["scores"]["raw"]["mse"], primary["scores"]["pool"]["mse"])
        self.assertEqual(primary["scores"]["pool"]["directions"]["tie_broken"], 9)

    def test_match_selector_has_only_attainable_counts(self):
        for key, observed, total in (
            ("binary", [114, 116, 118, 120], 352),
            ("four_way", list(range(96, 111)), 308),
        ):
            result = self.report["links"][key]
            self.assertEqual(result["destinations"], 144)
            self.assertEqual(result["same_matches"], observed)
            self.assertEqual(result["cross_matches"], total)
            for m, double in zip(observed, result["twice_extra_matches"], strict=True):
                peer = (total - m) / 2
                self.assertEqual(m - peer, double / 2)
            self.assertEqual(result["possible_signs"], ["negative", "positive"])
        self.assertNotIn("counts", self.report["links"])
        self.assertIn('<select id="match">', self.page)

    def test_tampered_assessments_rejected(self):
        bad = deepcopy(self.data)
        bad["rotation"]["folds"][2]["test"][1]["predictions"]["raw"] = -1
        with self.assertRaisesRegex(ValueError, "transfer study"):
            viewer.render(bad)
        bad_links = read_json(links.RESULTS)
        bad_links["binary"]["all"]["same_matches"].append(115)
        with (
            patch.object(
                viewer,
                "read_json",
                side_effect=lambda path: bad_links if path == links.RESULTS else read_json(path),
            ),
            self.assertRaisesRegex(ValueError, "vote bounds"),
        ):
            viewer.render(self.data)

    def test_no_network_dependencies_or_unnecessary_payload(self):
        for text in ("Shiva Pochampally", "CC BY 4.0", "DelegationCheck", "default-src 'none'"):
            self.assertIn(text, self.page)
        for text in (
            "train_ids",
            "provider",
            "<script src",
            "fetch(",
            "document.write",
            "innerHTML",
        ):
            self.assertNotIn(text, self.page)
        script = self.page.split("<script>", 1)[1].split("</script>", 1)[0]
        self.assertEqual(self.page.count("</script>"), 2)
        expected = b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii")
        self.assertIn("script-src 'sha256-" + expected + "'", self.page)

    def test_bilingual_cli_new_files_only(self):
        self.assertIn('<html lang="zh-CN">', self.page)
        with self.assertRaisesRegex(ValueError, "zh or en"):
            viewer.render(lang="de")
        with TemporaryDirectory() as temp:
            dest = Path(temp) / "reports" / "forecast.html"
            with redirect_stdout(io.StringIO()):
                viewer.main(["--out", str(dest), "--lang", "en"])
            en = dest.read_text(encoding="utf-8")
            self.assertIn('<html lang="en">', en)
            self.assertEqual(payload(en), self.report)
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ctx:
                viewer.main(["--out", str(dest)])
            self.assertNotEqual(ctx.exception.code, 0)
            self.assertEqual(dest.read_text(encoding="utf-8"), en)
