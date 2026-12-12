"""Ensure the public two-survey review cannot silently include private or changed data."""

import io
import json
import unittest
from base64 import b64encode
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks.recheck.viewer import HERE, main, render


def embedded(page):
    data = page.split('<script type="application/json" id="data">', 1)[1]
    return json.loads(data.split("</script>", 1)[0])


class RecheckViewerTests(unittest.TestCase):
    def test_only_original_aggregates_and_no_external_dependencies(self):
        page = render()
        self.assertEqual(render(), page)
        self.assertIn('<html lang="zh-CN">', page)
        payload = embedded(page)
        self.assertEqual(set(payload), {"recheck", "scope"})
        for name, study in payload.items():
            path = HERE.parent / name / "results.json"
            self.assertEqual(study, json.loads(path.read_text(encoding="utf-8")))
            self.assertIn(name + "/README.md", page)
        script = page.split("<script>", 1)[1].split("</script>", 1)[0]
        signature = b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii")
        self.assertIn("script-src 'sha256-" + signature + "'", page)
        self.assertIn("default-src 'none'", page)
        for unsafe in ("XMLHttpRequest", "fetch(", "innerHTML", "document.write", "<script src"):
            self.assertNotIn(unsafe, page)

    def test_each_budget_and_paired_difference(self):
        survey = embedded(render())["recheck"]
        self.assertEqual(survey["primary_budget"], 4)
        self.assertEqual(set(survey["budgets"]), {"1", "2", "4", "8"})
        self.assertEqual(survey["people"] * survey["products"], survey["responses"])
        for budget, result in survey["budgets"].items():
            self.assertEqual(result["reviews"], int(budget) * survey["people"])
            self.assertAlmostEqual(
                result["random_expected_hits"], survey["changes"] * int(budget) / survey["products"]
            )
            for item in result["policies"].values():
                self.assertEqual(item["hits"] + item["remaining"], survey["changes"])
                self.assertEqual(item["yes_to_no"] + item["no_to_yes"], item["hits"])
                self.assertLessEqual(item["hits"], result["hindsight_max_hits"])
                self.assertAlmostEqual(
                    item["hits"] / survey["changes"], item["fraction_of_changes_found"], places=8
                )
            for name, pair in result["adaptive_minus"].items():
                baseline = result["policies"][name]
                delta = result["policies"]["adaptive"]["hits"] - baseline["hits"]
                self.assertEqual(pair["total"], delta)
                self.assertEqual(pair["gained"] + pair["lost"] + pair["tied"], survey["people"])
                self.assertAlmostEqual(pair["mean"], delta / survey["people"], places=8)
                self.assertEqual(sum(f["difference"] for f in pair["folds"]), delta)
        primary = survey["budgets"]["4"]["adaptive_minus"]
        self.assertEqual(primary["static"]["total"], 80)
        self.assertEqual(primary["surprise"]["total"], -70)
        self.assertLess(primary["surprise"]["ci95"][0], 0)
        self.assertGreater(primary["surprise"]["ci95"][1], 0)

    def test_scope_keeps_people_matches_and_unique_responses_distinct(self):
        study = embedded(render())["scope"]["all"]
        matrix = study["matrix"]
        self.assertEqual(set(matrix), {"ALWAYS", "YES_ASK", "NO_ASK", "NEVER"})
        directed = sum(sum(row.values()) for row in matrix.values())
        self.assertEqual(directed, 2 * study["match"]["unordered"])
        self.assertEqual(directed, study["match"]["directed"])
        self.assertEqual(study["people"], 203)
        for source, row in matrix.items():
            self.assertEqual(set(row), set(matrix))
            for destination, count in row.items():
                self.assertEqual(count, matrix[destination][source])
        for source in ("ALWAYS", "NEVER"):
            checks = study["from_" + source.lower()]
            total = sum(matrix[source].values())
            self.assertEqual(total, checks["sources"])
            self.assertEqual(total - matrix[source][source], checks["mismatches"])
            self.assertLessEqual(checks["people_with_mismatch"], checks["people_with_sources"])
        identity = study["identity"]
        self.assertAlmostEqual(identity["own"], identity["actual_matches"] / identity["eligible"])
        self.assertAlmostEqual(
            identity["peer"], identity["expected_peer_matches"] / identity["eligible"]
        )
        self.assertAlmostEqual(identity["identity_delta"], identity["own"] - identity["peer"])
        bound = study["bounds"]
        for key in ("ignoring_request", "with_current_willingness"):
            self.assertAlmostEqual(
                bound["errors_" + key] / bound["unique_responses"], bound["rate_" + key]
            )

    def test_no_other_inputs_and_no_unreviewed_changes(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ("recheck", "scope"):
                (root / name).mkdir()
                (root / name / "unrelated.json").write_text("private data", encoding="utf-8")
                path = root / name / "results.json"
                path.write_bytes((HERE.parent / name / "results.json").read_bytes())
            self.assertEqual(render(root), render())
            for name in ("scope", "recheck"):
                path = root / name / "results.json"
                original = path.read_bytes()
                modified = json.loads(original)
                modified["private"] = "unreviewed"
                path.write_text(json.dumps(modified), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, name):
                    render(root)
                path.write_bytes(original)

    def test_cli_refuses_overwrite(self):
        with TemporaryDirectory() as folder:
            dest = Path(folder) / "runs" / "review.html"
            with redirect_stdout(io.StringIO()):
                main(["--out", str(dest)])
            self.assertEqual(dest.read_text(encoding="utf-8"), render())
            dest.write_text("previous file", encoding="utf-8")
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as stopped:
                main(["--out", str(dest)])
            self.assertNotEqual(stopped.exception.code, 0)
            self.assertEqual(dest.read_text(encoding="utf-8"), "previous file")
