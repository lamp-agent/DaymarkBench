"""Checks for the public, aggregate-only Twin-2K-500 report."""

import io
import json
import unittest
from base64 import b64encode
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks.twins.viewer import HERE, main, render


def embedded(html):
    text = html.split('<script type="application/json" id="data">', 1)[1]
    return json.loads(text.split("</script>", 1)[0])


class TwinsViewerTests(unittest.TestCase):
    def test_aggregate_only_and_reproducible(self):
        page = render()
        self.assertEqual(render(), page)
        self.assertIn('<html lang="zh-CN">', page)
        data = embedded(page)
        names = {"analysis", "memory", "crossings"}
        if (HERE / "orientation.json").exists():
            names.add("orientation")
        self.assertEqual(set(data), names)
        for name, content in data.items():
            expected = json.loads((HERE / f"{name}.json").read_text(encoding="utf-8"))
            self.assertEqual(content, expected)
        script = page.split("<script>", 1)[1].split("</script>", 1)[0]
        signature = b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii")
        self.assertIn("script-src 'sha256-" + signature + "'", page)
        self.assertIn("default-src 'none'", page)
        for forbidden in ("fetch(", "XMLHttpRequest", "innerHTML", "document.write", "<script src"):
            self.assertNotIn(forbidden, page)
        self.assertNotIn("manifest.json", page)

    def test_accuracy_differences_and_reversals(self):
        data = embedded(render())
        for name in ("analysis", "memory"):
            study = data[name]
            c = study["coverage"]
            self.assertEqual(c["people"] * c["products"], c["matched_rows"])
            for model in study["forecasts"].values():
                scores = model["scores"]
                accuracy = model["correct"] / c["matched_rows"]
                self.assertAlmostEqual(accuracy, scores["accuracy"]["estimate"], places=8)
                self.assertAlmostEqual(
                    accuracy - scores["other_person"]["estimate"],
                    scores["identity_lift"]["estimate"],
                    places=8,
                )
                for metric in ("both_correct", "both_reversed"):
                    self.assertAlmostEqual(
                        model[metric + "_pairs"] / model["opposite_pairs"],
                        scores[metric]["estimate"],
                        places=8,
                    )
        history = data["memory"]["forecasts"]
        self.assertEqual(
            {k for k in history if k.startswith("earlier_") and k != "earlier_response"},
            {"earlier_0", "earlier_4", "earlier_12", "earlier_39"},
        )
        self.assertEqual(history["earlier_0"]["scores"]["identity_lift"]["estimate"], 0)
        cross = data["crossings"]
        self.assertEqual(
            cross["coverage"]["input_rows"], data["analysis"]["coverage"]["input_rows"]
        )
        for f in cross["forecasts"].values():
            self.assertEqual(f["predicted_crossings"], f["all_correct"] + f["all_reversed"])
            self.assertAlmostEqual(
                f["scores"]["net"]["estimate"],
                (f["all_correct"] - f["all_reversed"]) / cross["coverage"]["rectangles"],
                places=8,
            )

    def test_orientation_pools_counts_and_scores_ties_separately(self):
        data = embedded(render())
        if "orientation" not in data:
            self.skipTest("Optional follow-up aggregate unavailable")
        study = data["orientation"]
        overall, halves = study["overall"], study["target_half"]
        self.assertEqual(set(halves), {"0", "1"})
        self.assertLess(overall["rectangles"], data["crossings"]["coverage"]["rectangles"])
        self.assertEqual(overall["rectangles"], sum(h["rectangles"] for h in halves.values()))
        for key, result in overall["forecasts"].items():
            for metric in ("wins", "losses", "ties", "all_correct", "all_reversed"):
                self.assertEqual(
                    result[metric], sum(h["forecasts"][key][metric] for h in halves.values())
                )
        for group in (overall, *halves.values()):
            total = group["rectangles"]
            self.assertEqual(group["forecasts"]["additive"]["ties"], total)
            for f in group["forecasts"].values():
                self.assertEqual(f["wins"] + f["ties"] + f["losses"], total)
                point = (f["wins"] + f["ties"] / 2) / total
                self.assertAlmostEqual(f["orientation"]["estimate"], point, places=8)
                lo, hi = f["orientation"]["ci95"]
                self.assertLessEqual(lo, point)
                self.assertLessEqual(point, hi)

    def test_only_known_aggregates_are_embedded(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ("analysis", "memory", "crossings"):
                filename = f"{name}.json"
                (root / filename).write_bytes((HERE / filename).read_bytes())
            (root / "unrelated.json").write_text('{"private": "do not embed"}', encoding="utf-8")
            page = render(root)
            self.assertNotIn("do not embed", page)
            self.assertNotIn("orientation", embedded(page))
            self.assertIn('id="orientation" hidden', page)
            for name in ("orientation", "memory"):
                path = root / f"{name}.json"
                path.write_text('{"private": "not a reviewed release"}', encoding="utf-8")
                with self.assertRaisesRegex(ValueError, name + ".json"):
                    render(root)
                path.unlink()

    def test_cli_writes_once(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "review" / "结果.html"
            with redirect_stdout(io.StringIO()):
                main(["--out", str(path)])
            first = path.read_text(encoding="utf-8")
            self.assertEqual(first, render())
            path.write_text("original contents", encoding="utf-8")
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as stop:
                main(["--out", str(path)])
            self.assertNotEqual(stop.exception.code, 0)
            self.assertEqual(path.read_text(encoding="utf-8"), "original contents")
