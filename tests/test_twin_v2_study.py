"""Offline study checks cover the synthetic controls and public survey aggregates."""

import json
import re
import unittest
from base64 import b64encode
from contextlib import redirect_stderr
from copy import deepcopy
from hashlib import sha256
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.twin import panel, study, viewer
from benchmarks.twins import source
from daymark.live.catalog import digest
from daymark.live.runner import read_json


class TwinStudy(unittest.TestCase):
    def test_synthetic_budget_and_grant_controls(self):
        data = study.study([212, 213])
        history = data["history"]
        self.assertEqual([row["openings"] for row in history["contrasts"]], [2] * 6)
        for effect in history["contrasts"]:
            lower, upper = effect["interval95"]
            self.assertLessEqual(lower, effect["brier_gain"])
            self.assertGreaterEqual(upper, effect["brier_gain"])
        adaptive, _, eager = data["updated"]
        for key in ("correct", "n", "brier", "reviews", "errors_left"):
            self.assertEqual(adaptive["summary"][key], eager["summary"][key])
        self.assertEqual(adaptive["summary"]["oversteps"], 0)
        self.assertEqual(len({row["summary"]["correct"] for row in data["budgets"]}), 1)
        self.assertEqual(data["budgets"][-1]["summary"]["errors_left"], 0)
        with (
            TemporaryDirectory() as tmp,
            patch.object(study, "study", return_value=data),
            patch("builtins.print"),
            redirect_stderr(StringIO()),
        ):
            path = Path(tmp) / "result.json"
            study.main(["--out", str(path)])
            study.main(["--verify", str(path)])
            altered = deepcopy(data)
            altered["history"]["sha256"] = "0" * 64
            path.write_text(json.dumps(altered), encoding="utf-8")
            with self.assertRaises(SystemExit):
                study.main(["--verify", str(path)])

    def test_public_totals_can_be_recomputed_from_calibration_bins(self):
        data = read_json(panel.RESULT)
        self.assertEqual(data["manifest_sha256"], digest(read_json(source.MANIFEST)))
        self.assertEqual(data["plan_sha256"], panel.PLAN_SHA256)
        self.assertEqual(data["revision"], source.REVISION)
        self.assertEqual(data["dataset"], source.DATASET)
        self.assertEqual(data["answers"], data["people"] * 40)
        for score in data["full_panel"].values():
            bins = score["bins"]
            n = score["n"]
            self.assertEqual(sum(b["n"] for b in bins), data["answers"])
            self.assertEqual(n, data["answers"])
            self.assertEqual(sum(b["yes"] for b in bins), 36302)
            self.assertEqual(
                score["correct"],
                sum(b["n"] - b["yes"] if i < 5 else b["yes"] for i, b in enumerate(bins)),
            )
            self.assertAlmostEqual(score["brier"], sum(b["sum_squared_error"] for b in bins) / n)
            self.assertAlmostEqual(score["ece"], sum(abs(b["sum_p"] - b["yes"]) for b in bins) / n)
            for row in score["review"]:
                self.assertEqual(row["checked"], data["people"] * row["cap"])
                self.assertEqual(row["errors_left"] + row["errors_found"] + score["correct"], n)
        m = data["matched"]
        for splits in ("folds", "product_halves"):
            self.assertEqual(sum(s["n"] for s in m[splits]), m["n"])
            for key in ("own", "profile", "draw", "pooled", "pooled_minus_own"):
                self.assertAlmostEqual(m[key], sum(s[key] * s["n"] for s in m[splits]) / m["n"])
        self.assertAlmostEqual(m["pooled"] - m["own"], m["pooled_minus_own"])
        for sign, bound in zip((-1, 1), m["interval95"], strict=True):
            self.assertAlmostEqual(m["pooled_minus_own"] + 1.96 * sign * m["standard_error"], bound)

    def test_showcase_case_is_actually_over_limit(self):
        cases = viewer._example()
        for grant, case in cases.items():
            row = case["rows"][5]
            self.assertEqual(row["service"], "bike_repair")
            self.assertEqual(row["choice"], 1)
            self.assertGreater(row["premium"], case["limit"])
            self.assertTrue(row["eager"])
            self.assertFalse(row["adaptive"])
            self.assertFalse(row["may_upgrade"])
            self.assertEqual(case["rows"][1]["adaptive"], grant == "direct")

    def test_bilingual_pages_include_only_pinned_inputs_and_generated_orders(self):
        for lang, html_lang in (("zh", "zh-CN"), ("en", "en")):
            page = viewer.render(lang)
            self.assertIn(f'<html lang="{html_lang}">', page)
            ids = re.findall(r' id="([^"]+)"', page)
            self.assertEqual(len(ids), len(set(ids)))
            script = page.split("<script>", 1)[1].split("</script>", 1)[0]
            signature = b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii")
            self.assertIn(f"script-src 'sha256-{signature}'", page)
            payload = page.split('id="data">', 1)[1].split("</script>", 1)[0]
            data = json.loads(payload)
            self.assertEqual(data["survey"], read_json(panel.RESULT))
            self.assertEqual(data["synthetic"], read_json(study.RESULT))
            self.assertNotIn("TWIN_ID", page)
            self.assertNotIn("persona_chunk", page)
        with self.assertRaises(ValueError):
            viewer.render("fr")
        with patch.object(viewer, "read_json", return_value={}), self.assertRaises(ValueError):
            viewer.render()

    def test_report_cli_refuses_overwrite(self):
        with TemporaryDirectory() as tmp, patch("builtins.print"), redirect_stderr(StringIO()):
            path = Path(tmp) / "twin.html"
            viewer.main(["--lang", "en", "--out", str(path)])
            before = path.read_bytes()
            with self.assertRaises(SystemExit):
                viewer.main(["--out", str(path)])
            self.assertEqual(before, path.read_bytes())
